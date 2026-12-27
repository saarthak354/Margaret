// Energy-based end-of-turn detection. Record from the outset to retain initial
// consonants, but never upload an idle window. Caller samples every 25 ms.
export class TurnDetector {
  constructor(quietMs = 700) {
    this.quietMs = quietMs;
  }
  floor = 0.003;
  run = 0;
  lastVoice = null;

  observe(rms, now) {
    const threshold = Math.max(0.009, this.floor * 3);
    if (rms > threshold) {
      this.run++;
      if (this.run >= 4 || this.lastVoice !== null) this.lastVoice = now;
    } else {
      this.run = 0;
      if (this.lastVoice === null) this.floor += 0.05 * (rms - this.floor);
    }
    return this.lastVoice !== null && now - this.lastVoice >= this.quietMs;
  }
}

export function watchTurn(context, stream, onEnd, onFrame, quietMs) {
  const source = context.createMediaStreamSource(stream);
  const meter = context.createAnalyser();
  meter.fftSize = 1024;
  source.connect(meter);
  const samples = new Float32Array(meter.fftSize);
  const detector = new TurnDetector(quietMs);
  const timer = setInterval(() => {
    meter.getFloatTimeDomainData(samples);
    let energy = 0;
    for (const sample of samples) energy += sample * sample;
    const now = performance.now();
    const finished = detector.observe(Math.sqrt(energy / samples.length), now);
    onFrame?.(now, detector.lastVoice);
    if (finished) onEnd();
  }, 25);
  return {
    get heard() {
      return detector.lastVoice !== null;
    },
    stop() {
      clearInterval(timer);
      source.disconnect();
      meter.disconnect();
    },
  };
}

// Fetch one sentence ahead. The first sentence starts before the rest of
// the reply is synthesised. One abort signal covers playback and downloads.
export async function playParts(context, url, signal) {
  async function load(part) {
    const response = await fetch(url + "?part=" + part, { signal });
    if (!response.ok) throw new Error("Voice unavailable");
    const count = Number(response.headers.get("X-Voice-Parts")) || 1;
    const buffer = await context.decodeAudioData(await response.arrayBuffer());
    return { count, buffer };
  }

  let current = await load(0);
  for (let i = 0; ; i++) {
    if (signal.aborted) return;
    if (context.state !== "running") throw new Error("Audio paused");
    const source = context.createBufferSource();
    source.buffer = current.buffer;
    source.connect(context.destination);
    const ended = new Promise((resolve) => {
      source.onended = resolve;
    });
    const cancel = () => source.stop();
    source.start();
    signal.addEventListener("abort", cancel, { once: true });
    const next = i + 1 < current.count ? load(i + 1) : null;
    try {
      [, current] = await Promise.all([ended, next]);
    } catch (e) {
      source.stop();
      throw e;
    } finally {
      signal.removeEventListener("abort", cancel);
      source.disconnect();
    }
    if (!current) return;
  }
}
