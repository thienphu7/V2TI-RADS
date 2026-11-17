// Personal audio settings (Ctrl+Shift+M): which microphone dictation opens, a local level test,
// the tones that answer voice commands (on/off, volume) and the voice profile (enrollment
// reading, VoiceEnrollment.jsx). The level test stays in the browser: no recording, no
// transcript, no WebSocket, nothing sent anywhere.
import { useCallback, useEffect, useRef, useState } from "react";
import { getCuePrefs, playCue, setCuePrefs } from "../audio/cue.js";
import { DEFAULT_MIC, SETTINGS_SHORTCUT, getMic, listMics, micConstraints, micStored, setMic } from "../audio/micPrefs.js";
import { Icon, Modal } from "./common.jsx";
import { VoiceEnrollment } from "./VoiceEnrollment.jsx";

const TEST_ERRORS = {
  NotAllowedError: "Trình duyệt chưa cho phép dùng micro. Bấm biểu tượng ổ khóa cạnh địa chỉ trang để cho phép.",
  SecurityError: "Trình duyệt chặn micro (cần mở qua localhost).",
  NotFoundError: "Không thấy micro đã chọn. Hãy cắm lại hoặc chọn micro khác.",
  OverconstrainedError: "Không thấy micro đã chọn. Hãy cắm lại hoặc chọn micro khác.",
  NotReadableError: "Micro đang bị ứng dụng khác sử dụng.",
};

function AudioSettingsDialog({ busy, enroll, onClose }) {
  const [mic, setMicState] = useState(getMic);
  const [stored, setStored] = useState(micStored);
  const [devices, setDevices] = useState(null);
  const [test, setTest] = useState("off"); // off | asking | on
  const [testError, setTestError] = useState("");
  const [level, setLevel] = useState(0);
  const [cue, setCue] = useState(getCuePrefs);
  const [revealing, setRevealing] = useState(false);
  const run = useRef(null); // the live test: { stream, ctx, raf }; replaced to cancel a pending one

  const refresh = useCallback(() => {
    listMics().then(setDevices).catch(() => setDevices([]));
  }, []);

  const stopTest = useCallback(() => {
    const r = run.current;
    run.current = null;
    if (r) {
      cancelAnimationFrame(r.raf);
      r.stream?.getTracks().forEach((t) => t.stop());
      r.ctx?.close().catch(() => {});
    }
    setTest("off");
    setLevel(0);
  }, []);

  useEffect(() => {
    refresh();
    const md = navigator.mediaDevices;
    md?.addEventListener?.("devicechange", refresh);
    return () => {
      md?.removeEventListener?.("devicechange", refresh);
      stopTest();
    };
  }, [refresh, stopTest]);

  // a dictation session opened while testing would hold a second stream: give way to it
  useEffect(() => { if (busy) stopTest(); }, [busy, stopTest]);

  async function startTest() {
    stopTest();
    setTestError("");
    const r = {};
    run.current = r;
    setTest("asking");
    let stream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: micConstraints(mic) });
    } catch (err) {
      if (run.current !== r) return;
      run.current = null;
      setTest("off");
      setTestError(TEST_ERRORS[err.name] || `Lỗi micro: ${err.message}`);
      refresh();
      return;
    }
    // closed, stopped or switched device while the browser was asking
    if (run.current !== r) { stream.getTracks().forEach((t) => t.stop()); return; }
    r.stream = stream;
    r.ctx = new AudioContext();
    const analyser = r.ctx.createAnalyser();
    analyser.fftSize = 1024;
    r.ctx.createMediaStreamSource(stream).connect(analyser);
    const buf = new Float32Array(analyser.fftSize);
    const tick = () => {
      if (run.current !== r) return;
      analyser.getFloatTimeDomainData(buf);
      let sum = 0;
      for (const v of buf) sum += v * v;
      setLevel(Math.min(1, Math.sqrt(sum / buf.length) * 6));
      r.raf = requestAnimationFrame(tick);
    };
    stream.getAudioTracks()[0]?.addEventListener("ended", () => {
      if (run.current !== r) return;
      stopTest();
      setTestError("Micro bị ngắt kết nối.");
    });
    setTest("on");
    tick();
    refresh(); // names appear once permission is granted
  }

  // a one-off permission request so the list shows real names; the stream is closed at once
  async function revealNames() {
    setTestError("");
    setRevealing(true);
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      stream.getTracks().forEach((t) => t.stop());
    } catch (err) {
      setTestError(TEST_ERRORS[err.name] || `Lỗi micro: ${err.message}`);
    } finally {
      setRevealing(false);
      refresh();
    }
  }

  function choose(id) {
    stopTest();
    setTestError("");
    setMic(id);
    setMicState(id);
    setStored(micStored());
  }

  function changeCue(change) {
    setCuePrefs(change);
    setCue(getCuePrefs());
  }

  const list = devices || [];
  const known = mic === DEFAULT_MIC || list.some((d) => d.deviceId === mic);
  const current = list.find((d) => d.deviceId === mic);
  const unnamed = devices !== null && (list.length === 0 || list.some((d) => !d.label));

  return (
    <Modal title="Cài đặt âm thanh" onClose={onClose}
      footer={<button className="btn primary" value="close">Đóng</button>}>
      <label className="field"><span>Micro</span>
        <div className="aud-select">
          <select value={mic} onChange={(e) => choose(e.target.value)} autoFocus
            title={current?.label || (mic === DEFAULT_MIC ? "Mặc định của hệ thống" : undefined)}>
            <option value={DEFAULT_MIC}>Mặc định của hệ thống</option>
            {!known && <option value={mic}>Micro đã chọn (hiện không thấy)</option>}
            {list.map((d, i) => <option key={d.deviceId} value={d.deviceId}>{d.label || `Micro ${i + 1}`}</option>)}
          </select>
        </div>
      </label>
      {!known && <div className="rem warning"><i />Micro đã chọn chưa được kết nối. Cắm lại thiết bị hoặc chọn micro khác.</div>}
      {unnamed && (
        <div className="aud-hint aud-allow">
          <span>Trình duyệt chỉ hiện tên micro sau khi được cấp quyền.</span>
          <button type="button" className="btn ghost" onClick={revealNames} disabled={busy || test !== "off" || revealing}>
            {revealing ? "Đang hỏi quyền…" : "Hiện tên micro"}
          </button>
        </div>
      )}
      {!stored && <div className="aud-hint">Trình duyệt không cho lưu lựa chọn; micro này chỉ được dùng đến khi tải lại trang.</div>}
      <div className="aud-test">
        {test === "off"
          ? <button type="button" className="btn" onClick={startTest} disabled={busy}>Thử micro</button>
          : <button type="button" className="btn" onClick={stopTest}>Dừng thử</button>}
        <div className="aud-meter" role="meter" aria-label="Mức tín hiệu micro" aria-valuemin={0} aria-valuemax={100}
          aria-valuenow={Math.round(level * 100)}><i style={{ width: `${Math.round(level * 100)}%` }} /></div>
      </div>
      {busy && <div className="aud-hint">Đang có phiên đọc mở, chưa thử micro được. Micro chọn ở đây sẽ dùng cho lần đọc tiếp theo.</div>}
      {test === "asking" && <div className="aud-hint">Trình duyệt đang hỏi quyền dùng micro…</div>}
      {test === "on" && <div className="aud-hint">Nói thử: thanh tín hiệu chạy là micro đang nhận tiếng. Âm thanh thử không được ghi hay gửi đi.</div>}
      {testError && <div className="rem error"><i />{testError}</div>}
      <div className="aud-cue">
        <label className="aud-cue-on">
          <input type="checkbox" checked={cue.on} onChange={(e) => changeCue({ on: e.target.checked })} />
          Tiếng báo khi nhận lệnh giọng nói
        </label>
        <div className="aud-test">
          <input type="range" min={5} max={100} step={5} value={Math.round(cue.volume * 100)} disabled={!cue.on}
            aria-label="Âm lượng tiếng báo" title={`Âm lượng ${Math.round(cue.volume * 100)}%`}
            onChange={(e) => changeCue({ volume: Number(e.target.value) / 100 })} />
          <button type="button" className="btn" onClick={() => playCue("ok")} disabled={!cue.on}>Nghe thử</button>
        </div>
        {!cue.on && <div className="aud-hint">Đã tắt tiếng báo. Lệnh vẫn được thông báo bằng chữ trên màn hình.</div>}
      </div>
      <VoiceEnrollment busy={busy || test !== "off"} startNow={enroll} />
    </Modal>
  );
}

/** Toolbar button that opens the audio settings; the shortcut is the second way in. */
export function AudioSettingsButton({ onOpen }) {
  const label = `Cài đặt âm thanh (${SETTINGS_SHORTCUT.label})`;
  return (
    <button type="button" className="btn ghost icon-btn" onClick={onOpen} title={label} aria-label={label}>
      <Icon name="mic" />
    </button>
  );
}

/**
 * The audio settings dialog and the function that opens it (toolbar button or Ctrl+Shift+M).
 * Esc or "Đóng" closes it and returns focus where it was.
 */
export function useAudioSettings(busy = false) {
  const [open, setOpen] = useState(false);
  const [enroll, setEnroll] = useState(false); // open straight on the enrollment reading
  const back = useRef(null);
  const show = useCallback((startEnrollment = false) => {
    if (document.querySelector("dialog[open]")) return; // another dialog is in charge
    back.current = document.activeElement;
    setEnroll(startEnrollment === true);
    setOpen(true);
  }, []);
  useEffect(() => {
    const onKey = (e) => {
      if (!SETTINGS_SHORTCUT.match(e)) return;
      e.preventDefault();
      show(false);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [show]);
  const close = useCallback(() => {
    setOpen(false);
    const el = back.current;
    back.current = null;
    requestAnimationFrame(() => { if (el?.isConnected) el.focus?.(); });
  }, []);
  return {
    dialog: open ? <AudioSettingsDialog busy={busy} enroll={enroll} onClose={close} /> : null,
    open: show,
  };
}
