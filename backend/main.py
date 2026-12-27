"""Same-origin local practice app. Never persist recordings or transcripts."""

import asyncio
import logging
import re
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Form, HTTPException, Response, UploadFile
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .config import MAX_AUDIO_BYTES
from .conversation import OPENING, PAUSE, feedback, reply
from .live import issue, verified_text
from .preprocessing import InvalidAudio, preprocess_audio
from .room import router
from .sessions import SessionStore, Turn
from .voice import VOICE, speak
from .whisper_model import recognize


@asynccontextmanager
async def lifespan(app):
    from .monitor import preload, shutdown

    try:
        try:
            await asyncio.to_thread(preload)
        except Exception:  # noqa: BLE001 - optional model must not disable offline page
            logging.getLogger(__name__).warning(
                "Moonshine preload unavailable. Check setup_live.py; offline practice remains available."
            )
        yield
    finally:
        await asyncio.to_thread(shutdown)


app = FastAPI(title="Margaret", version="0.2.0", lifespan=lifespan)
app.include_router(router)
store = SessionStore()


@app.middleware("http")
async def private(request, call_next):
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    return response


@app.exception_handler(KeyError)
def expired(request, exc):
    return Response(
        '{"detail":"Session expired. Start again."}', 404, media_type="application/json"
    )


@app.get("/api/health")
def health():
    return {"status": "ok", "service": "margaret"}


@app.post("/api/sessions", status_code=201)
def create():
    key = store.create()
    store.append(key, Turn("margaret", OPENING), 0)
    return {"session_id": key, **history(key)}


@app.delete("/api/sessions/{key}", status_code=204)
def delete(key: str):
    store.delete(key)
    return Response(status_code=204)


@app.get("/api/sessions/{key}/history")
def history(key: str):
    turns = store.history(key)
    return {
        "history": turns,
        "version": len(turns),
        "paused": turns[-1].speaker == "assistant",
    }


def exchange(key, before, text):
    if before[-1].speaker == "assistant":
        raise HTTPException(409, "Practice stopped. Please speak with your trainer.")
    answer = reply(before, text)
    pair = (
        Turn("student", text),
        Turn("assistant" if answer == PAUSE else "margaret", answer),
    )
    try:
        store.extend(key, pair, len(before))
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from None
    return {"transcript": text, **history(key)}


class Message(BaseModel):
    text: str = Field(min_length=1, max_length=500, pattern=r"\S")


@app.post("/api/sessions/{key}/message")
def typed(key: str, message: Message):
    return exchange(key, store.history(key), message.text.strip())


def active_history(key):
    before = store.history(key)
    if before[-1].speaker == "assistant":
        raise HTTPException(409, "Practice stopped. Please speak with your trainer.")
    return before


@app.post("/api/sessions/{key}/partial")
def partial(
    key: str, audio: UploadFile, response: Response, candidate: bool = Form(False)
):
    before = active_history(key)
    raw = audio.file.read(MAX_AUDIO_BYTES + 1)
    try:
        samples = preprocess_audio(raw)
        start = time.monotonic()
        text = recognize(samples, preview=True, fast=not candidate)
        response.headers["X-Live-Work-Ms"] = str(
            round(1000 * (time.monotonic() - start), 2)
        )
    except (InvalidAudio, OSError, RuntimeError):
        # Some browsers cannot decode a container until MediaRecorder stops.
        return {"text": ""}
    if not text or active_history(key) != before:
        return {"text": ""}
    # Only a full-quality end-of-speech candidate is eligible for reuse.
    return {
        "text": text,
        "receipt": issue(key, len(before), raw, samples, text) if candidate else None,
    }


@app.post("/api/sessions/{key}/turn")
def audio_turn(
    key: str, audio: UploadFile, response: Response, receipt: str = Form("")
):
    before = active_history(key)
    try:
        raw = audio.file.read(MAX_AUDIO_BYTES + 1)
        samples = preprocess_audio(raw)
        cached = verified_text(receipt, key, len(before), raw, samples)
        text = cached or recognize(samples)
        response.headers["X-Live-Reused"] = "yes" if cached else "no"
    except InvalidAudio as exc:
        raise HTTPException(422, str(exc)) from None
    except (OSError, RuntimeError):
        raise HTTPException(
            503, "Speech model unavailable. Type a reply or check local setup."
        ) from None
    return exchange(key, before, text)


@app.get("/api/sessions/{key}/voice/{index}")
def audio(key: str, index: int, part: int | None = None):
    turns = store.history(key)
    if (
        not 0 <= index < len(turns)
        or turns[index].speaker == "student"
        or not VOICE.exists()
    ):
        raise HTTPException(404, "Voice unavailable")
    text = turns[index].text
    if part is None:
        return Response(speak(text), media_type="audio/wav")
    # The scenario uses plain English sentences without titles or abbreviations.
    parts = re.split(r"(?<=[.!?])\s+", text.strip())
    if not 0 <= part < len(parts):
        raise HTTPException(404, "Voice part unavailable")
    return Response(
        speak(parts[part]),
        media_type="audio/wav",
        headers={"X-Voice-Parts": str(len(parts))},
    )


@app.post("/api/sessions/{key}/finish")
def finish(key: str):
    turns = store.history(key)
    store.delete(key)
    return {"feedback": feedback(turns), "paused": turns[-1].speaker == "assistant"}


app.mount(
    "/",
    StaticFiles(directory=Path(__file__).resolve().parents[1] / "frontend", html=True),
)
