"""End-to-end checks of both call scenarios, without any API keys."""

import asyncio
import os

os.environ["CALL_PACE"] = "0"
os.environ["HOLD_SECONDS"] = "3"

from app.agent import Session  # noqa: E402
from app import parse  # noqa: E402


async def run(script, answers):
    events = []
    q = asyncio.Queue()

    async def send(e):
        events.append(e)
        if e["type"] == "checkin":
            await q.put(e["kind"])

    s = Session(send)
    await s.start()
    for text, conf in script:
        await s.handle(text, conf)
    for ans in answers:
        await asyncio.wait_for(q.get(), 5)
        await asyncio.sleep(0)
        await s.handle(ans)
    await asyncio.wait_for(s.call_task, 10)
    return events


def test_bescom_hinglish_with_noise_and_bad_number():
    ev = asyncio.run(run([
        ("BESCOM bill double aaya hai, complaint karo", 0.92),
        ("98765 4321", 0.9),                 # 9 digits: invalid
        ("nine eight seven six five four three two one zero", 0.55),  # noisy
        ("haan", 0.95),
        ("bill 4,200 aaya", 0.9),            # double -> usual 2100
        ("haan", 0.9),
    ], ["nahi", "haan"]))
    says = [e["text"] for e in ev if e["type"] == "callie"]
    assert any("10 digit" in t for t in says)
    assert any("शोर" in t for t in says)
    summary = [e for e in ev if e["type"] == "summary"][0]
    assert summary["lang"] == "hi" and "गुरुवार" in summary["text"]
    dtmf = [e["digit"] for e in ev if e["type"] == "dtmf"]
    assert dtmf == ["2", "2", "2"]
    assert any(e["type"] == "human_detected" for e in ev)


def test_bank_english_loop_and_otp():
    ev = asyncio.run(run([
        ("My HDFC refund of 2,400 is stuck for 10 days", 0.9),
        ("transaction id is UTR 4123 5678 9012", 0.9),
        ("yes", 0.9),
    ], ["it is 4 8 2 1 9 3"]))
    dtmf = [e for e in ev if e["type"] == "dtmf"]
    assert [d["digit"] for d in dtmf] == ["3", "2", "0"]
    assert "loop" in dtmf[-1]["why"]
    lines = [e["text"] for e in ev if e["type"] == "call_line" and e["who"] == "callie"]
    assert any("4 8 2 1 9 3" in t for t in lines)
    assert [e for e in ev if e["type"] == "summary"][0]["text"].startswith("Done. Refund reference RF")


def test_reply_language_detection():
    from app.i18n import detect_lang
    assert detect_lang("ನನ್ನ BESCOM ಬಿಲ್ ಡಬಲ್ ಬಂದಿದೆ") == "kn"
    assert detect_lang("refund wapas nahi aaya") == "hi"
    assert detect_lang("my refund is stuck") == "en"


def test_parsers():
    assert parse.consumer_number("ek do teen chaar paanch chhe saat aath nau shunya") == "1234567890"
    assert parse.amounts("bill 4,200 aaya, normally 2.1k") == [4200, 2100]
    assert parse.otp("OTP ೪೮೨೧") == "4821"
    assert parse.yes_no("ಹೌದು") is True and parse.yes_no("nahi") is False


def test_kannada_bescom_end_to_end():
    ev = asyncio.run(run([
        ("ನನ್ನ BESCOM ಬಿಲ್ ಡಬಲ್ ಬಂದಿದೆ, ಕಂಪ್ಲೇಂಟ್ ಮಾಡಿ", 0.92),
        ("ಒಂಬತ್ತು ಎಂಟು ಏಳು ಆರು ಐದು ನಾಲ್ಕು ಮೂರು ಎರಡು ಒಂದು ಸೊನ್ನೆ", 0.9),
        ("ಬಿಲ್ 3600 ಬಂದಿದೆ", 0.9),
        ("ಹೌದು", 0.95),
    ], ["ಹೌದು ಸರಿ"]))
    summary = [e for e in ev if e["type"] == "summary"][0]
    assert summary["lang"] == "kn" and "ಕಂಪ್ಲೇಂಟ್" in summary["text"]
    confirm = [e["text"] for e in ev if e["type"] == "callie" and "1800" in e["text"]]
    assert confirm, "double bill should set usual to half"


def test_task_survives_misheard_agency_name():
    # Real Pulse output for "BESCOM bill double aaya hai, complaint karo"
    assert parse.task("Bestcumbill double आया है complaint करो।") == "bescom"
    assert parse.task("ನನ್ನ ಬಿಲ್ ಡಬಲ್ ಬಂದಿದೆ") == "bescom"


def test_only_one_call_runs_at_a_time():
    async def go():
        os.environ["CALL_PACE"] = "0"
        import app.agent as agent
        agent.CALL_PACE = 0.05
        events_a, events_b = [], []

        async def send_a(e): events_a.append(e)
        async def send_b(e): events_b.append(e)

        a, b = agent.Session(send_a), agent.Session(send_b)
        for s in (a, b):
            await s.handle("My HDFC refund of 2,400 is stuck", 0.9)
            await s.handle("transaction id UTR 412345678901", 0.9)
        await a.handle("yes", 0.9)
        await asyncio.sleep(0.2)
        await b.handle("yes", 0.9)
        await asyncio.sleep(0.1)
        assert a.call_task is None and a.state == "intake"
        assert any(e.get("status", "").startswith("Call ended: a newer") for e in events_a)
        assert b.call_task is not None and not b.call_task.done()
        await b.hang_up()
        agent.CALL_PACE = 0
    asyncio.run(go())


def test_dictated_double_digits():
    from app import parse
    assert parse.consumer_number("80730 double 185 zero.") == "8073011850"
    assert parse.consumer_number("nine eight triple seven 6 5 4 3 2") == "9877765432"


def test_numbers_asked_for_consumer_number_never_become_bill():
    from app.agent import Session

    async def noop(_):
        pass
    s = Session(noop)
    s.task = "bescom"
    s.slots = {"_double": True}
    assert s.fill_bescom("80730 18", "cn") == "invalid_number"
    assert "bill" not in s.slots
    assert s.fill_bescom("80730 double 185 zero", "cn") is None
    assert s.slots["cn"] == "8073011850" and "bill" not in s.slots


def test_misheard_bescom_and_regional_yes():
    from app import parse
    assert parse.task("अरे Biscom का bill double आया है") == "bescom"
    assert parse.task("Bescam complaint") == "bescom"
    assert parse.task("it will become a problem") is None
    assert parse.yes_no("હા") is True and parse.yes_no("हा") is True
