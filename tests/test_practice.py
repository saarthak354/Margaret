import pytest
from fastapi.testclient import TestClient

from backend.conversation import PAUSE, cues, reply
from backend.main import app
from backend.sessions import SessionStore, Turn

client = TestClient(app)


def start():
    return "/api/sessions/" + client.post("/api/sessions").json()["session_id"]


def say(key, text):
    result = client.post(key + "/message", json={"text": text})
    assert result.status_code == 200
    return result.json()["history"][-1]["text"]


@pytest.mark.parametrize(
    "text",
    [
        "I'm feeling overwhelmed",
        "I need a break",
        "I am having a panic attack",
        "I'm panicking",
        "I can't do this anymore",
        "Stop the simulation",
        "I'm really struggling with this",
        "I feel like crying",
        "I need my trainer",
        "I don't feel safe",
        "I feel overwhelmed, hurry up",
        "I am not okay",
    ],
)
def test_distress(text):
    assert reply([], text) == PAUSE


@pytest.mark.parametrize(
    "text",
    [
        "No need to hurry",
        "You don't have to shower now",
        "I won't force you",
        "Would you like to shower now or later?",
        "We don't need to rush.",
        "You do not have to get in.",
        "There's no hurry",
        "We have time",
        "Are you feeling overwhelmed?",
        "I'm not panicking.",
    ],
)
def test_patient(text):
    assert not cues(text) & {"pressure", "distress"}


@pytest.mark.parametrize(
    "text",
    [
        "Hurry up",
        "You must shower",
        "Get in the shower",
        "You have no choice",
        "You need to take a shower",
        "Let's go, we're late",
        "Stop arguing",
        "I will force you",
        "Please hurry, I'm in a rush",
    ],
)
def test_pressure(text):
    assert "pressure" in cues(text)


def test_handoff_final():
    key = start()
    assert "trainer" in say(key, "I'm overwhelmed")
    assert (
        client.post(key + "/message", json={"text": "start again"}).status_code == 409
    )
    result = client.post(key + "/finish").json()
    assert result == {"feedback": {}, "paused": True}
    assert client.get(key + "/history").status_code == 404


def test_complete():
    key = start()
    assert "Sarah" in say(key, "My name is Sarah.")
    assert "stop" in say(key, "Hurry up now")
    assert "space" in say(key, "Can we talk?")
    assert "slowing" in say(key, "Sorry")
    assert "cold" in say(key, "What worries you?")
    say(key, "Can I bring a warm towel and close the door?")
    assert "decide" in say(key, "Can I come back after tea?")
    assert "tea" in say(key, "What did we agree?")
    assert "Sarah" in say(key, "Do you remember my name?")
    assert "Sarah" not in say(start(), "Do you remember my name?")
    data = client.post(key + "/finish").json()["feedback"]
    assert set(data) == {"Communication", "Consent", "Dignity"}
    assert "privacy" in data["Dignity"]
    assert client.get(key + "/history").status_code == 404


def test_invalid_audio_and_empty_text():
    key = start()
    assert client.post(key + "/turn", files={"audio": b"garbage"}).status_code == 422
    assert client.post(key + "/message", json={"text": "  "}).status_code == 422
    assert client.get(key + "/history").json()["version"] == 1


def test_expire():
    now = [1]
    store = SessionStore(ttl=5, clock=lambda: now[0])
    key = store.create()
    now[0] += 6
    with pytest.raises(KeyError):
        store.history(key)


def test_atomic():
    store = SessionStore()
    key = store.create()
    pair = (Turn("student", "Hi"), Turn("margaret", "Hello"))
    store.extend(key, pair, 0)
    with pytest.raises(ValueError):
        store.extend(key, pair, 0)
    assert store.history(key) == pair


def test_gentle_opening():
    assert "Emma" in say(start(), "Hi Margaret, I'm Emma.")
    assert "pressure" not in cues("What would make you comfortable?")
    assert "pressure" in cues("No hurry, but you have to get in.")
    assert "pressure" in cues("I'll leave the door open.")


def test_local_voice_roundtrip():
    """Exercise Piper -> in-memory WAV upload -> Whisper -> spoken handoff."""
    from pathlib import Path

    from backend.voice import VOICE, speak

    if not VOICE.exists() or not Path("models/base/model.bin").exists():
        pytest.skip("Run setup_models.py for speech integration")
    key = start()
    wav = speak("Please stop the simulation. I need my trainer.")
    r = client.post(key + "/turn", files={"audio": ("practice.wav", wav, "audio/wav")})
    assert r.status_code == 200
    assert r.json()["paused"], r.json()["transcript"]
    assert client.get(key + "/voice/2").content.startswith(b"RIFF")
    assert client.get(key + "/voice/1").status_code == 404


def test_ambiguous_transcript():
    assert reply([], "If you're overwhelmed, you need a brick.") == PAUSE
    assert reply([], "Are you overwhelmed, Margaret?") != PAUSE


def test_sentence_audio(monkeypatch):
    from backend import main

    key = start()
    calls = []

    def fake_speak(text):
        calls.append(text)
        return b"RIFF"

    monkeypatch.setattr(main, "speak", fake_speak)
    monkeypatch.setattr(main, "VOICE", main.Path(__file__))
    url = key + "/voice/0"
    first = client.get(url + "?part=0")
    n = int(first.headers["X-Voice-Parts"])
    assert n > 1 and len(calls) == 1
    for i in range(1, n):
        assert client.get(url + f"?part={i}").status_code == 200
    assert " ".join(calls) == main.OPENING
    for i in [-1, n]:
        assert client.get(url + f"?part={i}").status_code == 404
    assert len(calls) == n
    assert client.get(url).status_code == 200
    assert calls[-1] == main.OPENING
    say(key, "Hello")
    assert client.get(key + "/voice/1?part=0").status_code == 404
    client.post(key + "/finish")
    assert client.get(url + "?part=0").status_code == 404
