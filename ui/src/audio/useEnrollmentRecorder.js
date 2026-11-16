// Microphone recording for the enrollment reading: 16 kHz PCM16 kept in memory, a level meter,
// a seconds counter and a stop at the limit. Nothing is sent or stored here.
import { useCallback, useEffect, useRef, useState } from "react";
import { getMic, micConstraints } from "./micPrefs.js";

function concat(chunks) {
  const out = new Uint8Array(chunks.reduce((n, c) => n + c.byteLength, 0));
  let at = 0;
  for (const c of chunks) {
    out.set(new Uint8Array(c), at);
    at += c.byteLength;
  }
  return out.buffer;
}

/**
 * `start(limitSeconds)` opens the microphone (throws its error, e.g. NotAllowedError) and calls
 * `onLimit` once the limit is reached; `stop()` returns the recording (ArrayBuffer) or null;
 * `cancel()` drops it. Unmounting cancels a recording.
 */
export function useEnrollmentRecorder(onLimit) {
  const [level, setLevel] = useState(0);
  const [seconds, setSeconds] = useState(0);
  const rec = useRef(null); // { stream, ctx, node, chunks, timer }
  const limitRef = useRef(onLimit);
  limitRef.current = onLimit;

  const release = useCallback(() => {
    const r = rec.current;
    rec.current = null;
    if (!r) return null;
    clearInterval(r.timer);
    if (r.node) r.node.port.onmessage = null;
    r.stream?.getTracks().forEach((t) => t.stop());
    r.ctx?.close().catch(() => {});
    setLevel(0);
    return r;
  }, []);

  useEffect(() => release, [release]); // closing the dialog stops a recording, nothing is sent

  const start = useCallback(async (limitSeconds) => {
    const r = { chunks: [] };
    rec.current = r;
    try {
      r.stream = await navigator.mediaDevices.getUserMedia({
        audio: micConstraints(getMic(), { channelCount: 1, echoCancellation: false, noiseSuppression: true, autoGainControl: true }),
      });
      if (rec.current !== r) { r.stream.getTracks().forEach((t) => t.stop()); return false; }
      r.ctx = new AudioContext();
      await r.ctx.audioWorklet.addModule("/pcm-worklet.js");
      if (rec.current !== r) { release(); return false; }
      r.node = new AudioWorkletNode(r.ctx, "pcm-downsampler");
      r.ctx.createMediaStreamSource(r.stream).connect(r.node);
      r.node.port.onmessage = (e) => { r.chunks.push(e.data.pcm); setLevel(Math.min(1, e.data.level * 6)); };
    } catch (err) {
      if (rec.current === r) release();
      throw err;
    }
    const started = Date.now();
    setSeconds(0);
    r.timer = setInterval(() => {
      const s = Math.floor((Date.now() - started) / 1000);
      setSeconds(s);
      if (s >= limitSeconds) limitRef.current?.();
    }, 250);
    return true;
  }, [release]);

  const stop = useCallback(() => {
    const r = release();
    return r ? concat(r.chunks) : null;
  }, [release]);

  const isRecording = useCallback(() => rec.current !== null, []);

  return { level, seconds, start, stop, cancel: release, isRecording };
}
