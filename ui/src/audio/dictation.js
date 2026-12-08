// Microphone capture and the dictation WebSocket (audio goes to the local backend only).
import { dictationUrl } from "../api.js";
import { MIC_HINT, getMic, micConstraints } from "./micPrefs.js";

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
    this.h = handlers; // onState, onPartial, onFinal, onReport, onCommand, onCommands, onError, onLevel
    // muted: stopped by the voice command "dừng ghi"; audio still flows so "tiếp tục ghi" is heard
    this.state = "off"; // off | starting | listening | muted | paused
  }

  async start() {
    if (this.state !== "off") return;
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
    const ws = new WebSocket(dictationUrl(this.reportId));
    this.ws = ws;
    ws.binaryType = "arraybuffer";
    // a closed session keeps delivering its last segments, but never drives a newer session
    ws.onmessage = (e) => this.onMessage(JSON.parse(e.data), this.ws === ws);
    ws.onclose = () => {
      this.stopped?.();
      if (this.ws === ws && this.state !== "off") this.stop();
    };
    ws.onerror = () => { if (this.ws === ws) this.h.onError?.("Mất kết nối tới máy chủ nhận diện."); };
    this.node.port.onmessage = (e) => {
      this.h.onLevel?.(e.data.level);
      if ((this.state === "listening" || this.state === "muted") && this.ws?.readyState === WebSocket.OPEN) this.ws.send(e.data.pcm);
    };
  }

  onMessage(msg, current = true) {
    if (msg.type === "state") {
      if (msg.state === "stopped") this.stopped?.();
      // cloud mode: the pass is being sent whole after "stop" (then "fallback" if the local engine decodes it)
      else if (msg.state === "transcribing" || msg.state === "fallback") { this.extendStop?.(); this.h.onPhase?.(msg.state); }
      else if (!current) return;
      else if (msg.state === "listening") { this.h.onCommands?.(msg.commands || "off", msg.wake_word || ""); this.setState("listening"); }
      else if (msg.state === "muted") this.setState("muted");
      else if (msg.state === "paused") this.setState("paused");
    } else if (msg.type === "partial") this.h.onPartial?.(msg.text);
    else if (msg.type === "final") this.h.onFinal?.(msg.segment);
    else if (msg.type === "report") this.h.onReport?.(msg.report);
    else if (msg.type === "command") this.h.onCommand?.(msg);
    else if (msg.type === "error") this.h.onError?.(msg.message, msg.code);
  }

  pause() {
    if (this.state !== "listening") return;
    this.ws?.send(JSON.stringify({ type: "pause" }));
    this.setState("paused");
  }

  resume() {
    if (this.state !== "paused" && this.state !== "muted") return;
    this.ws?.send(JSON.stringify({ type: "resume" }));
    this.setState("listening");
  }

  /** Device choice this open stream was made with ("" = system default). */
  usesMic(id) {
    return this.state !== "off" && this.deviceId === id;
  }

  /** Stop capturing; resolves once the server has decoded the last utterance (max 5 s, 90 s for a cloud pass). */
  async stop() {
    if (this.state === "off") return;
    this.setState("off");
    this.stream?.getTracks().forEach((t) => t.stop());
    this.stream = null;
    if (this.node) this.node.port.onmessage = null;
    this.node = null;
    const ctx = this.ctx;
    this.ctx = null;
    await ctx?.close().catch(() => {});
    this.h.onLevel?.(0);
    const ws = this.ws;
    this.ws = null;
    if (ws?.readyState !== WebSocket.OPEN) { ws?.close(); return; }
    await new Promise((resolve) => {
      let timer = setTimeout(resolve, 5000);
      this.extendStop = () => { clearTimeout(timer); timer = setTimeout(resolve, 90000); };
      this.stopped = () => { clearTimeout(timer); resolve(); };
      ws.send(JSON.stringify({ type: "stop" }));
    });
    this.stopped = null;
    this.extendStop = null;
    this.h.onPhase?.(null);
    ws.close();
  }

  setState(s) {
    this.state = s;
    this.h.onState?.(s);
  }
}
