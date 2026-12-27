from pathlib import Path

import numpy as np
from fastapi.testclient import TestClient

from backend import monitor
from backend.main import app
from backend.preprocessing import preprocess_audio


def test_lifespan_shares_model_and_isolates_streams():
    if not monitor.location():
        import pytest

        pytest.skip("Install Moonshine for the real stream test")
    monitor.shutdown()
    with TestClient(app):
        loaded = monitor.preload()
        left, right = monitor.Monitor(), monitor.Monitor()
        assert left.model is right.model is loaded
        assert left.stream is not right.stream
        audio = preprocess_audio(
            (Path(__file__).parent / "audio/turn0.ogg").read_bytes()
        )
        pcm = (np.clip(audio, -1, 0.9999) * 32768).astype("<i2").tobytes() + bytes(
            80000
        )
        speech, silent = [], []
        for i in range(0, len(pcm), 1600):
            speech.extend(left.feed(pcm[i : i + 1600]))
            silent.extend(right.feed(bytes(len(pcm[i : i + 1600]))))
        assert any(k == "student" and "Sarah" in t for k, t in speech)
        assert not any(k == "student" for k, t in silent)
        left.close()
        assert right.model is monitor.preload()
        right.close()
        again = monitor.Monitor()
        assert again.model is loaded
        again.close()
    assert monitor._model is None
    assert not monitor._streams


def test_offline_available_if_preload_fails(monkeypatch):
    def fail():
        raise RuntimeError("missing optional model")

    monkeypatch.setattr(monitor, "preload", fail)
    with TestClient(app) as client:
        assert client.get("/api/health").status_code == 200
