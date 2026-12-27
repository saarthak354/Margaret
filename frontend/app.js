import { LiveDraft } from "./lib/live.js";
import { playParts, watchTurn } from "./lib/turns.js";
import { apiClient } from "./lib/api.js";
const $ = (selector) => document.querySelector(selector);
const chat = $("#chat"),
  form = $("form"),
  input = $("input"),
  talk = $("#talk");
const auto = $("#auto");
let context,
  playback,
  handsFree = null,
  monitor,
  draft,
  pendingMic;
function unlockAudio() {
  try {
    context ??= new AudioContext();
    if (context.state === "suspended") context.resume().catch(() => {});
  } catch {
    /* Full WAV playback is available without Web Audio. */
  }
}
document.addEventListener("click", unlockAudio, { once: true });
const sound = new Audio();
const ready = "Your turn · Up to 29 seconds";
let key,
  enabled = true,
  recording,
  timer,
  generation = 0,
  playId = 0,
  paused = false;
let last,
  busy = false;
function status(message) {
  $("#status").textContent = message;
}
function lock(value) {
  busy = value;
  for (const el of document.querySelectorAll(
    "#buttons button, form button, #finish, input",
  ))
    el.disabled = value;
  auto.disabled = value && !handsFree;
  if (handsFree) talk.disabled = $("#type").disabled = true;
  for (const button of chat.querySelectorAll(".label button"))
    button.disabled = value;
}
function stopSound() {
  playId++;
  playback?.abort();
  playback = null;
  sound.pause();
  window.speechSynthesis?.cancel();
}
async function play(index, turn) {
  if (recording || busy || document.hidden || $("dialog").open) return;
  if (handsFree) clearTimeout(handsFree.resume);
  unlockAudio();
  stopSound();
  const id = playId;
  const done = () => {
    if (id !== playId) return;
    if (handsFree) return listenAgain();
    status(paused ? "Practice stopped · Speak with your trainer" : ready);
  };
  const failed = () => {
    if (id !== playId) return;
    leaveAuto();
    status("Audio unavailable. Tap the speaker beside the reply to retry.");
  };
  const url = "/api/sessions/" + key + "/voice/" + index;
  sound.onended = done;
  status(
    turn.speaker === "assistant"
      ? "Training assistant speaking…"
      : "Margaret is speaking…",
  );
  try {
    if (context?.state === "running") {
      playback = new AbortController();
      await playParts(context, url, playback.signal);
      done();
    } else {
      sound.src = url;
      await sound.play();
    }
  } catch {
    if (id !== playId) return;
    const voice = window.speechSynthesis
      ?.getVoices()
      .find((v) => v.localService && v.lang.startsWith("en"));
    if (!voice) return failed();
    const u = new SpeechSynthesisUtterance(turn.text);
    Object.assign(u, { voice, rate: 0.93, onend: done, onerror: failed });
    speechSynthesis.speak(u);
  }
}
function show(data) {
  paused = data.paused;
  if (paused) leaveAuto();
  chat.replaceChildren();
  data.history.forEach((turn, index) => {
    const row = document.createElement("article");
    row.className = "turn " + turn.speaker;
    const label = document.createElement("span");
    label.className = "label";
    label.textContent = {
      student: "You",
      margaret: "Margaret",
      assistant: "Training assistant",
    }[turn.speaker];
    if (turn.speaker !== "student") {
      const replay = document.createElement("button");
      replay.innerHTML = '<svg><use href="#sound"/></svg>';
      replay.setAttribute("aria-label", "Replay " + label.textContent);
      replay.onclick = () => play(index, turn);
      label.append(replay);
    }
    const text = document.createElement("div");
    text.textContent = turn.text;
    row.append(label, text);
    chat.append(row);
  });
  chat.scrollTop = chat.scrollHeight;
  if (paused) {
    $("#buttons").hidden = form.hidden = $("#pause").hidden = true;
    $("#title").textContent = "Practice stopped";
    $("#finish").textContent = "Review practice →";
  }
  last = [data.version - 1, data.history.at(-1)];
  lock(false);
  status(paused ? "Speak with your trainer before continuing." : ready);
  if (data.version > 1 && enabled && !document.hidden && !$("dialog").open)
    play(...last);
  else if (handsFree) listenAgain();
}
function error(e) {
  leaveAuto();
  lock(false);
  status(
    paused
      ? "Practice stopped. Please speak with your trainer now."
      : e.message,
  );
  if (!key || e.message.includes("expired")) {
    form.hidden =
      $("#buttons").hidden =
      $("#pause").hidden =
      $("#finish").hidden =
        true;
    $("#reset").hidden = false;
  }
}
async function submit(path, body) {
  const id = generation;
  stopSound();
  lock(true);
  if (!paused) status("Listening to your reply…");
  try {
    const data = await apiClient("/" + key + path, body);
    if (id !== generation) return;
    input.value = "";
    show(data);
    if (!form.hidden) input.focus();
  } catch (e) {
    if (id === generation) error(e);
  }
}
function leaveAuto() {
  if (!handsFree) return;
  const previous = handsFree;
  if (previous.pending) pendingMic = null;
  handsFree = null;
  clearTimeout(previous.resume);
  if (recording) stopRecording(true);
  previous.stream?.getTracks().forEach((t) => t.stop());
  auto.textContent = "Hands-free";
  auto.setAttribute("aria-pressed", "false");
  lock(busy && !previous.pending);
}
function listenAgain() {
  const active = handsFree;
  clearTimeout(active.resume);
  active.resume = setTimeout(() => {
    if (active === handsFree && !paused && !document.hidden) {
      try {
        record(active.stream, active);
      } catch {
        error(new Error("Try manual recording or type instead."));
      }
    }
  }, 150);
}
function stopRecording(discard = false) {
  if (!recording) return;
  clearInterval(timer);
  draft?.close();
  draft = null;
  monitor?.stop();
  monitor = null;
  if (discard) recording.onstop = null;
  if (recording.state !== "inactive") recording.stop();
  for (const track of recording.stream.getTracks()) {
    if (handsFree) track.enabled = false;
    else track.stop();
  }
  recording = null;
  talk.classList.remove("live");
  $("#talk span").textContent = "Tap to speak";
  // Block a second recording until MediaRecorder has delivered the final blob.
  lock(!discard);
}
function record(stream, active) {
  lock(true);
  const id = generation;
  stream.getTracks().forEach((t) => (t.enabled = true));
  const chunks = [];
  const rec = (recording = new MediaRecorder(stream));
  const preview = (draft = new LiveDraft(
    rec,
    chunks,
    "/api/sessions/" + key + "/partial",
    (text) => {
      const el = $("#draft");
      el.textContent = text ? "Draft · " + text : "";
      el.hidden = !text;
    },
  ));
  rec.ondataavailable = (e) => {
    chunks.push(e.data);
    preview.available();
  };
  rec.onstop = () => {
    if (id !== generation) return;
    if (active && handsFree !== active) {
      lock(false);
      return;
    }
    const data = new FormData();
    data.append("audio", new Blob(chunks, { type: rec.mimeType }), "turn");
    if (preview.receipt) data.append("receipt", preview.receipt);
    submit("/turn", data);
  };
  rec.onerror = () => {
    if (recording !== rec) return;
    stopRecording(true);
    error(new Error("Recording interrupted. Try again or type instead."));
  };
  rec.start();
  if (context?.state === "running") {
    try {
      monitor = watchTurn(
        context,
        stream,
        () => {
          if (active) stopRecording();
        },
        (now, lastVoice) => preview.observe(now, lastVoice),
        $("#longPause").checked ? 1300 : 700,
      );
    } catch {
      if (active) throw new Error("No audio monitor");
    }
  }
  if (active) {
    $("#finish").disabled = false;
    if (context?.state !== "running") throw new Error("No Web Audio");
  } else {
    talk.disabled = false;
    talk.classList.add("live");
    $("#talk span").textContent = "Stop & send";
  }
  const start = Date.now();
  function tick() {
    const left = 29 - Math.floor((Date.now() - start) / 1000);
    if (left <= 0) {
      if (active && !monitor.heard) {
        leaveAuto();
        return status("No speech heard · Mic off");
      }
      return stopRecording();
    }
    status(
      active
        ? (monitor.heard ? "Pause to send" : "Listening") +
            " · " +
            left +
            "s left"
        : "Recording · " + left + "s left",
    );
  }
  tick();
  timer = setInterval(tick, 250);
}

async function openMic(active) {
  const id = generation;
  const request = (pendingMic = {});
  stopSound();
  unlockAudio();
  lock(true);
  status("Allow microphone access to begin");
  let stream;
  try {
    stream = await navigator.mediaDevices.getUserMedia({
      audio: { echoCancellation: true, noiseSuppression: true },
    });
    if (
      pendingMic !== request ||
      id !== generation ||
      active !== handsFree ||
      document.hidden
    ) {
      stream.getTracks().forEach((t) => t.stop());
      if (pendingMic === request) {
        pendingMic = null;
        leaveAuto();
        lock(false);
      }
      return;
    }
    if (active) {
      active.stream = stream;
      active.pending = false;
    }
    stream.getAudioTracks()[0].onended = () => {
      if (active ? active !== handsFree : recording?.stream !== stream) return;
      stopRecording(true);
      error(new Error("Microphone disconnected. Try again or type instead."));
    };
    record(stream, active);
  } catch {
    stream?.getTracks().forEach((t) => t.stop());
    if (pendingMic !== request || id !== generation || active !== handsFree)
      return;
    stopRecording(true);
    error(
      new Error(
        active
          ? "Hands-free unavailable. Try Tap to speak or type."
          : "Microphone unavailable. Allow access or type instead.",
      ),
    );
  } finally {
    if (pendingMic === request) pendingMic = null;
  }
}
talk.onclick = () => (recording ? stopRecording() : openMic(null));
auto.onclick = () => {
  if (handsFree) {
    leaveAuto();
    if (!busy) {
      stopSound();
      status("Mic off · " + ready);
    }
    return;
  }
  handsFree = { pending: true };
  auto.textContent = "Stop mic";
  auto.setAttribute("aria-pressed", "true");
  openMic(handsFree);
};
function leavePage() {
  if (pendingMic) {
    pendingMic = null;
    lock(false);
  }
  leaveAuto();
  stopRecording(true);
  stopSound();
  if (!busy && !paused && !$("#finish").hidden) status("Mic off · " + ready);
}
document.addEventListener("visibilitychange", () => {
  if (document.hidden) leavePage();
});
window.addEventListener("pagehide", leavePage);
$("#type").onclick = () => {
  form.hidden = false;
  $("#buttons").hidden = true;
  input.focus();
};
$("#back").onclick = () => {
  form.hidden = true;
  $("#buttons").hidden = false;
};
form.onsubmit = (e) => {
  e.preventDefault();
  if (input.value.trim() && !busy)
    submit("/message", { text: input.value.trim() });
};
$("#voice").onclick = () => {
  enabled = !enabled;
  $("#voice span").textContent = enabled ? "Voice on" : "Voice off";
  if (handsFree) {
    if (!enabled && !busy && !recording) {
      stopSound();
      clearTimeout(handsFree.resume);
      listenAgain();
    }
    return;
  }
  if (enabled && last) play(...last);
  else {
    stopSound();
    if (!busy) status(paused ? "Speak with your trainer." : ready);
  }
};
$("#pause").onclick = () => {
  generation++;
  pendingMic = null;
  paused = true;
  leaveAuto();
  stopRecording(true);
  stopSound();
  form.hidden = $("#buttons").hidden = $("#pause").hidden = true;
  $("#title").textContent = "Practice stopped";
  status("Take a break and speak with your trainer now.");
  submit("/message", { text: "I need a break." });
};
$("#finish").onclick = async () => {
  leaveAuto();
  stopSound();
  lock(true);
  $("#pause").hidden = true;
  try {
    const data = await apiClient("/" + key + "/finish");
    chat.replaceChildren();
    $("#title").textContent = "Your feedback";
    for (const [category, message] of Object.entries(data.feedback)) {
      const row = document.createElement("article");
      row.className = "turn";
      const heading = document.createElement("strong");
      heading.textContent = category;
      row.append(heading, message);
      chat.append(row);
    }
    if (!chat.children.length)
      chat.textContent = data.paused
        ? "No assessment. Take a break and speak with your trainer."
        : "There are no practice turns to review yet.";
    $("#buttons").hidden =
      form.hidden =
      $("#voice").hidden =
      $("#finish").hidden =
        true;
    $("#reset").hidden = false;
    status(
      data.paused
        ? "Please speak with your trainer."
        : "Practice complete · Transcript cleared",
    );
  } catch (e) {
    $("#pause").hidden = paused;
    error(e);
  }
};
$("#reset").onclick = () => location.reload();
$("#help").onclick = () => {
  leavePage();
  $("dialog").showModal();
};
$("#close").onclick = () => $("dialog").close();
lock(true);
$("#pause").disabled = true;
apiClient("")
  .then((data) => {
    key = data.session_id;
    $("#pause").disabled = false;
    show(data);
  })
  .catch(error);
