"""VoiceBrief lazy loading and serialized inference for a single CPU worker."""
import threading

from .config import WHISPER_MODEL_SIZE
from .preprocessing import InvalidAudio, preprocess_audio

_model = None
_load_lock = threading.Lock()
_transcribe_lock = threading.Lock()


def get_whisper_model():
    global _model
    with _load_lock:
        if _model is None:
            from faster_whisper import WhisperModel
            _model = WhisperModel(WHISPER_MODEL_SIZE, device="cpu", compute_type="int8",
                                  cpu_threads=2)
        return _model


def transcribe(raw: bytes) -> str:
    samples = preprocess_audio(raw)
    model = get_whisper_model()
    with _transcribe_lock:
        segments, _ = model.transcribe(samples, language="en", beam_size=3,
                                       vad_filter=True, condition_on_previous_text=False)
        text = " ".join(s.text.strip() for s in segments).strip()
    if not text:
        raise InvalidAudio("No speech recognised. Please try again.")
    return text
