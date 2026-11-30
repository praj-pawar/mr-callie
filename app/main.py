"""Mr. Callie web server: serves the app, speech endpoints and the session socket."""

import json
import logging
from pathlib import Path

from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from . import smallest
from .agent import Session

log = logging.getLogger("callie")
app = FastAPI(title="Mr. Callie")
STATIC = Path(__file__).resolve().parent.parent / "static"


@app.get("/api/config")
async def config():
    return {"speech": smallest.enabled(), "stt_language": smallest.STT_LANGUAGE,
            "tts_model": smallest.TTS_MODEL}


@app.post("/api/stt")
async def stt(request: Request):
    pcm = await request.body()
    if not smallest.enabled():
        return JSONResponse({"error": "key not set", "detail": "Add SMALLEST_API_KEY to .env"}, 503)
    if len(pcm) < 3200:
        return {"text": "", "confidence": None}
    try:
        return await smallest.transcribe(pcm, request.query_params.get("lang", "en"))
    except Exception as exc:  # noqa: BLE001
        log.exception("stt failed")
        return JSONResponse({"error": "stt failed", "detail": str(exc)}, 502)


@app.post("/api/tts")
async def tts(request: Request):
    data = await request.json()
    if not smallest.enabled():
        return JSONResponse({"error": "key not set"}, 503)
    try:
        audio = await smallest.speak(data.get("text", "")[:800], data.get("lang", "en"),
                                     data.get("role", "callie"))
    except Exception as exc:  # noqa: BLE001
        log.exception("tts failed")
        return JSONResponse({"error": "tts failed", "detail": str(exc)}, 502)
    return Response(audio, media_type="audio/wav")


@app.websocket("/ws")
async def session_socket(ws: WebSocket):
    await ws.accept()

    async def send(event: dict) -> None:
        await ws.send_text(json.dumps(event, ensure_ascii=False))

    # The client asks for the greeting with "start" on a fresh page only, so a
    # reconnect after a server restart doesn't greet in the middle of a chat.
    session = Session(send)
    try:
        while True:
            msg = json.loads(await ws.receive_text())
            if msg.get("type") == "start":
                await session.start()
            elif msg.get("type") == "user":
                await session.handle(msg.get("text", ""), msg.get("confidence"))
            elif msg.get("type") == "reset":
                await session.hang_up()
                session = Session(send)
                await session.start()
    except WebSocketDisconnect:
        await session.hang_up()


@app.middleware("http")
async def no_stale_pages(request: Request, call_next):
    """Pages change often during the demo, so browsers should never reuse a cached copy."""
    response = await call_next(request)
    if not request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


app.mount("/", StaticFiles(directory=STATIC, html=True), name="static")
