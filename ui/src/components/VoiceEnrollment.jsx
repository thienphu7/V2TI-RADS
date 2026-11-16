// Enrollment reading inside the audio settings: the physician reads the script once (~60 s), the
// local backend decodes it with the engine already loaded, and every proposed variant is saved
// at once (owner decision 2026-11-15: no confirmation, no timer; each can be removed later).
// The recording stays in memory and goes to the local backend only; it is never stored.
import { useCallback, useEffect, useState } from "react";
import { api } from "../api.js";
import { saveProposals as saveInto } from "../audio/saveProposals.js";
import { useEnrollmentRecorder } from "../audio/useEnrollmentRecorder.js";
import { PROFILE_NAME, onProfileChange, ownProfileId, setProfileId, syncProfile, voiceConsented } from "../audio/voiceProfile.js";
import { EnrollmentResult, LearnedList, phraseLabels } from "./EnrollmentResult.jsx";

const MARGIN_SECONDS = 5; // stop a little before the backend limit (script.max_seconds)
const MIN_SECONDS = 5;

/** One nodule as physicians dictate it: one line per breath. */
function readingLine(line) {
  const chunks = line.chunks?.length ? line.chunks : [line.text];
  return chunks.map((c, j) => <span key={j} className="enr-chunk">{c[0].toUpperCase() + c.slice(1)}</span>);
}

function micError(err) {
  return err.name === "NotAllowedError" ? "Trình duyệt chưa cho phép dùng micro." : `Không mở được micro: ${err.message}`;
}

const NO_CONSENT = "Bạn chưa đồng ý cho hệ thống dùng giọng nói của mình để cá nhân hoá, nên chưa đọc mẫu được.";

function analysisError(err) {
  if (err.code === "VOICE_CONSENT_REQUIRED") return NO_CONSENT;
  if (err.code === "ENROLLMENT_SCRIPT_CHANGED") return "Đoạn đọc mẫu vừa được cập nhật. Hãy đọc lại đoạn mới.";
  if (err.code === "MODEL_NOT_READY") return "Bộ nhận diện giọng nói chưa sẵn sàng. Thử lại sau ít phút.";
  return err.message || "Không phân tích được bản đọc.";
}

export function VoiceEnrollment({ busy, startNow = false }) {
  const [script, setScript] = useState(null);
  const [profile, setProfile] = useState(null);
  const [step, setStep] = useState("idle"); // idle | ready | asking | recording | analysing | result
  const [result, setResult] = useState(null); // { learnable, heard, total, learned: [variant], failed: [proposal] }
  const [error, setError] = useState("");
  // the reading is the physician's own voice: it needs their consent (ADR 0009)
  const [consented, setConsented] = useState(voiceConsented);
  const recorder = useEnrollmentRecorder(() => finish());

  const loadProfile = useCallback(async () => {
    const id = ownProfileId();
    if (!id) { setProfile(null); return; }
    try {
      setProfile(await api.voiceProfile(id));
    } catch (err) {
      if (err.code === "VOICE_PROFILE_NOT_FOUND") setProfileId("");
      setProfile(null);
    }
  }, []);

  useEffect(() => {
    api.enrollmentScript().then(setScript).catch(() => setError("Không tải được đoạn đọc mẫu."));
    const off = onProfileChange(() => setConsented(voiceConsented()));
    syncProfile().then(loadProfile);
    return off;
  }, [loadProfile]);

  const { cancel: cancelRecording, isRecording } = recorder;
  useEffect(() => { if (busy && isRecording()) { cancelRecording(); setStep("ready"); } }, [busy, cancelRecording, isRecording]);
  useEffect(() => { if (startNow && !busy && consented) setStep("ready"); }, [startNow, busy, consented]);

  const labels = phraseLabels(script);

  async function startRecording() {
    setError("");
    setStep("asking");
    try {
      if (await recorder.start((script?.max_seconds ?? 120) - MARGIN_SECONDS)) setStep("recording");
    } catch (err) {
      setStep("ready");
      setError(micError(err));
    }
  }

  async function finish() {
    const audio = recorder.stop();
    if (!audio) return;
    if (audio.byteLength < MIN_SECONDS * 32000) {
      setStep("ready");
      setError("Bản thu quá ngắn. Hãy đọc hết đoạn mẫu rồi bấm “Xong”.");
      return;
    }
    setStep("analysing");
    try {
      const analysis = await api.analyseEnrollment(script.version, audio);
      const proposed = analysis.learnable ? analysis.phrases.filter((p) => p.status === "proposed") : [];
      const { learned, failed } = await saveProposals(proposed);
      setResult({ learnable: analysis.learnable, heard: analysis.heard_count, total: analysis.total, learned, failed });
      setStep("result");
    } catch (err) {
      setStep("ready");
      if (err.code === "ENROLLMENT_SCRIPT_CHANGED") api.enrollmentScript().then(setScript).catch(() => {});
      if (err.code === "VOICE_CONSENT_REQUIRED") { setStep("idle"); syncProfile(); } // withdrawn meanwhile
      setError(analysisError(err));
    }
  }

  async function saveProposals(proposed) {
    const saved = await saveInto(proposed, { api, getProfileId: ownProfileId, setProfileId, profileName: PROFILE_NAME });
    if (saved.profile) setProfile(saved.profile);
    return saved;
  }

  async function saveAgain() {
    const { learned, failed } = await saveProposals(result.failed);
    setResult((r) => r && { ...r, learned: [...r.learned, ...learned], failed });
  }

  async function remove(variant) {
    const id = ownProfileId();
    if (!id) return;
    try {
      setProfile(await api.removeVoiceVariant(id, variant.id));
      setResult((r) => r && { ...r, learned: r.learned.filter((v) => v.id !== variant.id) });
    } catch (err) {
      setError(err.message);
      loadProfile();
    }
  }

  function cancel() {
    recorder.cancel();
    setStep("idle");
    setError("");
  }

  const variants = profile?.variants || [];

  return (
    <section className="enr">
      <h3>Hồ sơ giọng</h3>
      {step === "idle" && (
        <>
          {variants.length
            ? <><div className="aud-hint">Hệ thống đã học {variants.length} cách nghe riêng của bạn. Thấy dòng nào sai thì bấm “Bỏ”.</div><LearnedList variants={variants} labels={labels} onRemove={remove} /></>
            : consented && <div className="aud-hint">Đọc một đoạn mẫu khoảng 60 giây để hệ thống quen giọng của bạn. Có thể bỏ qua: không đọc thì hệ thống vẫn chạy như bình thường.</div>}
          {consented ? (
            <button type="button" className="btn" onClick={() => setStep("ready")} disabled={busy || !script}>
              {profile ? "Đọc mẫu lại" : "Đọc mẫu"}
            </button>
          ) : (
            // what was learned can still be seen and removed; nothing new is read or used
            <div className="aud-hint">{NO_CONSENT} {variants.length > 0 && "Các mục đã học hiện không được dùng khi đọc. "}
              <a href="#/privacy">Xem và đổi lựa chọn</a></div>
          )}
          {busy && consented && <div className="aud-hint">Đang có phiên đọc mở; dừng đọc để đọc mẫu.</div>}
        </>
      )}
      {["ready", "asking", "recording"].includes(step) && script && (
        <>
          <div className="aud-hint">Đọc như khi đọc kết quả: mỗi số là một nốt, mỗi dòng đọc một hơi.</div>
          <ol className="enr-script">{script.lines.map((l, i) => <li key={i}>{readingLine(l)}</li>)}</ol>
          <div className="aud-test">
            {step === "recording"
              ? <button type="button" className="btn primary" onClick={finish}>Xong ({recorder.seconds} giây)</button>
              : <button type="button" className="btn primary" onClick={startRecording} disabled={step === "asking" || busy}>Bắt đầu ghi</button>}
            <div className="aud-meter" aria-hidden="true"><i style={{ width: `${Math.round(recorder.level * 100)}%` }} /></div>
            <button type="button" className="btn ghost" onClick={cancel}>Huỷ</button>
          </div>
          {step === "recording" && <div className="aud-hint">Đang ghi. Âm thanh chỉ gửi về máy chủ trên máy này để nhận diện, không được lưu lại.</div>}
        </>
      )}
      {step === "analysing" && <div className="aud-hint">Đang nhận diện và so với đoạn mẫu…</div>}
      {step === "result" && result && (
        <EnrollmentResult
          result={result}
          labels={labels}
          onRemove={remove}
          onSaveAgain={saveAgain}
          onReadAgain={() => { setResult(null); setStep("ready"); }}
          onDone={() => { setResult(null); setStep("idle"); }}
        />
      )}
      {error && <div className="rem error"><i />{error}</div>}
    </section>
  );
}
