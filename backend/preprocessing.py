"""Convert a bounded audio turn to mono 16 kHz float samples in RAM."""
from io import BytesIO

import av
import numpy as np

from .config import MAX_AUDIO_BYTES, MAX_AUDIO_SECONDS

RATE = 16000


class InvalidAudio(ValueError):
    pass


def preprocess_audio(raw: bytes) -> np.ndarray:
    if not raw or len(raw) > MAX_AUDIO_BYTES:
        raise InvalidAudio("Empty or oversized recording.")
    if raw.startswith(b"RIFF") and raw[8:12] == b"WAVE":
        fmt = "wav"
    elif raw.startswith(b"\x1aE\xdf\xa3"):
        fmt = "matroska"
    elif raw.startswith(b"OggS"):
        fmt = "ogg"
    elif raw[4:8] == b"ftyp":
        fmt = "mov"
    else:
        raise InvalidAudio("Expected WAV, WebM, Ogg or MP4 audio.")

    chunks = []
    count = 0
    resample = av.AudioResampler(format="flt", layout="mono", rate=RATE)
    try:
        with av.open(BytesIO(raw), format=fmt) as source:
            if not source.streams.audio:
                raise InvalidAudio("Recording has no audio.")
            for frame in source.decode(audio=0):
                for chunk in resample.resample(frame):
                    count += chunk.samples
                    if count > RATE * MAX_AUDIO_SECONDS:
                        raise InvalidAudio(f"Speak for up to {MAX_AUDIO_SECONDS} seconds.")
                    chunks.append(chunk.to_ndarray().ravel())
            chunks.extend(c.to_ndarray().ravel() for c in resample.resample(None))
    except (av.FFmpegError, ValueError, OverflowError) as exc:
        if isinstance(exc, InvalidAudio):
            raise
        raise InvalidAudio("Could not decode recording.") from None

    if not chunks:
        raise InvalidAudio("Recording is empty.")
    samples = np.concatenate(chunks)
    if len(samples) > RATE * MAX_AUDIO_SECONDS:
        raise InvalidAudio("Recording is too long.")
    if not np.isfinite(samples).all() or np.max(np.abs(samples)) < 0.002:
        raise InvalidAudio("No audible speech. Please try again.")
    return samples
