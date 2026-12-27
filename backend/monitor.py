"""One shared model per process, with isolated room streams and serialized calls."""

import os
import re
from collections import deque
from functools import wraps
from pathlib import Path
from threading import RLock

import numpy as np

from .vocabulary import KEYTERM_BOOST, KEYTERMS

ROOT = Path(__file__).resolve().parents[1] / "models/moonshine"


RATE = 16000
TURN_QUIET_MS = 1700


def pause_ms(text):
    """Only shorten silence for a plausible completed sentence."""
    words = re.findall(r"[a-z']+", text.lower())
    if len(words) < 5 or not text.endswith((".", "?", "!")) or text.endswith(".."):
        return TURN_QUIET_MS
    if words[-1] in {
        "and",
        "or",
        "but",
        "if",
        "because",
        "while",
        "that",
        "then",
        "so",
        "to",
        "with",
        "for",
        "of",
        "a",
        "the",
        "my",
        "your",
        "can",
        "could",
        "would",
        "will",
        "is",
        "am",
        "are",
        "not",
        "just",
        "um",
        "uh",
    }:
        return TURN_QUIET_MS
    if text.endswith("?"):
        return 1050
    return 1300


class TurnBuffer:
    """Measure quiet in audio samples so CPU delays never finish a turn."""

    def __init__(self):
        self.fragments = []
        self.active = set()
        self.quiet = 0
        self.levels = deque(maxlen=80)

    def observe(self, samples):
        for offset in range(0, len(samples), 800):
            chunk = samples[offset : offset + 800]
            rms = float(np.sqrt(np.mean(chunk * chunk)))
            self.levels.append(rms)
            # A low percentile follows stationary background noise, not peaks.
            floor = sorted(self.levels)[len(self.levels) // 10]
            if rms > max(0.009, min(0.035, 2.5 * floor)):
                self.quiet = 0
            else:
                self.quiet += len(chunk)

    def update(self, line_id, text, complete):
        if complete:
            self.active.discard(line_id)
            if text:
                self.fragments.append(text)
        else:
            self.active.add(line_id)
        return " ".join(self.fragments + ([] if complete else [text])).strip()

    def take(self, flush=False):
        if not self.fragments or (self.active and not flush):
            return None
        text = " ".join(self.fragments)
        if not flush and self.quiet < RATE * pause_ms(text) // 1000:
            return None
        self.fragments.clear()
        self.quiet = 0
        return text


def location():
    marker = ROOT / "location.txt"
    if not marker.is_file():
        return None
    path = ROOT / marker.read_text().strip()
    return (
        path
        if "medium-streaming-en" in path.parts and (path / "tokenizer.bin").is_file()
        else None
    )


_lock = RLock()
_model = None
_streams = set()


def serialized(method):
    @wraps(method)
    def call(*args, **kwargs):
        with _lock:
            return method(*args, **kwargs)

    return call


@serialized
def preload():
    global _model
    if _model is None:
        from moonshine_voice import ModelArch, Transcriber

        path = location()
        if path is None:
            raise RuntimeError("Run setup_live.py to install Moonshine.")
        # Set once on the shared model. Never change a vocabulary per room.
        hints = os.getenv("MOONSHINE_VOCABULARY_HINTS", "1") != "0"
        options = (
            {"keyterms": ",".join(KEYTERMS), "keyterm_boost": KEYTERM_BOOST}
            if hints
            else None
        )
        _model = Transcriber(
            path, ModelArch.MEDIUM_STREAMING, update_interval=0.25, options=options
        )
    return _model


@serialized
def shutdown():
    global _model
    for stream in tuple(_streams):
        stream.close()
    _streams.clear()
    if _model is not None:
        _model.close()
        _model = None


class Monitor:
    @serialized
    def __init__(self):
        from moonshine_voice.transcriber import (
            Error,
            LineCompleted,
            LineStarted,
            LineTextChanged,
        )

        self.turn = TurnBuffer()
        self.events = []
        self.model = preload()
        self.stream = self.model.create_stream()
        _streams.add(self.stream)

        def receive(event):
            if isinstance(event, Error):
                self.events.append(("error", ""))
            elif isinstance(event, (LineStarted, LineTextChanged, LineCompleted)):
                text = self.turn.update(
                    event.line.line_id,
                    event.line.text.strip(),
                    isinstance(event, LineCompleted),
                )
                if text:
                    self.events.append(("draft", text))

        self.stream.add_listener(receive)
        self.stream.start()

    @serialized
    def feed(self, pcm):
        if pcm is None:
            self.stream.stop()
        else:
            samples = np.frombuffer(pcm, dtype="<i2") / 32768
            self.turn.observe(samples)
            self.stream.add_audio(samples.tolist(), RATE)
        text = self.turn.take(flush=pcm is None)
        if text:
            self.events.append(("student", text))
        result, self.events = self.events, []
        return result

    @serialized
    def close(self):
        self.stream.close()
        _streams.discard(self.stream)
