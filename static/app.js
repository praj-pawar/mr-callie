// Mr. Callie front end: push-to-talk capture, Callie's voice, live call view.
(() => {
  const $ = (id) => document.getElementById(id);
  const chat = $("chat"), callLog = $("callLog"), mic = $("mic");
  const LANG_LABEL = { en: "EN", hi: "हिंदी", kn: "ಕನ್ನಡ" };
  const BCP47 = { en: "en-IN", hi: "hi-IN", kn: "kn-IN" };

  let ws, speechOn = false, lang = "en", onCall = false, inCheckin = false;
  let demo = null; // active demo script, answers check-ins automatically

  // ------------------------------------------------------------ socket
  function connect() {
    const proto = location.protocol === "https:" ? "wss" : "ws";
    ws = new WebSocket(`${proto}://${location.host}/ws`);
    ws.onmessage = (m) => onEvent(JSON.parse(m.data));
    ws.onclose = () => setTimeout(connect, 1000);
  }
  function sendUser(text, confidence = null) {
    if (!text || !ws || ws.readyState !== 1) return;
    ws.send(JSON.stringify({ type: "user", text, confidence }));
  }

  // ------------------------------------------------------------ voice out
  // Callie's lines are queued. Pressing the mic stops her instantly (barge-in).
  const queue = [];
  let playing = null;
  function speak(text, l, { voice = "callie" } = {}) {
    queue.push({ text, l, voice });
    if (!playing) next();
  }
  async function next() {
    const item = queue.shift();
    if (!item) { playing = null; demo?.wake(); return; }
    playing = item;
    try {
      if (speechOn && item.voice === "callie") {
        const r = await fetch("/api/tts", {
          method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ text: item.text, lang: item.l }),
        });
        if (!r.ok) throw new Error("tts " + r.status);
        const url = URL.createObjectURL(await r.blob());
        const audio = new Audio(url);
        item.stop = () => { audio.pause(); URL.revokeObjectURL(url); };
        audio.onended = audio.onerror = () => { URL.revokeObjectURL(url); next(); };
        await audio.play();
        return;
      }
      throw new Error("browser voice");
    } catch {
      if (!("speechSynthesis" in window)) return next();
      const u = new SpeechSynthesisUtterance(item.text);
      u.lang = BCP47[item.l] || "en-IN";
      u.rate = item.voice === "callie" ? 1.0 : 1.08;
      u.pitch = item.voice === "agent" ? 0.8 : 1.0;
      item.stop = () => speechSynthesis.cancel();
      u.onend = u.onerror = () => next();
      speechSynthesis.speak(u);
    }
  }
  function bargeIn() {
    queue.length = 0;
    if (playing?.stop) playing.stop();
    if ("speechSynthesis" in window) speechSynthesis.cancel();
    playing = null;
  }

  // ------------------------------------------------------------ voice in
  // Raw 16 kHz mono PCM, the format Pulse streaming expects.
  let rec = null;
  async function startRec() {
    if (rec) return;
    bargeIn();
    if (!speechOn) { toast("Voice key not set. Type below or run a demo."); return; }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: { channelCount: 1, noiseSuppression: true, echoCancellation: true, autoGainControl: true },
      });
      const ctx = new AudioContext({ sampleRate: 16000 });
      const src = ctx.createMediaStreamSource(stream);
      const node = ctx.createScriptProcessor(4096, 1, 1);
      const chunks = [];
      node.onaudioprocess = (e) => chunks.push(new Float32Array(e.inputBuffer.getChannelData(0)));
      src.connect(node); node.connect(ctx.destination);
      rec = { stream, ctx, node, chunks };
      mic.classList.add("rec");
      $("micHint").textContent = "Listening… release to send.";
    } catch (err) {
      toast("Microphone blocked: " + err.message);
    }
  }
  async function stopRec() {
    if (!rec) return;
    const { stream, ctx, node, chunks } = rec;
    rec = null;
    node.disconnect(); stream.getTracks().forEach((t) => t.stop()); await ctx.close();
    mic.classList.remove("rec"); mic.classList.add("busy");
    $("micHint").textContent = "Transcribing with Smallest Pulse…";
    const len = chunks.reduce((n, c) => n + c.length, 0);
    const pcm = new Int16Array(len);
    let o = 0;
    for (const c of chunks) for (let i = 0; i < c.length; i++) pcm[o++] = Math.max(-1, Math.min(1, c[i])) * 0x7fff;
    try {
      const r = await fetch("/api/stt", { method: "POST", body: pcm.buffer, headers: { "Content-Type": "application/octet-stream" } });
      const data = await r.json();
      if (!r.ok) throw new Error(data.detail || data.error);
      if (data.text) sendUser(data.text, data.confidence);
      else toast("I didn't hear anything. Try again a little closer to the mic.");
    } catch (err) {
      toast("Speech-to-text failed: " + err.message);
    } finally {
      mic.classList.remove("busy");
      $("micHint").textContent = "Hold to talk. Speak in English, Hindi, Kannada or any mix.";
    }
  }
  mic.addEventListener("pointerdown", (e) => { e.preventDefault(); startRec(); });
  ["pointerup", "pointerleave", "pointercancel"].forEach((ev) => mic.addEventListener(ev, stopRec));
  document.addEventListener("keydown", (e) => { if (e.code === "Space" && e.target === document.body) { e.preventDefault(); startRec(); } });
  document.addEventListener("keyup", (e) => { if (e.code === "Space" && e.target === document.body) stopRec(); });

  $("typeForm").addEventListener("submit", (e) => {
    e.preventDefault();
    const box = $("typeBox");
    bargeIn();
    sendUser(box.value.trim());
    box.value = "";
  });

  // ------------------------------------------------------------ rendering
  function bubble(who, text, meta) {
    const b = document.createElement("div");
    b.className = "bubble " + who;
    b.textContent = text;
    if (meta) { const s = document.createElement("small"); s.textContent = meta; b.appendChild(s); }
    chat.appendChild(b);
    chat.scrollTop = chat.scrollHeight;
  }
  function logLine(cls, who, html) {
    callLog.querySelector(".empty")?.remove();
    const row = document.createElement("div");
    row.className = "line " + cls;
    row.innerHTML = `<span class="who">${who}</span><span class="txt">${html}</span>`;
    callLog.appendChild(row);
    callLog.scrollTop = callLog.scrollHeight;
  }
  const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

  const STEPS = ["dial", "ivr", "hold", "agent", "checkin", "done"];
  function step(name) {
    const idx = STEPS.indexOf(name);
    document.querySelectorAll("#timeline li").forEach((li, i) => {
      li.classList.toggle("done", i < idx || (name === "done" && i <= idx));
      li.classList.toggle("now", i === idx && name !== "done");
    });
  }
  function statusToStep(s) {
    if (s.startsWith("Dialing")) return "dial";
    if (s.startsWith("In IVR")) return "ivr";
    if (s.startsWith("On hold")) return "hold";
    if (s.startsWith("Talking")) return "agent";
    if (s.startsWith("Checking")) return "checkin";
    if (s.startsWith("Call ended") || s.startsWith("Call failed")) return "done";
    return null;
  }
  function setAudio(label, prob) {
    const b = $("audioLabel");
    b.className = "badge " + label;
    b.textContent = { music: "hold music", ivr: "recorded IVR", human: "live human", silent: "silent" }[label] || label;
    $("speechMeter").style.width = Math.round((prob ?? 0) * 100) + "%";
  }
  const fmt = (s) => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;

  // ------------------------------------------------------------ events
  function onEvent(e) {
    switch (e.type) {
      case "callie":
        bubble("callie", e.text);
        speak(e.text, e.lang);
        break;
      case "user":
        bubble("user", e.text, e.confidence != null ? `heard with ${Math.round(e.confidence * 100)}% confidence` : null);
        break;
      case "lang":
        lang = e.lang;
        $("langChip").textContent = LANG_LABEL[lang] || lang;
        break;
      case "call_start": {
        onCall = true;
        claimLine();
        const name = e.task === "bescom" ? "BESCOM · 1912" : `${e.slots.bank} · phone banking`;
        $("agency").textContent = name;
        $("callPanel").classList.remove("idle");
        $("joinCall").disabled = false;
        $("summary").classList.add("hidden");
        callLog.innerHTML = "";
        $("holdTimer").textContent = "0:00";
        step("dial");
        break;
      }
      case "call_status": {
        const s = statusToStep(e.status);
        if (s) step(s);
        logLine("system", "status", esc(e.status));
        if (s === "done") { onCall = false; $("joinCall").disabled = true; setAudio("silent", 0); }
        break;
      }
      case "call_line": {
        const who = e.who === "callie" ? "Callie" : e.who === "agent" ? "Agent" : "IVR";
        const cls = e.who === "callie" ? "callie" : e.label === "human" ? "agent" : "ivr";
        const tag = e.who === "callie" ? "" : `<small>classified: ${e.label === "human" ? "live human → Callie replies" : "IVR / recording → no reply"}</small>`;
        logLine(cls, who, esc(e.text) + tag);
        if (e.who !== "callie") setAudio(e.label, e.label === "human" ? 0.94 : 0.62);
        if ($("listenIn").checked) speak(e.text, "en", { voice: e.who === "callie" ? "callie-call" : e.who });
        break;
      }
      case "dtmf":
        logLine("dtmf", "keypad", `<span class="key">${esc(e.digit)}</span>${esc(e.why)}`);
        break;
      case "hold_tick":
        $("holdTimer").textContent = fmt(e.seconds);
        break;
      case "audio_frame":
        setAudio(e.label, e.speech_prob);
        break;
      case "human_detected":
        logLine("agent", "detect", "Live human detected. Callie takes over.");
        break;
      case "checkin":
        inCheckin = true;
        $("checkin").classList.remove("hidden");
        demo?.checkin(e.kind);
        break;
      case "checkin_done":
        inCheckin = false;
        $("checkin").classList.add("hidden");
        break;
      case "summary":
        $("summary").classList.remove("hidden");
        $("summaryText").textContent = e.text;
        $("summaryRef").textContent = `Reference ${e.ref} · sent to your WhatsApp`;
        $("playNote").onclick = () => { bargeIn(); speak(e.text, e.lang); };
        demo?.finish();
        break;
    }
  }

  // ------------------------------------------------------------ demos
  // Scripted user turns, including a noisy low-confidence turn and a wrong
  // number, so the error handling shows up without a microphone.
  const DEMOS = {
    bescom: {
      turns: [
        ["BESCOM bill double aaya hai, complaint karo", 0.93],
        ["98765 4321", 0.91],
        ["nine eight seven six five four three two one zero", 0.58],
        ["haan", 0.96],
        ["bill 4,200 aaya", 0.92],
        ["haan, call karo", 0.95],
      ],
      checkins: { slot: ["nahi, kal nahi ho payega", "haan theek hai"] },
    },
    bank: {
      turns: [
        ["My HDFC refund of 2,400 rupees has been stuck for 10 days", 0.94],
        ["The transaction ID is UTR 4123 5678 9012", 0.9],
        ["yes, go ahead", 0.95],
      ],
      checkins: { otp: ["the OTP is 4 8 2 1 9 3"] },
    },
    kannada: {
      turns: [
        ["ನನ್ನ BESCOM ಬಿಲ್ ಡಬಲ್ ಬಂದಿದೆ, ಕಂಪ್ಲೇಂಟ್ ಮಾಡಿ", 0.92],
        ["ಒಂಬತ್ತು ಎಂಟು ಏಳು ಆರು ಐದು ನಾಲ್ಕು ಮೂರು ಎರಡು ಒಂದು ಸೊನ್ನೆ", 0.9],
        ["ಬಿಲ್ 3600 ಬಂದಿದೆ", 0.9],
        ["ಹೌದು", 0.95],
      ],
      checkins: { slot: ["ಹೌದು ಸರಿ"] },
    },
  };
  function runDemo(name) {
    reset();
    claimLine();
    const script = DEMOS[name];
    const turns = script.turns.slice();
    const answers = JSON.parse(JSON.stringify(script.checkins));
    let waiting = null;
    const pause = (ms) => new Promise((r) => setTimeout(r, ms));
    const me = {
      // called when Callie finishes speaking
      wake() { if (waiting) { const w = waiting; waiting = null; w(); } },
      async idle() { await pause(400); if (playing || queue.length) await Promise.race([new Promise((r) => (waiting = r)), pause(15000)]); await pause(500); },
      async checkin(kind) {
        const a = (answers[kind] || []).shift();
        if (!a) return;
        await this.idle();
        if (demo === me) sendUser(a, 0.93);
      },
      finish() { if (demo === me) demo = null; },
    };
    demo = me;
    (async () => {
      await pause(800);
      await me.idle();
      for (const [text, conf] of turns) {
        if (demo !== me) return; // a newer demo or a reset took over
        sendUser(text, conf);
        await pause(300);
        await me.idle();
      }
    })();
  }
  document.querySelectorAll("[data-demo]").forEach((b) => b.addEventListener("click", () => runDemo(b.dataset.demo)));

  const channel = "BroadcastChannel" in window ? new BroadcastChannel("mr-callie") : null;
  const tabId = Math.random().toString(36).slice(2);
  function claimLine() { channel?.postMessage({ type: "claim", tabId }); }
  if (channel) channel.onmessage = (m) => {
    if (m.data?.type === "claim" && m.data.tabId !== tabId && (onCall || demo || playing)) {
      reset();
      toast("Another Mr. Callie tab started a call, so this one stopped.");
    }
  };

  function reset() {
    bargeIn();
    demo = null;
    onCall = false;
    chat.innerHTML = "";
    callLog.innerHTML = '<p class="empty">When you confirm a task, the call shows up here: every IVR menu, keypress, hold message and word with the agent.</p>';
    $("summary").classList.add("hidden");
    $("checkin").classList.add("hidden");
    $("agency").textContent = "No call yet";
    $("holdTimer").textContent = "0:00";
    document.querySelectorAll("#timeline li").forEach((li) => li.classList.remove("done", "now"));
    setAudio("silent", 0);
    ws?.readyState === 1 && ws.send(JSON.stringify({ type: "reset" }));
  }
  $("reset").addEventListener("click", reset);

  $("joinCall").addEventListener("click", () => {
    $("listenIn").checked = true;
    toast("You're listening in. Bridging your own voice into the call uses a Twilio Conference in the phone version.");
  });

  let toastTimer;
  function toast(msg) {
    const t = $("toast");
    t.textContent = msg;
    t.classList.remove("hidden");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => t.classList.add("hidden"), 4500);
  }

  // ------------------------------------------------------------ boot
  fetch("/api/config").then((r) => r.json()).then((c) => {
    speechOn = c.speech;
    const chip = $("voiceChip");
    chip.textContent = speechOn ? "Smallest AI voice: on" : "Voice key not set · demo voice";
    chip.classList.toggle("on", speechOn);
    chip.classList.toggle("muted", !speechOn);
  }).catch(() => {});
  connect();
})();
