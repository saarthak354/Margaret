import pytest

from backend import monitor
from backend.vocabulary import KEYTERM_BOOST, KEYTERMS


@pytest.mark.parametrize("enabled", [True, False])
def test_hints_set_once_on_shared_model(monkeypatch, enabled):
    import moonshine_voice

    monitor.shutdown()
    calls = []

    class FakeTranscriber:
        def __init__(self, *args, **kwargs):
            calls.append(kwargs)

        def close(self):
            pass

    monkeypatch.setenv("MOONSHINE_VOCABULARY_HINTS", "1" if enabled else "0")
    monkeypatch.setattr(moonshine_voice, "Transcriber", FakeTranscriber)
    monkeypatch.setattr(monitor, "location", lambda: "fixture")
    try:
        model = monitor.preload()
        assert monitor.preload() is model
        assert len(calls) == 1
        assert calls[0]["options"] == (
            {"keyterms": ",".join(KEYTERMS), "keyterm_boost": KEYTERM_BOOST}
            if enabled
            else None
        )
    finally:
        monitor.shutdown()
