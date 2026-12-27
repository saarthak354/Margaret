"""Adapted from VoiceBrief guest_jobs. One process, no persistent transcripts."""

import secrets
import threading
import time
from dataclasses import dataclass
from typing import Literal

from .config import SESSION_TTL_SECONDS


@dataclass(frozen=True)
class Turn:
    speaker: Literal["student", "margaret", "assistant"]
    text: str


@dataclass
class Session:
    expires: float
    turns: tuple[Turn, ...] = ()


class SessionStore:
    def __init__(self, ttl=SESSION_TTL_SECONDS, clock=time.monotonic):
        if ttl <= 0:
            raise ValueError("Session lifetime must be positive.")
        self.ttl = ttl
        self.clock = clock
        self.lock = threading.Lock()
        self._sessions: dict[str, Session] = {}

    def prune(self):
        with self.lock:
            now = self.clock()
            for key in list(self._sessions):
                if self._sessions[key].expires <= now:
                    del self._sessions[key]

    def create(self) -> str:
        self.prune()
        with self.lock:
            key = secrets.token_urlsafe(24)
            self._sessions[key] = Session(self.clock() + self.ttl)
            return key

    def _get(self, key: str) -> Session:
        session = self._sessions.get(key)
        if session is None or session.expires <= self.clock():
            self._sessions.pop(key, None)
            raise KeyError("Session unavailable")
        return session

    def history(self, key: str) -> tuple[Turn, ...]:
        with self.lock:
            return self._get(key).turns

    def append(self, key: str, turn: Turn, version: int):
        self.extend(key, (turn,), version)

    def extend(self, key: str, turns: tuple[Turn, ...], version: int):
        with self.lock:
            session = self._get(key)
            if len(session.turns) != version:
                raise ValueError("Stale session version.")
            if version + len(turns) > 101:
                raise ValueError("Turn limit reached.")
            session.turns += turns
            session.expires = self.clock() + self.ttl

    def delete(self, key: str):
        with self.lock:
            self._sessions.pop(key, None)
