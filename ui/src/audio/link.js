// The connection of one dictation, separate from the microphone: it may drop and come back, or the
// server may restart, while the physician reads on. Audio stays in this page's memory until the
// server reports it as stored; after a drop it is sent again from the position the server asks for
// (protocol: backend/app/api/v1/asr.py), so no word is lost and none is stored twice.

const BYTES_PER_S = 32000;
const RETRY_MS = [250, 500, 1000, 2000, 4000, 5000];
const SILENT_MS = 10_000; // the server answers every 2 s of audio
const FINAL_MS = 15_000; // for the last sentence
const PASS_MS = 100_000; // for a whole pass at the ASR API
const GIVE_UP_MS = 600_000;

export class DictationLink {
  /** `url(query)`; `onLink("open" | "lost")`; `onFail({ code, message, seconds })`: over for good,
   *  with this many seconds of audio not stored. */
  constructor({ url, onMessage, onLink, onFail, WebSocket = globalThis.WebSocket }) {
    Object.assign(this, { url, onMessage, onLink, onFail, WebSocket });
    this.session = globalThis.crypto.randomUUID();
    this.items = []; // in order: { at, end, data } for audio, { at, end: at, type } for controls
    this.total = 0; // bytes recorded
    this.stored = 0; // bytes the server has dealt with
    this.muted = false; // whether the server's side was muted at `stored`
    this.ready = false; // connected, and the server said where to start
    this.opened = false; // was ever ready
    this.over = false;
    this.tries = 0;
    this.waitingSince = null; // when the server first owed an answer
    this.patience = SILENT_MS;
  }

  /** Seconds of audio that only this page holds: closing it now would lose them. */
  get pending() {
    return this.over || this.ready ? 0 : (this.total - this.stored) / BYTES_PER_S;
  }

  open() {
    this.clock = setInterval(() => this.check(), 1000);
    this.connect();
  }

  push(data) {
    this.add({ at: this.total, end: this.total + data.byteLength, data });
  }

  /** "pause" | "resume", at this place in the audio. */
  control(type) {
    this.add({ at: this.total, end: this.total, type });
  }

  /** End the dictation; resolves when the server has stored it all, or when it is given up. */
  finish() {
    if (this.over) return Promise.resolve();
    this.finished ??= new Promise((resolve) => { this.resolve = resolve; });
    if (!this.opened) { this.end(); return this.finished; } // left before the first word
    if (!this.finishBy) {
      this.finishBy = Date.now() + GIVE_UP_MS;
      this.patience = FINAL_MS;
      this.control("stop");
    }
    return this.finished;
  }

  /** Try now, e.g. when the browser is back online. */
  retry() {
    if (this.over || this.ws || !this.timer) return;
    clearTimeout(this.timer);
    this.connect();
  }

  add(item) {
    if (this.over) return;
    this.items.push(item);
    this.total = item.end;
    if (this.ready) this.send(item);
  }

  send(item, from = 0) {
    if (item.data) this.ws.send(item.at < from ? item.data.slice(from - item.at) : item.data);
    else this.ws.send(JSON.stringify({ type: item.type }));
    if (item.data || item.type === "stop") this.waitingSince ??= Date.now();
  }

  connect() {
    this.timer = null;
    const ws = new this.WebSocket(this.url({
      session: this.session, offset: this.stored, captured: this.total, muted: this.muted,
    }));
    ws.binaryType = "arraybuffer";
    this.ws = ws;
    this.refusal = null;
    this.waitingSince = Date.now();
    ws.onmessage = (e) => { if (this.ws === ws) this.heard(JSON.parse(e.data)); };
    ws.onclose = () => { if (this.ws === ws) this.dropped(); };
  }

  heard(msg) {
    this.waitingSince = this.finishBy || !this.ready ? Date.now() : null;
    if (msg.type === "error" && !this.ready) { this.refusal = msg; return; } // the server closes now
    if (msg.stored !== undefined) {
      if (msg.type === "state" && msg.state !== "stopped") this.muted = msg.state === "muted";
      this.settle(msg.stored);
    }
    if (msg.type !== "state") { this.onMessage(msg); return; }
    if (msg.state === "transcribing" || msg.state === "fallback") {
      this.patience = PASS_MS;
      this.onMessage(msg);
    } else if (msg.state === "stopped") {
      this.onMessage(msg);
      this.end();
    } else if (!this.ready && msg.state === "listening") this.greeted(msg);
    // the rest only confirms what the physician pressed, maybe a while ago
    else if (msg.stored !== undefined) this.onMessage(msg);
  }

  greeted(msg) {
    const first = !this.opened;
    const from = msg.received ?? 0;
    this.ready = true;
    this.opened = true;
    this.tries = 0;
    this.lostAt = null;
    this.waitingSince = null;
    this.patience = this.finishBy ? FINAL_MS : SILENT_MS;
    this.onLink("open");
    if (first) this.onMessage(msg);
    this.settle(from);
    for (const item of this.items) this.send(item, from);
  }

  /** Let go of what the server has dealt with. A control exactly there may still be needed. */
  settle(stored) {
    if (stored <= this.stored) return;
    this.stored = stored;
    let n = 0;
    for (const item of this.items) {
      if (item.data ? item.end > stored : item.at >= stored) break;
      if (item.type === "resume") this.muted = false;
      n += 1;
    }
    this.items.splice(0, n);
  }

  check() {
    const now = Date.now();
    if (this.ws && this.waitingSince !== null && now - this.waitingSince > this.patience) {
      // a dead network does not close the socket for minutes: leave it
      const { ws } = this;
      this.dropped();
      ws.close();
    }
    if ((this.lostAt && now - this.lostAt > GIVE_UP_MS) || (this.finishBy && now > this.finishBy)) this.fail({});
  }

  dropped() {
    const { refusal } = this;
    this.ws = null;
    if (this.over) return;
    if (this.ready || (this.opened && !this.lostAt)) {
      this.lostAt = Date.now();
      this.onLink("lost");
    }
    this.ready = false;
    if (!this.opened || (refusal && refusal.code !== "MODEL_NOT_READY")) {
      this.fail(refusal ? { code: refusal.code, message: refusal.message } : {});
      return;
    }
    this.timer = setTimeout(() => this.connect(), RETRY_MS[Math.min(this.tries, RETRY_MS.length - 1)]);
    this.tries += 1;
  }

  fail(why) {
    if (this.over) return;
    const seconds = Math.round((this.total - this.stored) / BYTES_PER_S);
    this.end();
    this.onFail({ ...why, seconds });
  }

  end() {
    this.over = true;
    this.items = [];
    clearInterval(this.clock);
    clearTimeout(this.timer);
    const { ws } = this;
    this.ws = null;
    ws?.close();
    this.resolve?.();
  }
}
