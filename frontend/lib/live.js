// A draft can be displayed but never sent as a student's message. The normal
// recorder retains every chunk, including the one flushed at stop().
export class LiveDraft {
  constructor(recorder, chunks, url, show) {
    this.recorder = recorder;
    this.chunks = chunks;
    this.url = url;
    this.show = show;
    this.abort = new AbortController();
    this.next = null;
    this.pending = null;
    this.lastVoice = null;
    this.receipt = "";
    this.busy = false;
  }

  observe(now, lastVoice) {
    if (lastVoice === null || this.abort.signal.aborted) return;
    if (lastVoice !== this.lastVoice) {
      this.lastVoice = lastVoice;
      this.receipt = "";
    }
    this.next ??= now + 620;
    if (this.busy || this.pending || !this.recorder.requestData) return;
    const quiet = now - lastVoice;
    const candidate = quiet >= 125 && this.candidateAt !== lastVoice;
    if (!candidate && (quiet >= 100 || now < this.next)) return;
    this.next = now + 1400;
    if (candidate) this.candidateAt = lastVoice;
    this.pending = { candidate, lastVoice };
    try {
      this.recorder.requestData();
    } catch {
      // Unsupported container or an interrupted recording. Keep the full path.
      this.pending = null;
    }
  }

  async available() {
    const request = this.pending;
    if (!request || this.abort.signal.aborted) return;
    this.pending = null;
    this.busy = true;
    try {
      const data = new FormData();
      data.append(
        "audio",
        new Blob(this.chunks, { type: this.recorder.mimeType }),
        "prefix",
      );
      data.append("candidate", String(request.candidate));
      const response = await fetch(this.url, {
        method: "POST",
        body: data,
        signal: this.abort.signal,
      });
      if (!response.ok) return;
      const result = await response.json();
      if (this.abort.signal.aborted || !result.text) return;
      if (request.candidate) {
        if (request.lastVoice !== this.lastVoice) return;
        this.receipt = result.receipt || "";
      }
      this.show(result.text);
    } catch {
      // A draft is optional. The full recording is still sent on finalization.
    } finally {
      this.busy = false;
    }
  }

  close() {
    this.abort.abort();
    this.show("");
  }
}
