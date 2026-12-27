const $ = (id) => document.getElementById(id);
const chat = $("chat"),
  start = $("talk"),
  cloud = $("cloud"),
  coach = $("coach");
let ws,
  ctx,
  stream,
  source,
  capture,
  next = 0,
  paused = false,
  ending = false,
  ready = false,
  done = false,
  active = false,
  epoch = 0;
const sources = new Set();
function status(t) {
  $("status").textContent = t;
}
function append(label, text, style = "") {
  const el = document.createElement("article"),
    name = document.createElement("strong"),
    body = document.createElement("div");
  el.className = "turn " + style;
  name.textContent = label;
  body.textContent = text;
  el.append(name, body);
  chat.append(el);
  chat.scrollTop = chat.scrollHeight;
}
function cancelSound() {
  epoch++;
  for (const s of sources) s.stop();
  sources.clear();
  next = 0;
}
function release() {
  active = false;
  ready = false;
  cancelSound();
  capture?.disconnect();
  source?.disconnect();
  stream?.getTracks().forEach((t) => t.stop());
  if (ctx && ctx.state !== "closed") ctx.close().catch(() => {});
  $("draft").hidden = true;
  $("finish").disabled = $("break").disabled = true;
}
function fail(message) {
  ending = true;
  done = true;
  release();
  ws?.close();
  if (!paused) status(message);
  $("reset").hidden = false;
}
function finish(reason) {
  if (ending) return;
  paused = reason === "break";
  ending = true;
  release();
  status(
    reason === "break"
      ? "Practice stopped. Speak with your trainer now."
      : "Preparing feedback…",
  );
  if (ws?.readyState === 1) ws.send(reason);
  else fail("Connection closed. Use offline practice.");
}
async function play(data) {
  const token = epoch;
  let b;
  if (cloud.checked) {
    const pcm = new Int16Array(data);
    b = ctx.createBuffer(1, pcm.length, 24000);
    const out = b.getChannelData(0);
    for (let i = 0; i < pcm.length; i++) out[i] = pcm[i] / 32768;
  } else b = await ctx.decodeAudioData(data);
  if (token !== epoch || ending) return;
  const s = ctx.createBufferSource();
  s.buffer = b;
  s.connect(ctx.destination);
  next = Math.max(next, ctx.currentTime + 0.025);
  sources.add(s);
  s.onended = () => sources.delete(s);
  s.start(next);
  next += b.duration;
}
function report(msg) {
  done = true;
  const r = msg.report;
  $("title").textContent = "Session review";
  const lines = [
    "Margaret · Practice reflection",
    r.source,
    msg.seconds + " seconds",
  ];
  append("Session review", lines.slice(1).join(" · "));
  for (const item of r.items) {
    const desc =
      item.tip + (item.evidence ? " You said “" + item.evidence + "”" : "");
    append(item.area, desc);
    lines.push(item.area, desc);
  }
  if (!r.items.length)
    append("No feedback", "No completed student turns to review.");
  if (r.coach) {
    append("Try saying", r.coach);
    lines.push(r.coach);
  }
  if (msg.usage?.total_token_count)
    lines.push(
      "Last Gemini usage update " + msg.usage.total_token_count + " tokens",
    );
  $("save").hidden = false;
  $("save").onclick = () => {
    const a = document.createElement("a");
    a.download = "Margaret-review.txt";
    a.href = URL.createObjectURL(
      new Blob([lines.join("\n\n")], { type: "text/plain" }),
    );
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 2000);
  };
  $("reset").hidden = false;
}
function receive(e) {
  if (e.data instanceof ArrayBuffer) {
    if (ready && !ending)
      play(e.data).catch(() => {
        if (!ending) fail("Audio playback failed. Try offline practice.");
      });
    return;
  }
  const m = JSON.parse(e.data);
  if (m.kind === "error") return fail(m.text);
  if (m.kind === "report") return report(m);
  if (m.kind === "stop") {
    ending = true;
    release();
    paused ||= m.paused;
    if (!paused || m.paused) status(m.text);
    if (m.paused) append("Training assistant", m.text, "assistant");
    return;
  }
  if (ending) return;
  if (m.kind === "ready") {
    ready = true;
    chat.replaceChildren();
    $("finish").disabled = false;
    status(
      cloud.checked
        ? "Live · Microphone on · Speak to interrupt"
        : "Local · Listening · Pause to send",
    );
    return;
  }
  if (m.kind === "fallback") {
    cancelSound();
    cloud.checked = coach.checked = false;
    $("draft").hidden = true;
    append("Training assistant", m.text, "assistant");
    status("Local · Listening · Pause to send");
    return;
  }
  if (m.kind === "interrupt") {
    cancelSound();
    $("draft").hidden = true;
    return;
  }
  if (m.kind === "draft" || m.kind === "speaking") {
    $("draft").hidden = false;
    $("draft").textContent =
      (m.kind === "draft" ? "You · " : "Margaret · ") + m.text;
    return;
  }
  $("draft").hidden = true;
  append(
    {
      student: "You · Moonshine",
      google: "Google heard",
      margaret: "Margaret",
    }[m.kind],
    m.text,
    m.kind === "student" ? "student" : "",
  );
}
start.onclick = async () => {
  active = true;
  start.hidden = true;
  cloud.disabled = coach.disabled = true;
  $("break").disabled = false;
  status("Allow microphone access…");
  try {
    ctx = new AudioContext({ sampleRate: 16000 });
    await ctx.resume();
    await ctx.audioWorklet.addModule("/capture.js");
    if (!active) return;
    stream = await navigator.mediaDevices.getUserMedia({
      audio: {
        echoCancellation: true,
        noiseSuppression: true,
        channelCount: 1,
      },
    });
    if (!active) return release();
    stream.getAudioTracks()[0].onended = () => finish("finish");
    source = ctx.createMediaStreamSource(stream);
    capture = new AudioWorkletNode(ctx, "capture");
    capture.port.onmessage = (e) => {
      if (!ready || ending || ws.readyState !== 1) return;
      if (ws.bufferedAmount > 96000)
        return fail("Connection too slow. Try offline practice.");
      ws.send(
        !cloud.checked && sources.size
          ? new ArrayBuffer(e.data.byteLength)
          : e.data,
      );
    };
    source.connect(capture);
    capture.connect(ctx.destination);
    status("Connecting…");
    ws = new WebSocket(location.origin.replace(/^http/, "ws") + "/api/room/ws");
    ws.binaryType = "arraybuffer";
    ws.onopen = () =>
      ws.send(
        JSON.stringify({
          mode: cloud.checked ? "cloud" : "local",
          consent: cloud.checked,
          coach: coach.checked,
        }),
      );
    ws.onmessage = receive;
    ws.onclose = () => {
      if (!done)
        fail(
          "Disconnected. Microphone off. Offline practice remains available.",
        );
    };
    setTimeout(() => {
      if (!ready && !ending)
        fail("Connection timed out. Try offline practice.");
    }, 25000);
  } catch {
    fail(
      "Check microphone permission and browser audio support. Offline practice remains available.",
    );
  }
};
$("finish").onclick = () => finish("finish");
$("break").onclick = () => finish("break");
$("reset").onclick = () => location.reload();
document.addEventListener("visibilitychange", () => {
  if (document.hidden && active) finish("finish");
});
window.addEventListener("pagehide", () => {
  ending = true;
  release();
  ws?.close();
});
cloud.onchange = () => {
  coach.disabled = !cloud.checked;
  coach.checked = false;
  status(
    cloud.checked
      ? "Gemini Live + local Moonshine"
      : "Moonshine + Piper · Local",
  );
};
fetch("/api/room")
  .then((r) => r.json())
  .then((info) => {
    cloud.checked = coach.checked = false;
    cloud.disabled = !info.cloud || !info.local;
    start.disabled = !info.local;
    $("availability").textContent = !info.local
      ? "Install Moonshine with setup_live.py or use offline practice."
      : info.cloud
        ? "Gemini Live is optional. Leave unchecked for local practice."
        : "Local voice ready. Gemini Live requires a server API key.";
  })
  .catch(() => status("Use offline practice."));
