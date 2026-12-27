"""Local speech recognition with one final lane and one speculative lane."""

import threading

from .config import WHISPER_MODEL_SIZE
from .preprocessing import InvalidAudio, preprocess_audio

_model = None
_load_lock = threading.Lock()
_transcribe_lock = threading.Lock()
_preview_lock = threading.Lock()


def get_whisper_model():
    global _model
    with _load_lock:
        if _model is None:
            from faster_whisper import WhisperModel

            # Let a final turn bypass an obsolete preview on slower machines.
            _model = WhisperModel(
                WHISPER_MODEL_SIZE,
                device="cpu",
                compute_type="int8",
                cpu_threads=2,
                num_workers=2,
            )
        return _model


def recognize(samples, *, preview=False, fast=False):
    lock = _preview_lock if preview else _transcribe_lock
    if not lock.acquire(blocking=not preview):
        return None
    try:
        model = get_whisper_model()
        # Do not spend multiple temperature retries on a transient fragment.
        options = (
            {"temperature": 0.0, "max_new_tokens": max(24, len(samples) // 2000)}
            if fast
            else {}
        )
        segments, _ = model.transcribe(
            samples,
            language="en",
            beam_size=1 if fast else 3,
            vad_filter=True,
            condition_on_previous_text=False,
            **options,
        )
        text = " ".join(s.text.strip() for s in segments).strip()
    finally:
        lock.release()
    if not text:
        raise InvalidAudio("No speech recognised. Please try again.")
    return text


def transcribe(raw: bytes) -> str:
    return recognize(preprocess_audio(raw))
