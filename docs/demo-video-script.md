# Demo video script (under 3 minutes)

Record the screen at http://localhost:3000 with audio on. Everything you say to Callie is live; only the agency on the other end of the call is simulated. Have SMALLEST_API_KEY in .env so Callie speaks with the Lightning voice.

**0:00 to 0:15. The problem, voice-over.**
"Fixing a wrong electricity bill or a stuck refund in India still means a phone call: IVR menus, hold music, and an hour gone. Mr. Callie makes that call for you."

**0:15 to 1:15. Live voice, Hinglish BESCOM.**
1. Hold the mic and say: "BESCOM bill double aaya hai, complaint karo." Callie replies in Hindi and asks for the consumer number.
2. Say a wrong number with 9 digits. Callie asks you to say it digit by digit.
3. Say the 10 digits. Then say "bill 4,200 aaya". Callie reads it back, with 2,100 as usual because you said double.
4. Start talking while Callie is speaking, to show she stops instantly.
5. Say "haan". The call starts.

**1:15 to 2:15. The call, right panel.**
- Point at the keypad lines: pressed 2 for English, 2 for billing, 2 for wrong bill, each with the reason.
- Hold timer running, far end labelled "hold music", recorded messages marked "no reply".
- "Live human detected", then Callie explains the issue to the agent.
- Check-in banner: Callie asks you about the inspection slot. Hold the mic and answer "nahi" to the first slot, then "haan" to Thursday.

**2:15 to 2:45. Result and the second scenario.**
- The WhatsApp summary card in Hindi with the complaint number. Press play on the voice note.
- Press "Start over" and say "My HDFC refund of 2,400 is stuck", then the transaction ID. Fast-forward to show the menu loop caught with 0 pressed for an agent, and read out an OTP when Callie asks.

**2:45 to 3:00. Close.**
"One sentence, in your language, and you put the phone down. That's Mr. Callie. Code at github.com/praj-pawar/mr-callie."
