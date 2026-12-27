import numpy as np
from fastapi.testclient import TestClient

from backend import live, main

client = TestClient(main.app)


def session():
    return "/api/sessions/" + client.post("/api/sessions").json()["session_id"]


def send(key, action, raw, **fields):
    return client.post(
        key + "/" + action, files={"audio": ("clip.webm", raw)}, data=fields
    )


def test_drafts_do_not_commit_or_score(monkeypatch):
    key = session()
    monkeypatch.setattr(main, "preprocess_audio", lambda b: np.ones(8000))
    monkeypatch.setattr(main, "recognize", lambda *a, **kw: "I need my trainer")
    for candidate in (False, True):
        result = send(key, "partial", b"recording", candidate=candidate).json()
        assert bool(result["receipt"]) == candidate
        assert "trainer" in result["text"]
        assert client.get(key + "/history").json()["version"] == 1
    assert client.post(key + "/finish").json() == {"feedback": {}, "paused": False}
    assert send(key, "partial", b"recording").status_code == 404


def test_candidate_reuse_is_scoped_and_rejects_corrections(monkeypatch):
    key = session()
    calls = []

    def recognize(samples, **kwargs):
        calls.append(kwargs)
        return "Good morning" if kwargs.get("preview") else "I need a break"

    monkeypatch.setattr(main, "recognize", recognize)
    monkeypatch.setattr(
        main,
        "preprocess_audio",
        lambda b: np.r_[
            np.ones(8000), np.zeros(3200) if b.endswith(b"quiet") else np.ones(0)
        ],
    )
    prefix = b"audio"
    receipt = send(key, "partial", prefix, candidate=True).json()["receipt"]
    r = send(key, "turn", prefix + b"quiet", receipt=receipt)
    assert (
        r.headers["x-live-reused"] == "yes"
        and len(calls) == 1
        and not r.json()["paused"]
    )
    r = send(key, "turn", prefix + b"quiet", receipt=receipt)
    assert r.headers["x-live-reused"] == "no" and r.json()["paused"]
    assert send(key, "partial", prefix).status_code == 409
    assert send(key, "turn", prefix).status_code == 409


def test_prefix_validation(monkeypatch):
    samples = np.ones(1234)
    r = live.issue("a", 1, b"hello", samples, "Hi")
    quiet = np.r_[samples, np.zeros(400)]
    assert live.verified_text(r, "a", 1, b"hello!", quiet) == "Hi"
    for bad in ("", "invalid", "[]", r + "x", r.replace("Hi", "Bye")):
        assert live.verified_text(bad, "a", 1, b"hello!", quiet) is None
    assert live.verified_text(r, "b", 1, b"hello!", quiet) is None
    assert live.verified_text(r, "a", 1, b"other!", quiet) is None
    assert (
        live.verified_text(r, "a", 1, b"hello!", np.r_[samples, np.ones(100)]) is None
    )
    assert (
        live.verified_text(r, "a", 1, b"hello!", np.r_[samples, np.zeros(20000)])
        is None
    )
    now = live.time.monotonic()
    monkeypatch.setattr(live.time, "monotonic", lambda: now + 60)
    assert live.verified_text(r, "a", 1, b"hello!", quiet) is None


def test_bad_fragment_is_optional():
    key = session()
    assert send(key, "partial", b"not audio").json() == {"text": ""}
    assert client.get(key + "/history").json()["version"] == 1
