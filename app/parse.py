"""Pull tasks, numbers and yes/no answers out of messy spoken text.

Speech-to-text output for Indian users mixes scripts, spells digits out
("ek do teen"), and splits long numbers into groups. These helpers turn
that into clean values Callie can validate and read back.
"""

import difflib
import re

DIGIT_WORDS = {
    # English
    "zero": "0", "oh": "0", "one": "1", "two": "2", "three": "3", "four": "4",
    "five": "5", "six": "6", "seven": "7", "eight": "8", "nine": "9",
    # Hindi, romanised and Devanagari
    "shunya": "0", "ek": "1", "do": "2", "teen": "3", "char": "4", "chaar": "4",
    "paanch": "5", "panch": "5", "chhe": "6", "che": "6", "saat": "7", "aath": "8", "nau": "9",
    "शून्य": "0", "एक": "1", "दो": "2", "तीन": "3", "चार": "4", "पांच": "5", "पाँच": "5",
    "छह": "6", "छः": "6", "सात": "7", "आठ": "8", "नौ": "9",
    # Kannada, romanised and Kannada script
    "sonne": "0", "ondu": "1", "eradu": "2", "mooru": "3", "naalku": "4", "aidu": "5",
    "aaru": "6", "elu": "7", "entu": "8", "ombattu": "9",
    "ಸೊನ್ನೆ": "0", "ಒಂದು": "1", "ಎರಡು": "2", "ಮೂರು": "3", "ನಾಲ್ಕು": "4", "ಐದು": "5",
    "ಆರು": "6", "ಏಳು": "7", "ಎಂಟು": "8", "ಒಂಬತ್ತು": "9",
}

# Native digits that speech-to-text sometimes returns.
NATIVE_DIGITS = str.maketrans("०१२३४५६७८९೦೧೨೩೪೫೬೭೮೯", "01234567890123456789")

YES = {
    "yes", "yeah", "yep", "ok", "okay", "sure", "haan", "han", "haa", "ha", "ji", "theek", "thik",
    "sahi", "sari", "houdu", "howdu", "aagli", "agli", "correct", "right", "done",
    "हाँ", "हां", "हा", "हाँजी", "जी", "ठीक", "सही", "ಹೌದು", "ಸರಿ", "ಆಗ್ಲಿ", "ಹಾ",
    "હા", "ହଁ", "হ্যাঁ", "ஆமா", "అవును", "അതെ", "ho", "हो",
}
NO = {
    "no", "nope", "nah", "nahi", "nahin", "mat", "illa", "beda", "wrong", "galat", "change",
    "नहीं", "ना", "मत", "गलत", "ಇಲ್ಲ", "ಬೇಡ", "ತಪ್ಪು",
}

BESCOM_WORDS = {"bescom", "bijli", "electricity", "current", "light", "meter", "बिजली", "ಕರೆಂಟ್", "ವಿದ್ಯುತ್"}
BILL_WORDS = {"bill", "बिल", "ಬಿಲ್"}
REFUND_WORDS = {"refund", "रिफंड", "ರಿಫಂಡ್", "money", "paisa", "paise", "पैसे", "ದುಡ್ಡು", "duddu", "wapas", "vapas"}
BANKS = {
    "hdfc": "HDFC Bank", "sbi": "SBI", "icici": "ICICI Bank", "axis": "Axis Bank",
    "kotak": "Kotak Bank", "canara": "Canara Bank", "paytm": "Paytm", "bank": None,
}


def tokens(text: str) -> list[str]:
    text = text.translate(NATIVE_DIGITS).lower()
    return re.findall(r"[\w\u0900-\u0DFF]+", text)  # all Indic scripts


# Indian number dictation: "double one" is 11, "triple zero" is 000.
REPEAT_WORDS = {"double": 2, "triple": 3, "डबल": 2, "ट्रिपल": 3, "ಡಬಲ್": 2, "ಟ್ರಿಪಲ್": 3}


def is_dictation_repeat(toks: list[str], i: int) -> bool:
    """True when toks[i] is "double"/"triple" followed by a digit, as in "double 1"."""
    if toks[i] not in REPEAT_WORDS or i + 1 >= len(toks):
        return False
    nxt = toks[i + 1]
    return nxt in DIGIT_WORDS or nxt.isdigit()


def digit_runs(text: str) -> list[str]:
    """All runs of digits after spoken digits are converted and groups merged."""
    parts: list[str] = []
    current = ""
    toks = tokens(text.replace(",", ""))
    repeat = 1
    for i, tok in enumerate(toks):
        if is_dictation_repeat(toks, i):
            repeat = REPEAT_WORDS[tok]
            continue
        digit = DIGIT_WORDS.get(tok, tok if tok.isdigit() else None)
        if digit is not None:
            current += digit[0] * repeat + digit[1:]
            repeat = 1
        else:
            if current:
                parts.append(current)
            current = ""
    if current:
        parts.append(current)
    return parts


def amounts(text: str) -> list[int]:
    """Rupee amounts, with "2,400", "2.4k" and "4 hazaar" style forms."""
    t = text.lower().translate(NATIVE_DIGITS)
    found: list[int] = []
    for m in re.finditer(r"(\d+(?:[.,]\d+)*)\s*(k|hazaar|hazar|thousand|हज़ार|हजार|ಸಾವಿರ)?", t):
        raw, mult = m.group(1), m.group(2)
        num = float(raw.replace(",", "")) if raw.count(".") <= 1 else 0
        if mult:
            num *= 1000
        if 1 <= num < 10_000_000:
            found.append(int(num))
    return found


def consumer_number(text: str) -> str | None:
    runs = digit_runs(text)
    joined = "".join(runs)
    for run in runs + [joined]:
        if len(run) == 10:
            return run
    return None


def any_long_number(text: str) -> bool:
    return any(len(r) >= 6 for r in digit_runs(text))


def otp(text: str) -> str | None:
    joined = "".join(digit_runs(text))
    return joined if 4 <= len(joined) <= 6 else None


def transaction_id(text: str) -> str | None:
    """Bank transaction IDs: 8+ alphanumeric characters with at least 4 digits."""
    compact = text.upper().replace(" ", "")
    for m in re.finditer(r"[A-Z0-9]{8,22}", compact):
        cand = m.group(0)
        if sum(c.isdigit() for c in cand) >= 4:
            return cand
    joined = "".join(digit_runs(text))
    return joined if len(joined) >= 8 else None


def bank_name(text: str) -> str | None:
    for tok in tokens(text):
        if tok in BANKS and BANKS[tok]:
            return BANKS[tok]
    return None


def yes_no(text: str) -> bool | None:
    toks = set(tokens(text))
    if toks & NO:
        return False
    if toks & YES:
        return True
    return None


# Spellings speech-to-text produces for "BESCOM" when it isn't boosted.
BESCOM_FUZZY = ("bescom", "bescum", "bestcom", "bestcum", "beskom", "bescon", "biscom", "biskom",
                "बेस्कॉम", "बेसकॉम", "बेस्कोम", "बिस्कॉम", "बिसकॉम", "ಬೆಸ್ಕಾಂ")
NOT_BESCOM = {"become", "becomes", "biscuit", "bistro"}


def sounds_like_bescom(tok: str) -> bool:
    """Close misspellings like "Biscom" or "Beskam", by similarity to "bescom"."""
    if tok in NOT_BESCOM or not tok.startswith("b") or not 5 <= len(tok) <= 9:
        return False
    return difflib.SequenceMatcher(None, tok, "bescom").ratio() >= 0.8


def task(text: str) -> str | None:
    low = text.lower()
    if any(f in low for f in BESCOM_FUZZY) or any(sounds_like_bescom(t) for t in tokens(text)):
        return "bescom"
    toks = set(tokens(text))
    if any(t.endswith("bill") for t in toks):
        toks.add("bill")
    if toks & BESCOM_WORDS or ("bill" in toks and not toks & REFUND_WORDS):
        return "bescom"
    if toks & REFUND_WORDS or (toks & set(BANKS)):
        return "bank"
    if toks & BILL_WORDS:
        return "bescom"
    return None
