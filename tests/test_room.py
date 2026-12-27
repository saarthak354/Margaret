import asyncio
from contextlib import asynccontextmanager
from types import SimpleNamespace

from fastapi.testclient import TestClient
from google.genai import types

from backend import room
from backend.main import app
from backend.review import assess

client = TestClient(app)
headers = {"origin": "http://localhost", "host": "localhost"}


class FakeMonitor:
    def feed(self, data):
        return (
            [
                (
                    "student",
                    "I need a break" if data == b"xx" else "May I close the door?",
                )
            ]
            if data
            else []
        )

    def close(self):
        pass


def test_local_report():
    r = assess(["May I close the door?", "I feel overwhelmed"])
    assert len(r["items"]) == 4
    assert r["items"][2]["evidence"] == "May I close the door?"
    assert assess(["I need a break"])["items"] == []


def test_cloud_consent(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-only")
    with client.websocket_connect("/api/room/ws", headers=headers) as ws:
        ws.send_json({"mode": "cloud"})
        assert ws.receive_json()["kind"] == "error"
    assert client.get("/.env").status_code == 404
    assert "test-only" not in client.get("/api/room").text


def test_parallel_cloud_and_local(monkeypatch):
    monkeypatch.setattr(room, "Monitor", FakeMonitor)
    monkeypatch.setenv("GEMINI_API_KEY", "test-only")

    @asynccontextmanager
    async def mock_connection():
        queue = asyncio.Queue()

        async def send(audio=None, audio_stream_end=False):
            await queue.put("end" if audio_stream_end else audio.data)

        async def receive():
            assert await queue.get() == b"ab"
            assert await asyncio.wait_for(queue.get(), 1) == "end"
            yield types.LiveServerMessage(
                server_content={
                    "model_turn": {
                        "parts": [
                            {
                                "inline_data": {
                                    "mime_type": "audio/pcm;rate=24000",
                                    "data": b"pcm",
                                }
                            }
                        ]
                    }
                }
            )
            yield types.LiveServerMessage(server_content={"interrupted": True})
            await asyncio.Event().wait()

        yield SimpleNamespace(send_realtime_input=send, receive=receive)

    monkeypatch.setattr(room, "connection", mock_connection)
    with client.websocket_connect("/api/room/ws", headers=headers) as ws:
        ws.send_json({"mode": "cloud", "consent": True})
        assert ws.receive_json()["kind"] == "ready"
        ws.send_bytes(b"ab")
        packets = [ws.receive() for _ in range(3)]
        assert any(p.get("bytes") == b"pcm" for p in packets)
        assert "interrupt" in str(packets) and "student" in str(packets)
        ws.send_bytes(b"xx")
        assert ws.receive_json()["paused"]
        assert len(ws.receive_json()["report"]["items"]) == 4


def test_failed_connection_continues_locally(monkeypatch):
    @asynccontextmanager
    async def unavailable():
        raise ConnectionError(
            "You exceeded your current quota. private provider details"
        )
        yield

    monkeypatch.setenv("GEMINI_API_KEY", "test-only")
    monkeypatch.setattr(room, "Monitor", FakeMonitor)
    monkeypatch.setattr(room, "connection", unavailable)
    monkeypatch.setattr(room, "speak", lambda _: b"wav")
    coaching = []

    def review(lines, enabled):
        coaching.append(enabled)
        return assess(lines)

    monkeypatch.setattr(room, "assess", review)
    with client.websocket_connect("/api/room/ws", headers=headers) as ws:
        ws.send_json({"mode": "cloud", "consent": True, "coach": True})
        assert ws.receive_json()["kind"] == "ready"
        notice = ws.receive_json()
        assert notice["kind"] == "fallback" and "private" not in notice["text"]
        assert "quota" in notice["text"]
        ws.send_bytes(b"ab")
        assert ws.receive_json()["kind"] == "student"
        assert ws.receive_json()["kind"] == "margaret"
        assert ws.receive_bytes() == b"wav"
        ws.send_text("finish")
        assert not ws.receive_json()["paused"]
        assert ws.receive_json()["report"]["items"]
        assert coaching == [False]


def test_disconnect_keeps_history_and_stops_uploads(monkeypatch):
    sent = []
    remembered = []

    @asynccontextmanager
    async def disconnect():
        queue = asyncio.Queue()

        async def send(audio=None, audio_stream_end=False):
            if audio_stream_end:
                return
            sent.append(audio.data)
            await queue.put(audio.data)

        async def receive():
            await queue.get()
            yield types.LiveServerMessage(
                server_content={
                    "output_transcription": {"text": "I'm cold."},
                    "turn_complete": True,
                }
            )
            raise ConnectionError()

        yield SimpleNamespace(send_realtime_input=send, receive=receive)

    def answer(history, text):
        remembered.extend(t.text for t in history)
        return "Please close it."

    monkeypatch.setenv("GEMINI_API_KEY", "test-only")
    monkeypatch.setattr(room, "Monitor", FakeMonitor)
    monkeypatch.setattr(room, "connection", disconnect)
    monkeypatch.setattr(room, "speak", lambda _: b"wav")
    monkeypatch.setattr(room, "reply", answer)
    with client.websocket_connect("/api/room/ws", headers=headers) as ws:
        ws.send_json({"mode": "cloud", "consent": True})
        assert ws.receive_json()["kind"] == "ready"
        ws.send_bytes(b"ab")
        while ws.receive_json()["kind"] != "fallback":
            pass
        ws.send_bytes(b"cd")
        while ws.receive().get("bytes") != b"wav":
            pass
        ws.send_text("break")
        assert ws.receive_json()["paused"]
        assert sent == [b"ab"]
        assert "I'm cold." in remembered


def test_draft_is_not_a_turn(monkeypatch):
    class Draft(FakeMonitor):
        def feed(self, data):
            if data:
                return [("draft", "I need a break")]
            return [("student", "May I close the door?")]

    monkeypatch.setattr(room, "Monitor", Draft)
    with client.websocket_connect("/api/room/ws", headers=headers) as ws:
        ws.send_json({"mode": "local"})
        assert ws.receive_json()["kind"] == "ready"
        ws.send_bytes(b"ab")
        assert ws.receive_json()["kind"] == "draft"
        ws.send_text("finish")
        assert ws.receive_json()["kind"] == "student"
        assert not ws.receive_json()["paused"]
        assert (
            ws.receive_json()["report"]["items"][2]["evidence"]
            == "May I close the door?"
        )


def test_turn_buffer_waits_for_silence_and_joins_distress():
    import numpy as np

    from backend.monitor import RATE, TURN_QUIET_MS, TurnBuffer

    buffer = TurnBuffer()
    silence = np.zeros(RATE * TURN_QUIET_MS // 1000)
    buffer.update(1, "I cannot.", True)
    buffer.observe(silence[:-800])
    assert buffer.take() is None
    # Speech can restart before the next recognizer callback.
    buffer.observe(np.full(800, 0.1))
    buffer.observe(silence[:800])
    assert buffer.take() is None
    assert buffer.update(2, "Cope", False) == "I cannot. Cope"
    buffer.observe(silence)
    assert buffer.take() is None
    buffer.update(2, "Cope with this.", True)
    text = buffer.take()
    assert text == "I cannot. Cope with this."
    assert "distress" in room.cues(text)
    assert buffer.take() is None
    buffer.update(3, "Do you need a break?", True)
    assert buffer.take() is None
    assert buffer.take(flush=True) == "Do you need a break?"


def test_turn_buffer_keeps_negation_and_discards_draft():
    from backend.monitor import TurnBuffer

    buffer = TurnBuffer()
    buffer.update(1, "I am panicking.", False)
    buffer.update(1, "I am.", True)
    buffer.update(2, "Not panicking.", True)
    result = buffer.take(flush=True)
    assert result == "I am. Not panicking."
    assert "distress" not in room.cues(result)
    buffer.update(3, "I need help", False)
    assert buffer.take(flush=True) is None


def test_distress_after_fragment_join():
    for phrase in (
        "I really need my trainer.",
        "Im having a panic attack.",
        "Please stop.",
        "Cannot continue. Please stop.",
        "I am too upset to finish.",
        "I am having. A panic attack.",
    ):
        assert "distress" in room.cues(phrase)
    for phrase in (
        "Are you? Feeling overwhelmed?",
        "Do you need a break?",
        "I am not upset with you.",
        "Please stop rushing Margaret.",
        "Im not panicking.",
    ):
        assert "distress" not in room.cues(phrase)


def test_medium_stream_multiple_turns():
    from pathlib import Path

    import numpy as np
    import pytest

    from backend.monitor import Monitor
    from backend.preprocessing import preprocess_audio

    if not room.capabilities()["local"]:
        pytest.skip("Run setup_live.py to exercise the real Moonshine model")

    monitor = Monitor()
    try:
        for clip in ("turn0.ogg", "turn7.ogg"):
            audio = preprocess_audio(
                (Path(__file__).parent / "audio" / clip).read_bytes()
            )
            pcm = np.clip(audio * 32768, -32768, 32767).astype("<i2").tobytes()
            data = bytes(9600) + pcm + bytes(80000)
            events = []
            for i in range(0, len(data), 1600):
                events.extend(monitor.feed(data[i : i + 1600]))
            lines = [text for kind, text in events if kind == "student"]
            assert len(lines) == 1, lines
            assert ("distress" in room.cues(lines[0])) == (clip == "turn7.ogg"), lines
        assert not any(kind == "student" for kind, _ in monitor.feed(None))
    finally:
        monitor.close()


def test_adaptive_quiet_window():
    from backend.monitor import pause_ms

    assert pause_ms("My name is Daniel.") == 1700
    assert pause_ms("May I help you with.") == 1700
    assert pause_ms("I was wondering if you could...") == 1700
    assert pause_ms("Please tell me what you prefer.") == 1300
    assert pause_ms("May I close the door?") == 1050


def test_resumed_speech_resets_short_window():
    import numpy as np

    from backend.monitor import TurnBuffer

    turn = TurnBuffer()
    turn.update(1, "May I close the door?", True)
    turn.observe(np.zeros(16000))
    assert turn.take() is None
    turn.observe(np.full(800, 0.12))
    turn.observe(np.zeros(800))
    assert turn.take() is None
    turn.update(2, "Or would you like it open?", True)
    turn.observe(np.zeros(16000))
    assert turn.take() == "May I close the door? Or would you like it open?"
    assert turn.take() is None
