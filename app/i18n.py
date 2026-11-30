"""Callie's spoken lines in English, Hindi and Kannada.

Callie always replies in the language the user spoke. Hindi lines keep
English words like "bill", "OTP" and "consumer number" in Latin script,
the way people actually say them.
"""

import re

LANGS = ("en", "hi", "kn")

LINES: dict[str, dict[str, str]] = {
    "greet": {
        "en": "Hi, I'm Callie. Tell me what you need, and I'll make the call.",
        "hi": "नमस्ते, मैं Callie हूँ। बताइए क्या काम है, call मैं कर दूँगी।",
        "kn": "ನಮಸ್ಕಾರ, ನಾನು Callie. ಏನು ಕೆಲಸ ಹೇಳಿ, ಕಾಲ್ ನಾನು ಮಾಡುತ್ತೇನೆ.",
    },
    "ask_task": {
        "en": "I can call BESCOM about a wrong bill, or your bank about a stuck refund. Which one?",
        "hi": "मैं BESCOM bill या bank refund के लिए call कर सकती हूँ। कौनसा?",
        "kn": "ನಾನು BESCOM ಬಿಲ್ ಅಥವಾ ಬ್ಯಾಂಕ್ ರಿಫಂಡ್ ಬಗ್ಗೆ ಕಾಲ್ ಮಾಡಬಹುದು. ಯಾವುದು?",
    },
    "ask_consumer": {
        "en": "Got it. BESCOM, the bill looks wrong. What is your consumer number?",
        "hi": "समझ गई। BESCOM bill गलत आया है। आपका consumer number क्या है?",
        "kn": "ಸರಿ. BESCOM ಬಿಲ್ ತಪ್ಪಾಗಿದೆ. ನಿಮ್ಮ ಕನ್ಸ್ಯೂಮರ್ ನಂಬರ್ ಏನು?",
    },
    "ask_amounts": {
        "en": "How much is this month's bill, and how much do you usually pay?",
        "hi": "इस महीने bill कितना आया, और normally कितना आता है?",
        "kn": "ಈ ತಿಂಗಳ ಬಿಲ್ ಎಷ್ಟು, ಸಾಮಾನ್ಯವಾಗಿ ಎಷ್ಟು ಬರುತ್ತೆ?",
    },
    "ask_usual": {
        "en": "And how much do you usually pay?",
        "hi": "और normally कितना आता है?",
        "kn": "ಸಾಮಾನ್ಯವಾಗಿ ಎಷ್ಟು ಬರುತ್ತೆ?",
    },
    "ask_bank": {
        "en": "Got it, a refund is stuck. Which bank, and how much is the refund?",
        "hi": "समझ गई, refund अटका है। कौनसा bank, और कितने का refund है?",
        "kn": "ಸರಿ, ರಿಫಂಡ್ ಬಾಕಿ ಇದೆ. ಯಾವ ಬ್ಯಾಂಕ್, ಎಷ್ಟು ಹಣ?",
    },
    "ask_refund_amount": {
        "en": "How much is the refund?",
        "hi": "Refund कितने का है?",
        "kn": "ರಿಫಂಡ್ ಎಷ್ಟು?",
    },
    "ask_txn": {
        "en": "What is the transaction ID?",
        "hi": "Transaction ID क्या है?",
        "kn": "ಟ್ರಾನ್ಸಾಕ್ಷನ್ ಐಡಿ ಏನು?",
    },
    "invalid_number": {
        "en": "That number doesn't look right. A consumer number has 10 digits. Please say it digit by digit.",
        "hi": "यह number सही नहीं लग रहा। Consumer number 10 digit का होता है। एक-एक digit करके बोलिए।",
        "kn": "ಆ ನಂಬರ್ ಸರಿ ಇಲ್ಲ. ಕನ್ಸ್ಯೂಮರ್ ನಂಬರ್ 10 ಅಂಕಿ ಇರುತ್ತೆ. ಒಂದೊಂದೇ ಅಂಕಿ ಹೇಳಿ.",
    },
    "invalid_txn": {
        "en": "I didn't catch a transaction ID. Please say it slowly, letter by letter.",
        "hi": "Transaction ID समझ नहीं आया। धीरे-धीरे एक-एक character बोलिए।",
        "kn": "ಟ್ರಾನ್ಸಾಕ್ಷನ್ ಐಡಿ ಸಿಗಲಿಲ್ಲ. ನಿಧಾನವಾಗಿ ಒಂದೊಂದೇ ಅಕ್ಷರ ಹೇಳಿ.",
    },
    "low_conf": {
        "en": "Sorry, it's a bit noisy. Did you say: \"{heard}\"?",
        "hi": "माफ़ कीजिए, थोड़ा शोर है। क्या आपने कहा: \"{heard}\"?",
        "kn": "ಕ್ಷಮಿಸಿ, ಸ್ವಲ್ಪ ಗಲಾಟೆ ಇದೆ. ನೀವು ಹೇಳಿದ್ದು: \"{heard}\"?",
    },
    "say_again": {
        "en": "Okay, please say it again.",
        "hi": "ठीक है, फिर से बोलिए।",
        "kn": "ಸರಿ, ಮತ್ತೆ ಹೇಳಿ.",
    },
    "confirm_bescom": {
        "en": "Consumer number {cn}, bill {bill} rupees instead of {usual}. Shall I call BESCOM?",
        "hi": "Consumer number {cn}, bill {bill} रुपये, normally {usual}। BESCOM को call करूँ?",
        "kn": "ಕನ್ಸ್ಯೂಮರ್ ನಂಬರ್ {cn}, ಬಿಲ್ {bill} ರೂಪಾಯಿ, ಸಾಮಾನ್ಯವಾಗಿ {usual}. BESCOMಗೆ ಕಾಲ್ ಮಾಡಲಾ?",
    },
    "confirm_bank": {
        "en": "{bank} refund of {amount} rupees, transaction {txn}. Shall I call {bank}?",
        "hi": "{bank} का {amount} रुपये का refund, transaction {txn}। {bank} को call करूँ?",
        "kn": "{bank} ರಿಫಂಡ್ {amount} ರೂಪಾಯಿ, ಟ್ರಾನ್ಸಾಕ್ಷನ್ {txn}. {bank}ಗೆ ಕಾಲ್ ಮಾಡಲಾ?",
    },
    "reopen": {
        "en": "No problem. What should I change?",
        "hi": "कोई बात नहीं। क्या बदलना है?",
        "kn": "ಪರವಾಗಿಲ್ಲ. ಏನು ಬದಲಾಯಿಸಬೇಕು?",
    },
    "calling": {
        "en": "Calling now. You can put the phone down. I'll call you only if I need something.",
        "hi": "Call कर रही हूँ। आप phone रख सकते हैं, ज़रूरत पड़ी तो ही call करूँगी।",
        "kn": "ಈಗ ಕಾಲ್ ಮಾಡ್ತಿದ್ದೀನಿ. ಫೋನ್ ಇಡಬಹುದು, ಬೇಕಾದರೆ ಮಾತ್ರ ಕಾಲ್ ಮಾಡ್ತೀನಿ.",
    },
    "checkin_otp": {
        "en": "Quick check-in. The bank agent is asking for the OTP sent to your phone. Please read it out.",
        "hi": "एक मिनट। Bank agent आपके phone पर आया OTP माँग रहा है। OTP बोलिए।",
        "kn": "ಒಂದು ನಿಮಿಷ. ಬ್ಯಾಂಕ್ ಏಜೆಂಟ್ ನಿಮ್ಮ ಫೋನ್‌ಗೆ ಬಂದ OTP ಕೇಳ್ತಿದ್ದಾರೆ. OTP ಹೇಳಿ.",
    },
    "checkin_otp_retry": {
        "en": "An OTP is 4 to 6 digits. Please read it again.",
        "hi": "OTP 4 से 6 digit का होता है। फिर से बोलिए।",
        "kn": "OTP 4ರಿಂದ 6 ಅಂಕಿ ಇರುತ್ತೆ. ಮತ್ತೆ ಹೇಳಿ.",
    },
    "checkin_slot": {
        "en": "Quick check-in. They can send a meter inspector {slot}. Is that okay?",
        "hi": "एक मिनट। वो {slot} meter inspector भेज सकते हैं। ठीक है?",
        "kn": "ಒಂದು ನಿಮಿಷ. {slot} ಮೀಟರ್ ಇನ್ಸ್ಪೆಕ್ಟರ್ ಕಳಿಸ್ತಾರೆ. ಸರಿನಾ?",
    },
    "checkin_unclear": {
        "en": "Sorry, is that a yes or a no?",
        "hi": "माफ़ कीजिए, हाँ या ना?",
        "kn": "ಕ್ಷಮಿಸಿ, ಹೌದಾ ಇಲ್ಲವಾ?",
    },
    "done_bescom": {
        "en": "Done. Complaint number {ref}. The inspection is {slot}. I've sent the details on WhatsApp.",
        "hi": "हो गया। Complaint number {ref}। Inspection {slot} है। Details WhatsApp पर भेज दी हैं।",
        "kn": "ಆಯ್ತು. ಕಂಪ್ಲೇಂಟ್ ನಂಬರ್ {ref}. ಇನ್ಸ್ಪೆಕ್ಷನ್ {slot}. ವಿವರ WhatsAppನಲ್ಲಿ ಕಳಿಸಿದ್ದೀನಿ.",
    },
    "done_bank": {
        "en": "Done. Refund reference {ref}. The money will reach your account in 5 to 7 working days. Details are on WhatsApp.",
        "hi": "हो गया। Refund reference {ref}। पैसे 5 से 7 working days में आ जाएँगे। Details WhatsApp पर हैं।",
        "kn": "ಆಯ್ತು. ರಿಫಂಡ್ ರೆಫರೆನ್ಸ್ {ref}. 5ರಿಂದ 7 ಕೆಲಸದ ದಿನಗಳಲ್ಲಿ ಹಣ ಬರುತ್ತೆ. ವಿವರ WhatsAppನಲ್ಲಿ ಇದೆ.",
    },
    "failed": {
        "en": "I couldn't finish this call. I'll try again in 2 minutes and update you on WhatsApp.",
        "hi": "यह call पूरी नहीं हो पाई। 2 मिनट में फिर try करूँगी और WhatsApp पर बताऊँगी।",
        "kn": "ಈ ಕಾಲ್ ಮುಗಿಸಲು ಆಗಲಿಲ್ಲ. 2 ನಿಮಿಷದಲ್ಲಿ ಮತ್ತೆ ಪ್ರಯತ್ನಿಸಿ WhatsAppನಲ್ಲಿ ತಿಳಿಸುತ್ತೇನೆ.",
    },
}

# Inspection slots the mock BESCOM agent offers, per language.
SLOTS = [
    {"en": "tomorrow between 10 and 1", "hi": "कल 10 से 1 के बीच", "kn": "ನಾಳೆ 10ರಿಂದ 1ರ ಒಳಗೆ"},
    {"en": "on Thursday between 2 and 5", "hi": "गुरुवार 2 से 5 के बीच", "kn": "ಗುರುವಾರ 2ರಿಂದ 5ರ ಒಳಗೆ"},
]


def say(key: str, lang: str, **kw) -> str:
    lang = lang if lang in LANGS else "en"
    return LINES[key][lang].format(**kw)


HI_MARKERS = {
    "hai", "hain", "karo", "kar", "karna", "kya", "nahi", "nahin", "aaya", "aya", "mera", "meri",
    "mujhe", "paisa", "paise", "haan", "ka", "ki", "ke", "se", "din", "bijli", "bhai", "kitna",
    "chahiye", "ho", "gaya", "theek", "thik", "batao", "wapas",
}
KN_MARKERS = {
    "beku", "maadi", "madi", "illa", "houdu", "howdu", "sari", "bandide", "nanna", "nange",
    "yaake", "yenu", "enu", "aagide", "agide", "kodi", "helri", "barli", "duddu",
}


def detect_lang(text: str, current: str | None = None) -> str:
    """Pick the reply language from the user's own words.

    Script wins first (Kannada or Devanagari). For romanised code-mixed
    speech like "bill double aaya hai", count Hindi and Kannada marker
    words. With no signal, keep the language already in use.
    """
    if re.search(r"[ಀ-೿]", text):
        return "kn"
    if re.search(r"[ऀ-ॿ]", text):
        return "hi"
    words = set(re.findall(r"[a-z]+", text.lower()))
    hi, kn = len(words & HI_MARKERS), len(words & KN_MARKERS)
    if kn > hi and kn >= 1:
        return "kn"
    if hi > kn and hi >= 1:
        return "hi"
    if current:
        return current
    return "en"
