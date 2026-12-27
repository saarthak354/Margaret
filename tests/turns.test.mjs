import test from "node:test";
import assert from "node:assert/strict";
import { setTimeout as wait } from "node:timers/promises";
import { TurnDetector, playParts } from "../frontend/lib/turns.js";

test("ignore quiet frames and short clicks, then wait for a full pause", () => {
  const d = new TurnDetector();
  for (let t = 0; t < 3000; t += 25) {
    assert.equal(d.observe(t === 150 ? 0.1 : 0.001, t), false);
  }
  assert.equal(d.lastVoice, null);
  for (let t = 3000; t <= 3250; t += 25) d.observe(0.04, t);
  assert.equal(d.observe(0, 3900), false);
  d.observe(0.04, 3925);
  assert.equal(d.observe(0, 4624), false);
  assert.equal(d.observe(0, 4625), true);
});

const events = [];
class Context {
  state = "running";
  createBufferSource() {
    return {
      connect() {},
      disconnect() {},
      start() {
        events.push("play");
        this.timer = setTimeout(() => this.onended(), 20);
      },
      stop() {
        clearTimeout(this.timer);
        this.onended();
      },
    };
  }
  createMediaStreamSource() {
    return { connect() {}, disconnect() {} };
  }
  createAnalyser() {
    let frame = 0;
    return {
      disconnect() {},
      getFloatTimeDomainData(a) {
        a.fill(frame++ < 10 ? 0.05 : 0);
      },
    };
  }
  decodeAudioData() {
    return {};
  }
}
function voice(url) {
  events.push(url.split("=")[1]);
  return new Response("audio", { headers: { "X-Voice-Parts": "2" } });
}

test("start playback before loading part two, cancel without replay", async () => {
  globalThis.fetch = voice;
  const ac = new AbortController();
  const playing = playParts(new Context(), "/voice", ac.signal);
  await wait(5);
  assert.deepEqual(events, ["0", "play", "1"]);
  ac.abort();
  await playing;
  assert.equal(events.length, 3);
});

test("hands-free sends once, mutes for both parts, listens again and releases mic", async () => {
  events.length = 0;
  const elements = new Map();
  const createElement = () => ({
    hidden: false,
    classList: { add() {}, remove() {} },
    querySelectorAll() {
      return [];
    },
    append() {},
    replaceChildren() {},
    setAttribute() {},
    focus() {},
  });
  function querySelector(key) {
    if (!elements.has(key)) elements.set(key, createElement());
    return elements.get(key);
  }
  const track = {
    enabled: true,
    stop() {
      this.stopped = true;
    },
  };
  const stream = { getTracks: () => [track], getAudioTracks: () => [track] };
  globalThis.document = {
    querySelector,
    createElement,
    addEventListener() {},
    querySelectorAll: () =>
      ["#talk", "#auto", "#type", "#finish"].map(querySelector),
  };
  globalThis.window = { addEventListener() {} };
  globalThis.Audio = class {
    pause() {}
  };
  globalThis.AudioContext = Context;
  navigator.mediaDevices = { getUserMedia: async () => stream };
  globalThis.MediaRecorder = class {
    constructor(s) {
      this.stream = s;
    }
    start() {
      events.push("record");
      this.state = "recording";
    }
    stop() {
      this.state = "inactive";
      queueMicrotask(() => this.onstop?.());
    }
  };
  globalThis.fetch = async (url) => {
    if (url.includes("/voice/")) {
      events.push(track.enabled ? "mic on" : "mic muted");
      return voice(url);
    }
    const history = [{ speaker: "margaret", text: "Morning." }];
    if (url.endsWith("/turn")) {
      events.push("send");
      history.push(
        { speaker: "student", text: "Hello" },
        { speaker: "margaret", text: "Hi. Hello." },
      );
    }
    return Response.json({
      history,
      version: history.length,
      session_id: "test",
      paused: false,
    });
  };
  await import("../frontend/app.js");
  await wait(5);
  const button = querySelector("#auto");
  button.onclick();
  try {
    for (
      let i = 0;
      i < 100 && events.filter((e) => e === "record").length < 2;
      ++i
    )
      await wait(25);
    assert.deepEqual(events, [
      "record",
      "send",
      "mic muted",
      "0",
      "play",
      "mic muted",
      "1",
      "play",
      "record",
    ]);
    assert.equal(track.enabled, true);
  } finally {
    button.onclick();
  }
  await wait(20);
  assert.equal(track.stopped, true);
  assert.equal(events.filter((e) => e === "send").length, 1);
  assert.equal(querySelector("#talk").disabled, false);
});

test("wait for playback before requesting more than one sentence ahead", async () => {
  const log = [];
  const ends = [];
  const context = new Context();
  context.createBufferSource = () => ({
    connect() {},
    disconnect() {},
    start() {
      log.push("start");
      ends.push(this.onended);
    },
    stop() {
      this.onended();
    },
  });
  globalThis.fetch = async (url) => {
    log.push(url.split("=")[1]);
    return new Response("wav", { headers: { "X-Voice-Parts": "3" } });
  };
  const playback = playParts(context, "/voice", new AbortController().signal);
  await wait(5);
  assert.deepEqual(log, ["0", "start", "1"]);
  ends.shift()();
  await wait(5);
  assert.deepEqual(log, ["0", "start", "1", "start", "2"]);
  ends.shift()();
  await wait(5);
  ends.shift()();
  await playback;
  assert.deepEqual(log, ["0", "start", "1", "start", "2", "start"]);
});

test("reject a missing voice part instead of playing corrupt audio", async () => {
  globalThis.fetch = async () => new Response("missing", { status: 404 });
  await assert.rejects(
    playParts(new Context(), "/voice", new AbortController().signal),
    /Voice unavailable/,
  );
});

import { LiveDraft } from "../frontend/lib/live.js";

test("longer pauses keep a late correction in the same recording", () => {
  const d = new TurnDetector(1300);
  for (let n = 0; n <= 100; n += 25) d.observe(0.04, n);
  assert.equal(d.observe(0, 1200), false);
  d.observe(0.05, 1250);
  assert.equal(d.observe(0, 2500), false);
  assert.equal(d.observe(0, 2550), true);
});

test("new speech invalidates a candidate and late drafts cannot replace it", async () => {
  let resolve;
  const shown = [];
  const d = new LiveDraft({ requestData() {} }, [], "/partial", (v) =>
    shown.push(v),
  );
  globalThis.fetch = () => new Promise((res) => (resolve = res));
  d.observe(250, 100);
  const pending = d.available();
  d.observe(300, 300);
  resolve(Response.json({ text: "no", receipt: "old" }));
  await pending;
  assert.deepEqual(shown, []);
  assert.equal(d.receipt, "");
  d.observe(500, 300);
  const second = d.available();
  resolve(Response.json({ text: "later", receipt: "current" }));
  await second;
  assert.equal(d.receipt, "current");
  d.observe(550, 550);
  assert.equal(d.receipt, "");
  d.close();
  assert.equal(shown.at(-1), "");
});

test("cancellation suppresses even a preview that returns after abort", async () => {
  let resolve;
  const shown = [];
  const d = new LiveDraft({ requestData() {} }, [], "/partial", (v) =>
    shown.push(v),
  );
  globalThis.fetch = () => new Promise((res) => (resolve = res));
  d.observe(200, 0);
  const pending = d.available();
  d.close();
  resolve(Response.json({ text: "wrong", receipt: "old" }));
  await pending;
  assert.deepEqual(shown, [""]);
  assert.equal(d.receipt, "");
});
