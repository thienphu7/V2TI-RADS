import { useEffect, useRef, useState } from "react";
import { Mic, Pause, Play, Square, RotateCcw, AudioLines, Check } from "lucide-react";
import type { Send, Snapshot } from "./types";

const labels: Record<string, string> = {
  idle: "Sẵn sàng ghi nhận",
  recording: "Đang ghi nhận lời đọc",
  paused: "Đã tạm dừng",
  stopped: "Đã kết thúc ghi âm",
  finished: "",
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
  const [realAudioLevels, setRealAudioLevels] = useState<number[]>([]);
  const [isRealAudio, setIsRealAudio] = useState(false);
  const audioContextRef = useRef<AudioContext | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const animFrameRef = useRef<number | null>(null);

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
  useEffect(() => {
    const isRecording = state.status === "recording" && !networkPaused;
    if (!isRecording) {
      if (animFrameRef.current) {
        cancelAnimationFrame(animFrameRef.current);
        animFrameRef.current = null;
      }
      if (streamRef.current) {
        streamRef.current.getTracks().forEach((track) => track.stop());
        streamRef.current = null;
      }
      if (audioContextRef.current && audioContextRef.current.state !== "closed") {
        void audioContextRef.current.close().catch(() => {});
        audioContextRef.current = null;
      }
      setIsRealAudio(false);
      return;
    }

    let active = true;
    const NUM_BARS = 48;

    async function initAudio() {
      try {
        if (!navigator.mediaDevices?.getUserMedia) return;
        const stream = await navigator.mediaDevices.getUserMedia({
          audio: {
            echoCancellation: true,
            noiseSuppression: true,
            autoGainControl: true,
          },
        });
        if (!active) {
          stream.getTracks().forEach((t) => t.stop());
          return;
        }
        streamRef.current = stream;

        const AudioCtx =
          window.AudioContext ||
          (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
        if (!AudioCtx) return;

        const ctx = new AudioCtx();
        audioContextRef.current = ctx;

        const source = ctx.createMediaStreamSource(stream);
        const analyser = ctx.createAnalyser();
        analyser.fftSize = 128;
        analyser.smoothingTimeConstant = 0.65;
        source.connect(analyser);

        const bufferLength = analyser.frequencyBinCount;
        const dataArray = new Uint8Array(bufferLength);

        setIsRealAudio(true);

        const renderFrame = () => {
          if (!active) return;
          analyser.getByteFrequencyData(dataArray);

          const levels: number[] = [];
          for (let i = 0; i < NUM_BARS; i++) {
            const binIndex = Math.min(
              bufferLength - 1,
              Math.floor((i / NUM_BARS) * 44)
            );
            const rawVal = dataArray[binIndex] || 0;
            const dist = Math.abs(i - (NUM_BARS - 1) / 2) / ((NUM_BARS - 1) / 2);
            const curve = Math.cos(dist * (Math.PI / 2.3));
            const basePct = (rawVal / 255) * 100 * curve;
            const finalHeight = Math.max(12, Math.min(100, Math.round(basePct * 1.35)));
            levels.push(finalHeight);
          }

          setRealAudioLevels(levels);
          animFrameRef.current = requestAnimationFrame(renderFrame);
        };

        animFrameRef.current = requestAnimationFrame(renderFrame);
      } catch {
        setIsRealAudio(false);
      }
    }

    void initAudio();

    return () => {
      active = false;
      if (animFrameRef.current) {
        cancelAnimationFrame(animFrameRef.current);
        animFrameRef.current = null;
      }
      if (streamRef.current) {
        streamRef.current.getTracks().forEach((t) => t.stop());
        streamRef.current = null;
      }
      if (audioContextRef.current && audioContextRef.current.state !== "closed") {
        void audioContextRef.current.close().catch(() => {});
        audioContextRef.current = null;
      }
    };
  }, [state.status, networkPaused]);

  async function control(status: string) {
    const next = await send({
      kind: "event",
      status,
      completed: state.completed,
    });
    if (next) setNetworkPaused(false);
  }

  useEffect(() => {
    const handleFootPedal = (e: KeyboardEvent) => {
      // F8: Universal foot pedal switch 1
      if (e.key === "F8") {
        e.preventDefault();
        if (state.status !== "finished" && !blocked) {
          void control(state.status === "recording" ? "paused" : "recording");
        }
      }
    };
    window.addEventListener("keydown", handleFootPedal);
    return () => window.removeEventListener("keydown", handleFootPedal);
  }, [state.status, blocked]);
  const recording = state.status === "recording" && !networkPaused;
  return (
    <section className="panel recorder" aria-labelledby="recorder-heading">
      <div className="section-heading">
        <div className="heading-icon">
          <AudioLines size={21} />
        </div>
        <h2 id="recorder-heading">Ghi nhận lời đọc</h2>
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
            className={`primary ${recording ? "recording" : ""} ${state.status === "finished" ? "finished" : ""}`}
            disabled={blocked || state.status === "finished"}
            onClick={() => void control(recording ? "paused" : "recording")}
          >
            {recording ? (
              <Pause size={19} />
            ) : state.status === "idle" ? (
              <Mic size={19} />
            ) : state.status === "finished" ? (
              <Check size={19} />
            ) : (
              <Play size={19} />
            )}
            {recording
              ? "Tạm dừng"
              : state.status === "idle"
                ? "Ghi âm"
                : state.status === "finished"
                  ? "Hoàn thành lời đọc"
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
      {["recording", "paused"].includes(state.status) && (
        <div
          className={`waveform ${recording ? "active" : "paused"} ${isRealAudio ? "realtime" : ""}`}
          role="img"
          aria-label={recording ? "Sóng âm đang ghi nhận" : "Sóng âm tạm dừng"}
        >
          {Array.from({ length: 48 }, (_, i) => {
            const realHeight =
              isRealAudio && realAudioLevels[i] !== undefined
                ? realAudioLevels[i]
                : undefined;
            const dist = Math.abs(i - 23.5) / 23.5;
            const curve = Math.cos(dist * (Math.PI / 2.2));
            const baseHeight = Math.max(16, Math.round(curve * (((i * 29) % 55) + 40)));
            const duration = (0.42 + ((i * 17) % 40) / 100).toFixed(2);
            const delay = (((i * 11) % 35) / -35).toFixed(2);
            return (
              <i
                key={i}
                style={
                  {
                    "--base-h": `${baseHeight}%`,
                    "--wave-dur": `${duration}s`,
                    height:
                      realHeight !== undefined
                        ? `${realHeight}%`
                        : recording
                          ? `${baseHeight}%`
                          : "14px",
                    animationDelay: `${delay}s`,
                    animationDuration: `${duration}s`,
                  } as React.CSSProperties
                }
              />
            );
          })}
        </div>
      )}
      {networkPaused ? (
        <div className="record-status" role="status">
          <span className="dot" /> Tạm dừng do mất kết nối · Bấm Tiếp tục để thử lại
        </div>
      ) : labels[state.status] ? (
        <div className="record-status" role="status">
          <span className={`dot ${recording ? "live" : ""}`} />
          {labels[state.status]}
        </div>
      ) : null}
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
