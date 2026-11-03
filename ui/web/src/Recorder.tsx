import { useEffect, useRef, useState } from "react";
import { Mic, Pause, Play, Square, RotateCcw, AudioLines } from "lucide-react";
import type { Send, Snapshot } from "./types";

const labels: Record<string, string> = {
  idle: "Sẵn sàng ghi nhận",
  recording: "Đang ghi nhận lời đọc",
  paused: "Đã tạm dừng",
  stopped: "Đã kết thúc ghi âm",
  finished: "Đã ghi nhận toàn bộ lời đọc",
  error: "Ghi âm đang gián đoạn",
};

export default function Recorder({
  state,
  send,
  blocked,
}: {
  state: Snapshot;
  send: Send;
  blocked: boolean;
}) {
  const [progress, setProgress] = useState(0);
  const [elapsed, setElapsed] = useState(0);
  const [networkPaused, setNetworkPaused] = useState(false);
  const progressRef = useRef(0);
  const pending = useRef(false);
  const transcript = useRef<HTMLDivElement>(null);
  const latest = useRef(state);
  latest.current = state;
  const blockedRef = useRef(blocked);
  blockedRef.current = blocked;
  const sendRef = useRef(send);
  sendRef.current = send;
  const duration = state.scenario === "A" ? 4500 : 3000;
  const sample = state.samples[state.completed.length];
  const partial =
    sample && state.status === "recording"
      ? sample.text.slice(0, Math.floor(sample.text.length * progress))
      : "";
  useEffect(() => {
    if (state.status !== "recording" || networkPaused) return;
    let previous = performance.now();
    const timer = window.setInterval(() => {
      const now = performance.now(),
        delta = Math.min(now - previous, 250);
      previous = now;
      if (
        pending.current ||
        blockedRef.current ||
        latest.current.status !== "recording"
      )
        return;
      setElapsed((n) => n + delta);
      progressRef.current = Math.min(1, progressRef.current + delta / duration);
      setProgress(progressRef.current);
      if (progressRef.current >= 1) {
        const live = latest.current,
          nextSample = live.samples[live.completed.length];
        if (!nextSample) return;
        pending.current = true;
        const completed = [...live.completed, nextSample.id];
        const status =
          completed.length === live.samples.length ? "finished" : "recording";
        void sendRef
          .current({ kind: "event", status, completed })
          .then((result) => {
            pending.current = false;
            if (result) {
              progressRef.current = 0;
              setProgress(0);
            } else setNetworkPaused(true);
          });
      }
    }, 80);
    return () => clearInterval(timer);
  }, [state.status, duration, networkPaused]);
  useEffect(() => {
    const box = transcript.current;
    if (box && typeof box.scrollTo === "function")
      box.scrollTo({
        top: box.scrollHeight,
        behavior:
          typeof matchMedia === "function" &&
          matchMedia("(prefers-reduced-motion: reduce)").matches
            ? "instant"
            : "smooth",
      });
  }, [partial, state.transcript]);
  async function control(status: string) {
    const next = await send({
      kind: "event",
      status,
      completed: state.completed,
    });
    if (next) setNetworkPaused(false);
  }
  const recording = state.status === "recording" && !networkPaused;
  return (
    <section className="panel recorder" aria-labelledby="recorder-heading">
      <div className="section-heading">
        <div className="heading-icon">
          <AudioLines size={21} />
        </div>
        <h2 id="recorder-heading">Ghi nhận lời đọc</h2>
        <span className="pill subtle">Mô phỏng</span>
      </div>
      <div className="record-controls">
        {state.status === "error" ? (
          <button
            className="primary"
            disabled={blocked}
            onClick={() => void send({ kind: "retry" })}
          >
            <RotateCcw size={19} /> Thử lại
          </button>
        ) : (
          <button
            className={`primary ${recording ? "recording" : ""}`}
            disabled={blocked || state.status === "finished"}
            onClick={() => void control(recording ? "paused" : "recording")}
          >
            {recording ? (
              <Pause size={19} />
            ) : state.status === "idle" ? (
              <Mic size={19} />
            ) : (
              <Play size={19} />
            )}
            {recording
              ? "Tạm dừng"
              : state.status === "idle"
                ? "Ghi âm"
                : state.status === "finished"
                  ? "Đã ghi nhận"
                  : "Tiếp tục"}
          </button>
        )}
        <button
          disabled={blocked || !["recording", "paused"].includes(state.status)}
          onClick={() => void control("stopped")}
        >
          <Square size={16} /> Kết thúc
        </button>
        <span className="timer">
          {String(Math.floor(elapsed / 60000)).padStart(2, "0")}:
          {String(Math.floor(elapsed / 1000) % 60).padStart(2, "0")}
        </span>
      </div>
      {recording && (
        <div className="waveform" role="img" aria-label="Sóng âm mô phỏng">
          {Array.from({ length: 52 }, (_, i) => (
            <i
              key={i}
              style={{
                height: `${14 + ((i * 37) % 57)}%`,
                animationDelay: `${(i % 9) * -0.13}s`,
              }}
            />
          ))}
        </div>
      )}
      <div className="record-status" role="status">
        <span className={`dot ${recording ? "live" : ""}`} />
        {networkPaused
          ? "Tạm dừng do mất kết nối · Bấm Tiếp tục để thử lại"
          : labels[state.status]}
      </div>
      <div className="transcript-heading">
        <h3>Lời đọc đang ghi nhận</h3>
        <span>
          {state.completed.length}/{state.samples.length} đoạn
        </span>
      </div>
      <div
        ref={transcript}
        className="transcript"
        tabIndex={0}
        aria-label="Lời đọc đang ghi nhận"
      >
        {state.transcript || partial ? (
          <>
            {state.transcript}
            {partial && (
              <span className="partial">
                {state.transcript ? "\n" : ""}
                {partial}
                <span className="caret" />
              </span>
            )}
          </>
        ) : (
          <span className="empty-text">
            Bấm Ghi âm để bắt đầu ghi nhận lời đọc.
          </span>
        )}
      </div>
      {state.error && (
        <div className="alert error" role="alert">
          {state.error}
        </div>
      )}
      {state.scenario === "D" && state.notice && (
        <div className="alert warning">{state.notice}</div>
      )}
    </section>
  );
}
