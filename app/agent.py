"""Callie's conversation with the user: intake, read-back, check-ins, result.

One Session lives per browser connection. It takes transcribed user
speech (with the speech-to-text confidence), keeps the user's language,
asks only for what the call needs, and never confirms anything on the
call without the user's spoken yes.
"""

import asyncio
import os
from typing import Awaitable, Callable

from . import parse
from .call_sim import CallContext, run_call
from .i18n import detect_lang, say

LOW_CONFIDENCE = float(os.getenv("LOW_CONFIDENCE", "0.7"))
HOLD_SECONDS = int(os.getenv("HOLD_SECONDS", "3"))
CALL_PACE = float(os.getenv("CALL_PACE", "1"))

Send = Callable[[dict], Awaitable[None]]


def spaced(digits: str) -> str:
    """Read numbers back digit by digit so nobody hears "one billion"."""
    return " ".join(digits)


# The prototype runs one outbound call at a time across the whole server.
# Starting a new call hangs up any call still running in another session.
_active: "Session | None" = None


class Session:
    def __init__(self, send: Send):
        self.send = send
        self.lang = "en"
        self.lang_locked = False
        self.state = "intake"
        self.task: str | None = None
        self.slots: dict = {}
        self.unsure_text: str | None = None
        self.checkin_q: asyncio.Queue[str] | None = None
        self.call_task: asyncio.Task | None = None

    # ------------------------------------------------------------ output

    async def callie(self, key: str, **kw) -> None:
        await self.send({"type": "callie", "text": say(key, self.lang, **kw), "lang": self.lang})

    async def start(self) -> None:
        await self.callie("greet")

    # ------------------------------------------------------------ input

    async def handle(self, text: str, confidence: float | None = None) -> None:
        text = (text or "").strip()
        if not text:
            return
        new_lang = detect_lang(text, self.lang if self.lang_locked else None)
        if new_lang != self.lang:
            self.lang = new_lang
            await self.send({"type": "lang", "lang": self.lang})
        self.lang_locked = True
        await self.send({"type": "user", "text": text, "confidence": confidence})

        if self.checkin_q is not None:
            await self.checkin_q.put(text)
            return

        if self.unsure_text is not None:
            answer = parse.yes_no(text)
            heard, self.unsure_text = self.unsure_text, None
            if answer is True:
                text = heard
            elif answer is False:
                await self.callie("say_again")
                return
            else:
                # Not a clear yes or no: keep what we heard before, plus this.
                text = f"{heard} {text}"
        elif confidence is not None and confidence < LOW_CONFIDENCE:
            self.unsure_text = text
            await self.callie("low_conf", heard=text)
            return

        if self.state == "calling":
            await self.send({"type": "callie", "lang": self.lang, "text": {
                "en": "I'm on the call now. I'll update you as soon as it's done.",
                "hi": "मैं अभी call पर हूँ। काम होते ही बताऊँगी।",
                "kn": "ನಾನು ಈಗ ಕಾಲ್‌ನಲ್ಲಿದ್ದೀನಿ. ಮುಗಿದ ತಕ್ಷಣ ಹೇಳ್ತೀನಿ.",
            }[self.lang]})
            return
        if self.state == "done":
            self.state, self.task, self.slots = "intake", None, {}

        if self.state == "confirm":
            answer = parse.yes_no(text)
            if answer is True:
                await self.start_call()
                return
            if answer is False:
                self.state = "intake"
                self.slots["_reopened"] = True
                await self.callie("reopen")
                return
        await self.intake(text)

    # ------------------------------------------------------------ intake

    def missing(self) -> str | None:
        order = ["cn", "bill", "usual"] if self.task == "bescom" else ["bank", "amount", "txn"]
        for slot in order:
            if slot not in self.slots:
                return slot
        return None

    async def intake(self, text: str) -> None:
        found_task = parse.task(text)
        if found_task and found_task != self.task and not self.slots.get("_reopened"):
            self.task, self.slots = found_task, {}
        if not self.task:
            await self.callie("ask_task")
            return
        expecting = self.missing()
        error = self.fill_bescom(text, expecting) if self.task == "bescom" else self.fill_bank(text, expecting)
        if error:
            await self.callie(error)
            return
        nxt = self.missing()
        if nxt is None:
            self.state = "confirm"
            if self.task == "bescom":
                await self.callie("confirm_bescom", cn=spaced(self.slots["cn"]),
                                  bill=self.slots["bill"], usual=self.slots["usual"])
            else:
                await self.callie("confirm_bank", bank=self.slots["bank"], amount=self.slots["amount"],
                                  txn=spaced(self.slots["txn"]))
            await self.send({"type": "slots", "task": self.task, "slots": self.public_slots()})
            return
        await self.send({"type": "slots", "task": self.task, "slots": self.public_slots()})
        prompts = {
            "cn": "ask_consumer", "bill": "ask_amounts", "usual": "ask_usual",
            "bank": "ask_bank", "amount": "ask_refund_amount", "txn": "ask_txn",
        }
        await self.callie(prompts[nxt])

    def fill_bescom(self, text: str, expecting: str | None) -> str | None:
        cn = parse.consumer_number(text)
        if cn:
            self.slots["cn"] = cn
            return None
        if expecting == "cn" and parse.digit_runs(text):
            # Callie asked for the consumer number. Digits that don't make 10
            # are a misheard number, never a bill amount.
            return "invalid_number"
        values = [a for a in parse.amounts(text) if a < 1_000_000]
        for slot in ("bill", "usual"):
            if values and (slot not in self.slots or self.slots.get("_reopened")):
                self.slots[slot] = values.pop(0)
        all_toks = parse.tokens(text)
        toks = {t for i, t in enumerate(all_toks) if not parse.is_dictation_repeat(all_toks, i)}
        if toks & {"double", "dugna", "doguna", "दोगुना", "डबल", "ಡಬಲ್"}:
            self.slots["_double"] = True  # "bill double aaya" means usual = half
        if "bill" in self.slots and "usual" not in self.slots and self.slots.get("_double"):
            self.slots["usual"] = self.slots["bill"] // 2
        self.slots.pop("_reopened", None)
        return None

    def fill_bank(self, text: str, expecting: str | None) -> str | None:
        bank = parse.bank_name(text)
        if bank:
            self.slots["bank"] = bank
        toks = set(parse.tokens(text))
        txn_hint = expecting == "txn" or toks & {"transaction", "txn", "utr", "id", "reference"}
        txn = parse.transaction_id(text) if txn_hint else None
        if txn:
            self.slots["txn"] = txn
        elif expecting == "txn":
            return "invalid_txn"
        if not txn and ("amount" not in self.slots or self.slots.get("_reopened")):
            values = [a for a in parse.amounts(text) if a < 1_000_000]
            if values:
                self.slots["amount"] = values[0]
        if "bank" not in self.slots and "amount" in self.slots:
            self.slots["bank"] = "your bank"
        self.slots.pop("_reopened", None)
        return None

    def public_slots(self) -> dict:
        return {k: v for k, v in self.slots.items() if not k.startswith("_")}

    # ------------------------------------------------------------ the call

    async def start_call(self) -> None:
        global _active
        if _active is not None and _active is not self:
            await _active.hang_up("Call ended: a newer call started")
        _active = self
        self.state = "calling"
        await self.callie("calling")
        await self.send({"type": "call_start", "task": self.task, "slots": self.public_slots()})
        ctx = CallContext(task=self.task, slots=dict(self.slots), lang=self.lang, emit=self.send,
                          checkin=self.checkin, hold_seconds=HOLD_SECONDS, pace=CALL_PACE)
        self.call_task = asyncio.create_task(self.run(ctx))

    async def hang_up(self, reason: str | None = None) -> None:
        """Cancel this session's call, if one is running."""
        global _active
        task, self.call_task = self.call_task, None
        if task and not task.done():
            task.cancel()
        if task and reason:
            try:
                await self.send({"type": "call_status", "status": reason})
            except Exception:  # noqa: BLE001 - the socket may already be closed
                pass
        self.checkin_q = None
        self.state = "intake"
        if _active is self:
            _active = None

    async def run(self, ctx: CallContext) -> None:
        try:
            result = await run_call(ctx)
        except Exception as exc:  # noqa: BLE001 - any failure ends the call politely
            await self.send({"type": "call_status", "status": f"Call failed: {exc}"})
            await self.callie("failed")
            self.state = "done"
            return
        await self.finish(result)
        global _active
        if _active is self:
            _active = None

    async def checkin(self, kind: str, slot: dict | None = None):
        """Ask the user mid-call. Returns True/False for decisions, digits for an OTP."""
        self.checkin_q = asyncio.Queue()
        await self.send({"type": "checkin", "kind": kind})
        try:
            if kind == "otp":
                await self.callie("checkin_otp")
                for _ in range(3):
                    code = parse.otp(await self.checkin_q.get())
                    if code:
                        await self.send({"type": "checkin_done", "kind": kind})
                        return code  # passed straight to the agent, never stored
                    await self.callie("checkin_otp_retry")
                raise RuntimeError("no OTP from the user")
            await self.callie("checkin_slot", slot=slot[self.lang])
            while True:
                answer = parse.yes_no(await self.checkin_q.get())
                if answer is not None:
                    await self.send({"type": "checkin_done", "kind": kind})
                    return answer
                await self.callie("checkin_unclear")
        finally:
            self.checkin_q = None

    async def finish(self, result: dict) -> None:
        self.state = "done"
        if self.task == "bescom":
            key, kw = "done_bescom", {"ref": result["ref"], "slot": result["slot"][self.lang]}
        else:
            key, kw = "done_bank", {"ref": result["ref"]}
        text = say(key, self.lang, **kw)
        await self.send({"type": "callie", "text": text, "lang": self.lang})
        await self.send({"type": "summary", "task": self.task, "text": text, "lang": self.lang,
                         "ref": result["ref"]})
