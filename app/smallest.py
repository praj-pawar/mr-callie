"""Smallest AI speech: Pulse speech-to-text and Lightning text-to-speech.

STT uses the Pulse streaming WebSocket with language=indic: one unified
model for English plus nine Indian languages, including code-mixed
speech. TTS uses Lightning v3.1 Pro.
"""

import asyncio
import json
import os
from urllib.parse import urlencode

import httpx
import websockets

API_KEY = os.getenv("SMALLEST_API_KEY", "").strip()
# "hi" is Pulse's mixed-script Hindi mode: Hindi, English and Hinglish in one
# stream. It is far more accurate than the ten-language "indic" auto-detect,
# which sometimes writes Hindi speech in Gujarati or Malayalam script.
STT_LANGUAGE = os.getenv("STT_LANGUAGE", "hi")
# Once the user is talking to Callie in Kannada, transcribe in Kannada.
STT_BY_SESSION_LANG = {"kn": "kn"}
TTS_MODEL = os.getenv("SMALLEST_TTS_MODEL", "lightning_v3.1_pro")
TTS_VOICE = os.getenv("SMALLEST_VOICE_ID", "meher")


class KeyNotSet(RuntimeError):
    pass


def enabled() -> bool:
    return bool(API_KEY)


async def transcribe(pcm16k: bytes, session_lang: str = "en") -> dict:
    """Send 16 kHz mono 16-bit PCM to Pulse; return text and mean word confidence."""
    if not API_KEY:
        raise KeyNotSet("SMALLEST_API_KEY is not set")
    query = urlencode({
        "model": "pulse", "language": STT_BY_SESSION_LANG.get(session_lang, STT_LANGUAGE), "encoding": "linear16",
        "sample_rate": "16000", "word_timestamps": "true", "numerals": "true",
        # Boost agency and banking words that general models mishear ("Bestcum").
        "keywords": os.getenv("STT_KEYWORDS", "BESCOM:4,HDFC:3,ICICI:3,SBI:3,OTP:3,refund:2,consumer:2"),
    })
    url = f"wss://api.smallest.ai/waves/v1/stt/live?{query}"
    finals: list[str] = []
    confidences: list[float] = []
    language = None
    async with websockets.connect(url, additional_headers={"Authorization": f"Bearer {API_KEY}"},
                                  open_timeout=10) as ws:
        chunk = 3200  # 100 ms of audio
        for i in range(0, len(pcm16k), chunk):
            await ws.send(pcm16k[i:i + chunk])
        await ws.send(json.dumps({"type": "finalize"}))
        await ws.send(json.dumps({"type": "close_stream"}))
        try:
            async with asyncio.timeout(12):
                async for message in ws:
                    if isinstance(message, bytes):
                        continue
                    data = json.loads(message)
                    if data.get("is_final") and data.get("transcript", "").strip():
                        finals.append(data["transcript"].strip())
                        language = data.get("language") or language
                        for w in data.get("words") or []:
                            if isinstance(w.get("confidence"), (int, float)):
                                confidences.append(float(w["confidence"]))
                    if data.get("is_last"):
                        break
        except TimeoutError:
            pass
    confidence = sum(confidences) / len(confidences) if confidences else None
    return {"text": " ".join(finals), "confidence": confidence, "language": language}


# One Lightning v3.1 Pro voice per speaker, all Indian-accented, so a call
# sounds like a call: a formal IVR announcer, a male utility agent, a female
# bank agent, and Callie herself. Each can be overridden with an env var.
ROLE_VOICES = {
    "callie": TTS_VOICE,
    "ivr": os.getenv("VOICE_IVR", "aditi"),
    "agent_male": os.getenv("VOICE_AGENT_MALE", "rakesh"),
    "agent_female": os.getenv("VOICE_AGENT_FEMALE", "avni"),
}


async def speak(text: str, lang: str, role: str = "callie") -> bytes:
    """Lightning v3.1 Pro, WAV at 24 kHz. Falls back to auto routing on a language error."""
    if not API_KEY:
        raise KeyNotSet("SMALLEST_API_KEY is not set")
    voice = ROLE_VOICES.get(role, TTS_VOICE)
    body = {"text": text, "voice_id": voice, "model": TTS_MODEL, "language": lang,
            "sample_rate": 24000, "output_format": "wav"}
    headers = {"Authorization": f"Bearer {API_KEY}"}
    async with httpx.AsyncClient(timeout=30) as client:
        r = await client.post("https://api.smallest.ai/waves/v1/tts", json=body, headers=headers)
        if r.status_code == 400:
            body["language"] = "auto"
            r = await client.post("https://api.smallest.ai/waves/v1/tts", json=body, headers=headers)
        r.raise_for_status()
        return r.content
