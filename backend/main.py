"""Minimal API slice for the Margaret simulation."""
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from .config import CORS_ORIGINS
from .preprocessing import InvalidAudio
from .sessions import SessionStore, Turn
from .whisper_model import transcribe

app = FastAPI(title="Margaret", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
store = SessionStore()


class SessionResponse(BaseModel):
    session_id: str


class TurnResponse(BaseModel):
    transcript: str
    version: int
    history: list[dict[str, str]]


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "margaret"}


@app.post("/api/sessions", response_model=SessionResponse, status_code=201)
def create_session() -> SessionResponse:
    return SessionResponse(session_id=store.create())


@app.delete("/api/sessions/{session_id}", status_code=204)
def delete_session(session_id: str) -> None:
    store.delete(session_id)


@app.get("/api/sessions/{session_id}/history")
def get_history(session_id: str) -> dict[str, object]:
    try:
        history = store.history(session_id)
    except KeyError:
        raise HTTPException(404, "Session unavailable") from None
    return {"version": len(history), "history": [turn.__dict__ for turn in history]}


@app.post("/api/sessions/{session_id}/turn", response_model=TurnResponse)
def transcribe_turn(session_id: str, audio: UploadFile = File(...)) -> TurnResponse:
    try:
        version = len(store.history(session_id))
        raw = audio.file.read()
        text = transcribe(raw)
        store.append(session_id, Turn("student", text), version)
        history = store.history(session_id)
    except KeyError:
        raise HTTPException(404, "Session unavailable") from None
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from None
    except InvalidAudio as exc:
        raise HTTPException(422, str(exc)) from None
    return TurnResponse(
        transcript=text,
        version=len(history),
        history=[turn.__dict__ for turn in history],
    )
