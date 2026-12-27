import wave
from functools import lru_cache
from io import BytesIO
from pathlib import Path
from threading import Lock

VOICE = Path(__file__).resolve().parents[1] / "models/en_GB-alba-medium.onnx"
_lock = Lock()


@lru_cache(maxsize=1)
def model():
    from piper import PiperVoice

    return PiperVoice.load(VOICE)


def speak(text):
    from piper import SynthesisConfig

    output = BytesIO()
    with _lock, wave.open(output, "wb") as stream:
        model().synthesize_wav(
            text, stream, syn_config=SynthesisConfig(length_scale=1.08)
        )
    return output.getvalue()
