// Microphone capture and the dictation WebSocket (audio goes to the local backend only).
import { dictationUrl } from "../api.js";

const MIC_ERRORS = {
  NotAllowedError: "Trình duyệt chưa cho phép dùng micro.",
  SecurityError: "Trình duyệt chặn micro (cần mở qua localhost).",
  NotFoundError: "Không tìm thấy micro.",
  NotReadableError: "Micro đang bị ứng dụng khác sử dụng.",
  OverconstrainedError: "Micro không hỗ trợ cấu hình yêu cầu.",
};

export class Dictation {
  constructor(reportId, handlers) {
    this.reportId = reportId;
    this.h = handlers; // onState, onPartial, onFinal, onReport, onError, onLevel
    this.state = "off"; // off | starting | listening | paused
  }

  async start() {
    if (this.state !== "off") return;
    this.setState("starting");
    try {
      this.stream = await navigator.mediaDevices.getUserMedia({
        audio: { channelCount: 1, echoCancellation: false, noiseSuppression: true, autoGainControl: true },
      });
    } catch (err) {
      this.setState("off");
      this.h.onError?.(MIC_ERRORS[err.name] || `Lỗi micro: ${err.message}`);
      return;
    }
    this.stream.getAudioTracks()[0]?.addEventListener("ended", () => {
      this.h.onError?.("Micro bị ngắt kết nối.");
      this.stop();
    });
    this.ctx = new AudioContext();
    await this.ctx.audioWorklet.addModule("/pcm-worklet.js");
    const src = this.ctx.createMediaStreamSource(this.stream);
    this.node = new AudioWorkletNode(this.ctx, "pcm-downsampler");
    src.connect(this.node);
    this.ws = new WebSocket(dictationUrl(this.reportId));
    this.ws.binaryType = "arraybuffer";
    this.ws.onmessage = (e) => this.onMessage(JSON.parse(e.data));
    this.ws.onclose = () => {
      this.stopped?.();
      if (this.state !== "off") this.stop();
    };
    this.ws.onerror = () => this.h.onError?.("Mất kết nối tới máy chủ nhận diện.");
    this.node.port.onmessage = (e) => {
      this.h.onLevel?.(e.data.level);
      if (this.state === "listening" && this.ws?.readyState === WebSocket.OPEN) this.ws.send(e.data.pcm);
    };
  }

  onMessage(msg) {
    if (msg.type === "state") {
      if (msg.state === "listening") this.setState("listening");
      else if (msg.state === "paused") this.setState("paused");
      else if (msg.state === "stopped") this.stopped?.();
    } else if (msg.type === "partial") this.h.onPartial?.(msg.text);
    else if (msg.type === "final") this.h.onFinal?.(msg.segment);
    else if (msg.type === "report") this.h.onReport?.(msg.report);
    else if (msg.type === "error") this.h.onError?.(msg.message, msg.code);
  }

  pause() {
    if (this.state !== "listening") return;
    this.ws?.send(JSON.stringify({ type: "pause" }));
    this.setState("paused");
  }

  resume() {
    if (this.state !== "paused") return;
    this.ws?.send(JSON.stringify({ type: "resume" }));
    this.setState("listening");
  }

  /** Stop capturing; resolves once the server has decoded the last utterance (max 5 s). */
  async stop() {
    if (this.state === "off") return;
    this.setState("off");
    this.stream?.getTracks().forEach((t) => t.stop());
    await this.ctx?.close().catch(() => {});
    this.h.onLevel?.(0);
    const ws = this.ws;
    if (ws?.readyState !== WebSocket.OPEN) return;
    await new Promise((resolve) => {
      const timer = setTimeout(resolve, 5000);
      this.stopped = () => { clearTimeout(timer); resolve(); };
      ws.send(JSON.stringify({ type: "stop" }));
    });
    this.stopped = null;
    ws.close();
  }

  setState(s) {
    this.state = s;
    this.h.onState?.(s);
  }
}
