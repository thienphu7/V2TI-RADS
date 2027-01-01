// Microphone capture for a dictation; link.js carries the audio (to the local backend only).
import { dictationUrl } from "../api.js";
import { DictationLink } from "./link.js";
import { MIC_HINT, getMic, micConstraints } from "./micPrefs.js";

const NO_AUDIO_MS = 10_000; // a headset may need seconds to start; longer means it gives nothing

const MIC_ERRORS = {
  NotAllowedError: "Trình duyệt chưa cho phép dùng micro.",
  SecurityError: "Trình duyệt chặn micro (cần mở qua localhost).",
  NotFoundError: "Không tìm thấy micro.",
  AbortError: "Không mở được micro.",
  NotReadableError: "Micro đang bị ứng dụng khác sử dụng.",
  OverconstrainedError: "Micro không hỗ trợ cấu hình yêu cầu.",
};

export class Dictation {
  constructor(reportId, handlers) {
    this.reportId = reportId;
    this.h = handlers; // onState, onPartial, onFinal, onReport, onCommand, onCommands, onError, onLevel, onPhase,
    // onLink(true | false): whether the server is reached; reading goes on without it
    // muted: stopped by the voice command "dừng ghi"; audio still flows so "tiếp tục ghi" is heard
    this.state = "off"; // off | starting | listening | muted | paused
  }

  async start() {
    if (this.state !== "off" || this.ending) return;
    this.setState("starting");
    // the choice is read when the stream opens; a chosen device that is gone is an error, the
    // browser is not allowed to fall back to another microphone
    const deviceId = getMic();
    let stream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({
        audio: micConstraints(deviceId, { channelCount: 1, echoCancellation: false, noiseSuppression: true, autoGainControl: true }),
      });
    } catch (err) {
      if (this.state === "off") return; // left the case while the browser was asking
      this.setState("off");
      const missing = deviceId && (err.name === "OverconstrainedError" || err.name === "NotFoundError");
      const msg = missing ? "Không thấy micro đã chọn." : MIC_ERRORS[err.name] || `Lỗi micro: ${err.message}`;
      const permission = err.name === "NotAllowedError" || err.name === "SecurityError";
      this.h.onError?.(permission ? msg : `${msg} ${MIC_HINT}`);
      return;
    }
    if (this.state === "off") { stream.getTracks().forEach((t) => t.stop()); return; }
    this.stream = stream;
    this.deviceId = deviceId;
    stream.getAudioTracks()[0]?.addEventListener("ended", () => {
      if (this.stream !== stream) return;
      this.h.onError?.(`Micro bị ngắt kết nối. Phần đã đọc vẫn được giữ. ${MIC_HINT}`);
      this.stop();
    });
    this.ctx = new AudioContext();
    try {
      await this.ctx.audioWorklet.addModule("/pcm-worklet.js");
    } catch (err) {
      if (this.state !== "off") { this.h.onError?.(`Lỗi micro: ${err.message}`); this.stop(); }
      return;
    }
    if (this.state === "off") return; // stop() already released the stream and the context
    const src = this.ctx.createMediaStreamSource(this.stream);
    this.node = new AudioWorkletNode(this.ctx, "pcm-downsampler");
    src.connect(this.node);
    const link = new DictationLink({
      url: (query) => dictationUrl(this.reportId, query),
      onMessage: (msg) => this.onMessage(msg),
      onLink: (is) => this.h.onLink?.(is === "open"),
      onFail: (why) => {
        this.h.onLink?.(true);
        const missing = why.seconds ? ` Khoảng ${why.seconds} giây lời đọc chưa gửi được, vui lòng đọc lại phần đó.` : "";
        this.h.onError?.(`${why.message ?? "Mất kết nối tới máy chủ nhận diện."}${missing}`);
        this.stop();
      },
    });
    this.link = link;
    this.hearing = false; // audio has arrived from the microphone
    this.greeted = false; // the server takes the dictation
    this.silent = setTimeout(() => {
      this.h.onError?.(`Micro không gửi âm thanh. ${MIC_HINT}`);
      this.stop();
    }, NO_AUDIO_MS);
    this.node.port.onmessage = (e) => {
      if (!this.hearing) {
        this.hearing = true;
        clearTimeout(this.silent);
        this.listen();
      }
      this.h.onLevel?.(e.data.level);
      if (this.state === "listening" || this.state === "muted") link.push(e.data.pcm);
    };
    link.open();
  }

  /** "listening" tells the physician to speak: only once both the microphone and the server are there. */
  listen() {
    if (this.state === "starting" && this.hearing && this.greeted) this.setState("listening");
  }

  onMessage(msg) {
    if (msg.type === "state") {
      // cloud mode: the pass is being sent whole after "stop" (then "fallback" if the local engine decodes it)
      if (msg.state === "transcribing" || msg.state === "fallback") this.h.onPhase?.(msg.state);
      else if (msg.state === "stopped") this.h.onPhase?.(null);
      else if (this.state === "starting") {
        this.h.onCommands?.(msg.commands || "off", msg.wake_word || "");
        this.greeted = true;
        this.listen();
      } else if (this.state === "listening" || this.state === "muted") this.setState(msg.state); // a voice command
    } else if (msg.type === "partial") this.h.onPartial?.(msg.text);
    else if (msg.type === "final") this.h.onFinal?.(msg.segment);
    else if (msg.type === "report") this.h.onReport?.(msg.report);
    else if (msg.type === "command") this.h.onCommand?.(msg);
    else if (msg.type === "error") this.h.onError?.(msg.message, msg.code);
  }

  pause() {
    if (this.state !== "listening") return;
    this.link.control("pause");
    this.setState("paused");
  }

  resume() {
    if (this.state !== "paused" && this.state !== "muted") return;
    this.link.control("resume");
    this.setState("listening");
  }

  /** Device choice this open stream was made with ("" = system default). */
  usesMic(id) {
    return this.state !== "off" && this.deviceId === id;
  }

  /** Nothing is being read and nothing read is still on its way to the server. */
  get idle() {
    return this.state === "off" && !this.ending;
  }

  /** Seconds of the reading that only this page holds. */
  get pending() {
    return this.link?.pending ?? 0;
  }

  /** The browser is back online: do not wait for the next try. */
  retry() {
    this.link?.retry();
  }

  /** Stop capturing; resolves once the server has stored the whole reading, however long the connection is
   *  away (link.js gives up after ten minutes and says so). */
  stop() {
    if (this.state !== "off") this.ending = this.end().finally(() => { this.ending = null; });
    return this.ending ?? Promise.resolve();
  }

  async end() {
    this.setState("off");
    clearTimeout(this.silent);
    this.stream?.getTracks().forEach((t) => t.stop());
    this.stream = null;
    if (this.node) this.node.port.onmessage = null;
    this.node = null;
    const ctx = this.ctx;
    this.ctx = null;
    await ctx?.close().catch(() => {});
    this.h.onLevel?.(0);
    await this.link?.finish();
    this.link = null;
    this.h.onPhase?.(null);
  }

  setState(s) {
    this.state = s;
    this.h.onState?.(s);
  }
}
