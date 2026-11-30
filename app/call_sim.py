"""The call side: Callie's IVR navigator, hold and human detection, and
two mock agency lines (a BESCOM-style utility and a bank) to call.

The mock agencies stand in for real phone lines so the whole flow can be
run and tested on demand. Callie's side of the logic is the real thing:
it reads each IVR menu, picks the option that matches its goal, spots
menu loops, ignores hold music and recorded messages, and only starts
talking once a live human is on the line.
"""

import asyncio
import random
import re
from dataclasses import dataclass, field
from typing import Awaitable, Callable

# ---------------------------------------------------------------- classifier

IVR_PATTERNS = [
    r"\bpress\s+\d", r"\bdial\s+\d", r"your call is important", r"please (stay|hold)",
    r"stay on the line", r"estimated wait", r"all (our )?agents are busy", r"returning to the main menu",
    r"welcome to", r"thank you for calling", r"this call (may|will) be recorded",
]
GREETING = re.compile(r"\b(hello|hi|good (morning|afternoon|evening)|namaste|namaskara)\b", re.I)


def classify_far_end(text: str) -> str:
    """Label one far-end utterance as "ivr" or "human".

    Recorded menus and hold messages match fixed phrases. A live agent
    greets and asks an open question ("How can I help you?").
    """
    t = text.lower()
    if any(re.search(p, t) for p in IVR_PATTERNS):
        return "ivr"
    if GREETING.search(t) or t.rstrip().endswith("?"):
        return "human"
    return "ivr"


# ---------------------------------------------------------------- navigator

OPTION_RE = [
    re.compile(r"for ([^,.]+?),?\s+press (\d)", re.I),
    re.compile(r"to ([^,.]+?),?\s+press (\d)", re.I),
    re.compile(r"press (\d)\s+(?:for|to) ([^,.]+)", re.I),
]


def parse_menu(text: str) -> dict[str, str]:
    options: dict[str, str] = {}
    for rx in OPTION_RE:
        for m in rx.finditer(text):
            a, b = m.group(1), m.group(2)
            digit, label = (a, b) if a.isdigit() else (b, a)
            options.setdefault(digit, label.strip().lower())
    return options


@dataclass
class IVRNavigator:
    """Chooses keypad presses from a goal, like Pipecat's IVRNavigator."""

    goal_words: set[str]
    seen: dict[str, int] = field(default_factory=dict)

    def choose(self, menu_text: str) -> tuple[str | None, str]:
        options = parse_menu(menu_text)
        if not options:
            return None, "no menu options heard"
        key = re.sub(r"\W+", " ", menu_text.lower()).strip()
        self.seen[key] = self.seen.get(key, 0) + 1
        if self.seen[key] >= 2 and "0" in options:
            return "0", "same menu twice, bot loop: pressing 0 for an agent"
        if self.seen[key] >= 2:
            return "0", "same menu twice, bot loop: trying 0 for an agent"
        scored = []
        for digit, label in options.items():
            words = set(re.findall(r"[a-z]+", label))
            if "main" in words and "menu" in words:
                continue
            scored.append((len(words & self.goal_words), digit, label))
        scored.sort(reverse=True)
        if scored and scored[0][0] > 0:
            _, digit, label = scored[0]
            return digit, f"matches goal: {label}"
        if "0" in options:
            return "0", "no option matches the goal, asking for an agent"
        return None, "no matching option, waiting"


# ---------------------------------------------------------------- mock agencies

Emit = Callable[[dict], Awaitable[None]]
CheckIn = Callable[..., Awaitable[str]]


@dataclass
class CallContext:
    task: str
    slots: dict
    lang: str
    emit: Emit
    checkin: CheckIn
    hold_seconds: int = 8
    pace: float = 1.0
    result: dict = field(default_factory=dict)


async def _pause(ctx: CallContext, secs: float) -> None:
    await asyncio.sleep(secs * ctx.pace)


async def far_end(ctx: CallContext, text: str, voice: str = "ivr") -> str:
    label = classify_far_end(text)
    await ctx.emit({"type": "call_line", "who": voice, "label": label, "text": text})
    await _pause(ctx, 1.4 + len(text) / 14)  # about real speaking speed
    return label


async def callie_says(ctx: CallContext, text: str) -> None:
    await ctx.emit({"type": "call_line", "who": "callie", "label": "callie", "text": text})
    await _pause(ctx, 1.4 + len(text) / 14)


async def status(ctx: CallContext, text: str) -> None:
    await ctx.emit({"type": "call_status", "status": text})


async def navigate(ctx: CallContext, nav: IVRNavigator, menu_text: str) -> str | None:
    label = await far_end(ctx, menu_text)
    if label != "ivr":
        return None
    digit, why = nav.choose(menu_text)
    if digit:
        await status(ctx, f"In IVR, pressed {digit}")
        await ctx.emit({"type": "dtmf", "digit": digit, "why": why})
        await _pause(ctx, 0.6)
    return digit


async def hold(ctx: CallContext, messages: list[str]) -> None:
    """Hold music with recorded messages. Neither triggers a reply."""
    total = ctx.hold_seconds
    msg_at = {max(1, total * (i + 1) // (len(messages) + 1)): m for i, m in enumerate(messages)}
    for sec in range(total):
        await ctx.emit({"type": "hold_tick", "seconds": sec + 1})
        await ctx.emit({
            "type": "audio_frame", "label": "music",
            "speech_prob": round(random.uniform(0.01, 0.08), 2),
        })
        if sec in msg_at:
            await far_end(ctx, msg_at[sec])
        await _pause(ctx, 1.0)


async def wait_for_human(ctx: CallContext, greeting: str) -> None:
    label = await far_end(ctx, greeting, voice="agent")
    if label == "human":
        await status(ctx, "Talking to agent")
        await ctx.emit({"type": "human_detected"})


async def run_bescom(ctx: CallContext) -> None:
    s = ctx.slots
    nav = IVRNavigator({"english", "billing", "bill", "wrong", "high", "complaint", "complaints"})
    await status(ctx, "Dialing BESCOM 1912")
    await _pause(ctx, 2)
    await navigate(ctx, nav, "Welcome to BESCOM. For Kannada, press 1. For English, press 2.")
    await navigate(ctx, nav, "For new connection, press 1. For billing and payment, press 2. "
                             "For power outage, press 3. To speak to an agent, press 0.")
    await navigate(ctx, nav, "For bill payment status, press 1. For a wrong or high bill complaint, press 2. "
                             "To return to the main menu, press 9.")
    await status(ctx, "On hold")
    await hold(ctx, ["All our agents are busy. Your call is important to us. Please stay on the line.",
                     "Your estimated wait time is 3 minutes."])
    await wait_for_human(ctx, "Hello, BESCOM customer care, this is Ramesh. How can I help you?")
    await callie_says(ctx, f"Hello, I'm Callie, an AI assistant calling on behalf of consumer number "
                           f"{s['cn']}. This month's bill is {s['bill']} rupees, but it is usually about "
                           f"{s['usual']}. Please raise a complaint for a wrong bill.")
    await far_end(ctx, "Okay, I can see this month's reading is unusually high. I'm raising a complaint now.",
                  voice="agent")

    from .i18n import SLOTS  # local import keeps this module free of UI text
    chosen = None
    for i, slot in enumerate(SLOTS):
        ask = ("We can send a meter inspector " if i == 0 else "We can also do ") + slot["en"] + ". Is that okay?"
        await far_end(ctx, ask, voice="agent")
        await callie_says(ctx, "One moment please, let me check with the customer.")
        await status(ctx, "Checking with you")
        ok = await ctx.checkin("slot", slot=slot)
        await status(ctx, "Talking to agent")
        if ok:
            chosen = slot
            await callie_says(ctx, f"Yes, {slot['en']} works for the customer.")
            break
        await callie_says(ctx, "That doesn't work for the customer. Is there another slot?")
    if chosen is None:
        await far_end(ctx, "Okay, the customer can call back to book a visit.", voice="agent")
        chosen = {"en": "to be booked later", "hi": "बाद में तय होगा", "kn": "ನಂತರ ನಿಗದಿ"}
    ref = str(random.randint(40000, 59999))
    await far_end(ctx, f"Done. Your complaint number is {ref}. Is there anything else?", voice="agent")
    await callie_says(ctx, "No, that's all. Thank you!")
    await far_end(ctx, "Thank you for calling BESCOM.", voice="ivr")
    ctx.result = {"ref": ref, "slot": chosen}


async def run_bank(ctx: CallContext) -> None:
    s = ctx.slots
    bank = s["bank"]
    nav = IVRNavigator({"refund", "refunds", "disputed", "transaction", "transactions", "upi"})
    await status(ctx, f"Dialing {bank}")
    await _pause(ctx, 2)
    main_menu = (f"Welcome to {bank} phone banking. For account balance, press 1. For cards, press 2. "
                 "For refunds and disputed transactions, press 3. To speak to an agent, press 0.")
    await navigate(ctx, nav, main_menu)
    await navigate(ctx, nav, "For card refunds, press 1. For UPI and net banking refunds, press 2. "
                             "To return to the main menu, press 9.")
    await far_end(ctx, "Sorry, we could not find a recent transaction on this number. Returning to the main menu.")
    await navigate(ctx, nav, main_menu)  # same menu again: navigator detects the loop and presses 0
    await status(ctx, "On hold")
    await hold(ctx, ["Please stay on the line. Your call will be answered shortly."])
    await wait_for_human(ctx, f"Good afternoon, {bank} phone banking, this is Priya. How may I help you?")
    await callie_says(ctx, f"Hello, I'm Callie, an AI assistant calling on behalf of your customer. "
                           f"A refund of {s['amount']} rupees for transaction {s['txn']} has not reached "
                           f"the account. Can you check its status?")
    await far_end(ctx, "Sure. For verification, I've sent an OTP to the registered mobile number. "
                       "Can you tell me the OTP?", voice="agent")
    await callie_says(ctx, "One moment, let me get that from the customer.")
    await status(ctx, "Checking with you")
    code = await ctx.checkin("otp")
    await status(ctx, "Talking to agent")
    await callie_says(ctx, "The OTP is " + " ".join(code) + ".")
    ref = "RF" + str(random.randint(100000, 999999))
    await far_end(ctx, "Thank you, verified. The refund was stuck at our end, and I've escalated it. "
                       f"Your reference number is {ref}. It will be credited in 5 to 7 working days.",
                  voice="agent")
    await callie_says(ctx, "Thank you, that's all.")
    ctx.result = {"ref": ref}


async def run_call(ctx: CallContext) -> dict:
    runner = run_bescom if ctx.task == "bescom" else run_bank
    await runner(ctx)
    await status(ctx, "Call ended")
    return ctx.result
