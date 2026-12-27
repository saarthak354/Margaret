// Browser resamples the input device to the AudioContext's 16 kHz.
class Capture extends AudioWorkletProcessor {
  buffer = new Int16Array(800);
  offset = 0;
  process(inputs) {
    for (const x of inputs[0]?.[0] || []) {
      this.buffer[this.offset++] = Math.max(-32768, Math.min(32767, x * 32768));
      if (this.offset === 800) {
        this.port.postMessage(this.buffer.buffer, [this.buffer.buffer]);
        this.buffer = new Int16Array(800);
        this.offset = 0;
      }
    }
    return true;
  }
}
registerProcessor("capture", Capture);
