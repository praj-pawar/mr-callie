# Mr. Callie: your calls, carried

Mr. Callie is a voice agent that makes customer-care and government helpline calls for you. You say what you need in your own language, in one sentence. Callie asks only for the details the call needs, reads them back, and makes the call. It gets through the IVR menu, waits through hold music, and talks to the agent once a real person answers. It checks with you by voice before sharing an OTP or agreeing to anything. You get the result as a WhatsApp-style voice note and text summary in your language.

## Run it

```bash
docker compose up --build
```

Then open http://localhost:3000.

The app starts without any keys. Without `SMALLEST_API_KEY`, the mic shows "key not set" and you type to Callie instead, and voices fall back to the browser's own.

For real voice, copy `.env.example` to `.env` and set `SMALLEST_API_KEY`. Then hold the mic button, or the space bar, and talk.

## What happens on a call

1. **Intent.** "BESCOM bill double aaya hai, complaint karo." Callie detects the task and the language, then replies in Hindi.
2. **Fill the gaps.** Callie asks for the consumer number, then the bill amount. "Double" in the first sentence means the usual bill is half.
3. **Read-back.** Callie reads the numbers back digit by digit and asks "BESCOM को call करूँ?". A yes in any supported language starts the call. A no reopens the question.
4. **Call.** The IVR navigator reads each menu, presses the option that matches its goal, and shows why. Hold music and recorded messages are classified as IVR and never get a reply. A greeting with an open question counts as a live human, and Callie explains the issue.
5. **Check-in.** When the agent asks for an OTP or a decision, Callie puts them on hold and asks you. Nothing is confirmed without your spoken answer. The OTP is passed straight through and never stored.
6. **Result.** The complaint number or refund reference comes back as a spoken line and a WhatsApp summary.

## When things go wrong

| Situation | What Callie does |
|---|---|
| Noisy audio (low confidence) | Mean word confidence from Pulse below 0.7 means Callie repeats what it heard and asks yes or no. It never guesses silently. |
| Wrong or partial number | Consumer numbers must be 10 digits, OTPs 4 to 6. Otherwise Callie asks again, digit by digit. Spoken digits in English, Hindi and Kannada are understood. |
| Mixed languages | Pulse streaming in `language=hi` mode transcribes Hindi, English and Hinglish in one stream (switching to `kn` once you speak Kannada). Callie detects the reply language from script and marker words. |
| Hold music | Labelled as music with a low speech probability. Callie stays quiet. |
| IVR bot loop | The same menu twice means a loop, so Callie presses 0 for an agent. The bank call shows this. |
| User talks over Callie | Pressing the mic stops Callie's voice instantly (barge-in). |
| Unclear check-in answer | Callie asks "yes or no?" again. A declined slot makes Callie ask the agent for another. |
| Call failure | Callie tells the user and promises a retry and a WhatsApp update. |

## Built with

- **Smallest AI Pulse** for streaming speech-to-text, over a WebSocket with `language=hi`, Pulse's mixed Hindi-English mode, and `kn` for Kannada conversations. Set `STT_LANGUAGE=indic` to auto-detect across ten languages instead.
- **Smallest AI Lightning v3.1 Pro** for text-to-speech, with one Indian-accented voice per speaker. Callie is Meher, the IVR announcer is Aditi, the BESCOM agent is Rakesh and the bank agent is Avni. Turn on "Listen in" to hear the call in those voices.
- **FastAPI** for the server and the session WebSocket, with plain HTML, CSS and JS for the app.

## What's simulated in this prototype

Your conversation with Callie is always live: you talk (or type), and you answer her check-ins yourself. Only the far end of the call is simulated. The agencies on the other end are mock lines that run inside the app. They are a BESCOM-style utility IVR and a bank IVR, each with menus, hold messages and a scripted agent. That lets the whole call run on demand without dialling real helplines. Callie's own side is real logic: menu parsing, goal matching, loop detection, IVR versus human classification and check-ins. The WhatsApp summary is shown in the app rather than sent.

The phone version replaces the mock lines with Twilio outbound calls, run through Pipecat. It uses Pipecat's Twilio serializer, Silero VAD, IVR navigator and voicemail detector. A Twilio Conference bridges the user in when they want to join.

## Tests

```bash
pip install -r requirements.txt pytest
pytest -q
```

The tests run the Hinglish BESCOM call, the English bank-refund call with an OTP and a menu loop, and the Kannada BESCOM call end to end.
