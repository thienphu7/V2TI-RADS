// New case: the physician types the patient's PID and the record comes from the patient
// directory (ADR 0008); nothing personal is typed here. Where the directory allows it (local
// source, V2R_PATIENT_REGISTRATION), an unknown PID can be registered on the spot. The RADS box lists every
// system; only the live ones (a form ready on the server, GET /forms; TI-RADS when that fails) can be picked.
// The case is opened with the system's form and one of that form's templates.
import { useEffect, useRef, useState } from "react";
import { api } from "../api.js";
import { navigate } from "../App.jsx";
import { Modal } from "./common.jsx";
import { DEFAULT_RADS, formOf, liveSystems, radsOf, switchSystem, systemToMoveTo, templatesOf } from "../rads/index.js";
import { age, fmtDate, genderLabel, toast } from "../util.js";

const PID_RE = /^\d{1,12}$/;
const today = () => new Date().toISOString().slice(0, 10);

/** `initialRads`: the system to start on (the one the case list shows), else TI-RADS.
 *  `systems`: live systems the caller already has from GET /forms (liveSystems); asked here when absent. */
export default function NewCaseDialog({ templates, onDone, initialRads = null, systems: known = null }) {
  const now = new Date();
  const local = new Date(now.getTime() - now.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
  const [form, setForm] = useState(() => {
    const base = {
      rads: DEFAULT_RADS, template: radsOf(DEFAULT_RADS).defaultTemplate, diagnosis: "",
      order_name: radsOf(DEFAULT_RADS).order, ordered_at: local, exam_type: "Ngoại trú",
    };
    return initialRads ? switchSystem(base, initialRads, templates) : base;
  });
  // null until GET /forms answers; meanwhile only TI-RADS can be used, but the chosen system is kept
  const [answered, setAnswered] = useState(known);
  const systems = answered ?? liveSystems(null);
  const [directory, setDirectory] = useState(null);
  const [suggestions, setSuggestions] = useState([]);
  const [pid, setPid] = useState("");
  // idle | looking | found | missing | invalid | error
  const [lookup, setLookup] = useState({ state: "idle" });
  const [studies, setStudies] = useState(null);
  const [newPatient, setNewPatient] = useState(null);
  const seq = useRef(0);
  const last = useRef("");
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value });
  const patient = lookup.state === "found" ? lookup.patient : null;
  const system = systems.find((s) => s.id === form.rads) ?? radsOf(form.rads);
  const live = system.live;
  const ownTemplates = templatesOf(templates, system);
  // the template sent is always one of this system's (the default "nodule" is TI-RADS)
  const templateId = ownTemplates.some((t) => t.id === form.template) ? form.template : ownTemplates[0]?.id;

  // which systems the server is ready for; without an answer only TI-RADS
  useEffect(() => {
    if (known) return;
    api.forms().then((forms) => setAnswered(liveSystems(forms))).catch(() => setAnswered(liveSystems(null)));
  }, [known]);

  // the chosen system is no longer offered: move to the first one that is
  useEffect(() => {
    const next = systemToMoveTo(form.rads, answered);
    if (next) setForm((f) => switchSystem(f, next, templates));
  }, [answered, form.rads, templates]);

  useEffect(() => {
    api.patientDirectory().then((d) => {
      setDirectory(d);
      if (d.can_list) api.patients().then(setSuggestions).catch(() => {});
    }).catch(() => setDirectory({ source: "unknown", can_list: false, can_register: false }));
  }, []);

  async function find(value) {
    const text = value.trim();
    // the debounce and leaving the field both ask; look each PID up once (each lookup is logged)
    if (text === last.current) return;
    last.current = text;
    setNewPatient(null);
    setStudies(null);
    if (!text) return setLookup({ state: "idle" });
    if (!PID_RE.test(text)) return setLookup({ state: "invalid" });
    const mine = ++seq.current;
    setLookup({ state: "looking" });
    try {
      const p = await api.lookupPatient(Number(text));
      if (mine !== seq.current) return;
      setLookup({ state: "found", patient: p });
      api.patientReports(p.id).then((r) => mine === seq.current && setStudies(r.length)).catch(() => {});
    } catch (err) {
      if (mine !== seq.current) return;
      setLookup({ state: err.status === 404 ? "missing" : "error", message: err.message });
    }
  }

  // look the PID up shortly after typing stops, or at once on Enter / leaving the field
  useEffect(() => {
    const t = setTimeout(() => find(pid), 450);
    return () => clearTimeout(t);
  }, [pid]);

  async function register() {
    try {
      const p = await api.registerPatient({ pid: Number(pid.trim()), ...newPatient });
      setNewPatient(null);
      setLookup({ state: "found", patient: p });
      setStudies(0);
      toast(`Đã đăng ký bệnh nhân PID ${p.pid}`);
    } catch (err) {
      toast(err.status === 422 ? "Thông tin bệnh nhân chưa hợp lệ" : `Không đăng ký được: ${err.message}`);
    }
  }

  async function close(value) {
    if (value !== "ok" || !patient) return onDone();
    try {
      const r = await api.createReport({
        patient_id: patient.id,
        form_id: formOf(system, ownTemplates.find((t) => t.id === templateId)),
        template_id: templateId,
        order: {
          ordered_at: new Date(form.ordered_at).toISOString(), exam_type: form.exam_type, service: system.modality,
          order_name: form.order_name, rpid: `RP${Date.now().toString().slice(-8)}`,
          clinical_diagnosis: form.diagnosis,
        },
      });
      navigate(`#/cases/${r.id}`);
    } catch (err) {
      toast(`Không tạo được ca: ${err.message}`);
      onDone();
    }
  }

  const canRegister = directory?.can_register && lookup.state === "missing";
  const validNew = newPatient && newPatient.full_name.trim().length >= 2 && newPatient.gender
    && newPatient.date_of_birth && newPatient.date_of_birth <= today();

  return (
    <Modal title="Tạo ca mới" onClose={close}
      footer={<>
        <button className="btn" value="cancel">Hủy</button>
        <button className="btn primary" value="ok" disabled={!patient || !live || !templateId}>Tạo và mở</button>
      </>}>
      <label className="field"><span>PID bệnh nhân</span>
        <input value={pid} inputMode="numeric" autoFocus autoComplete="off" list="nc-pids"
          placeholder="Nhập PID, VD: 24010501" aria-describedby="nc-patient"
          onChange={(e) => setPid(e.target.value)} onBlur={() => find(pid)}
          // Enter would submit the dialog with its first button (Hủy): look the PID up instead
          onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); find(pid); } }} />
        {suggestions.length > 0 && (
          <datalist id="nc-pids">
            {suggestions.map((p) => <option key={p.id} value={String(p.pid)}>{p.full_name}</option>)}
          </datalist>
        )}
      </label>

      <div id="nc-patient" className="nc-patient" aria-live="polite">
        {lookup.state === "looking" && <span className="muted">Đang tìm bệnh nhân…</span>}
        {lookup.state === "invalid" && <span className="nc-warn">PID chỉ gồm chữ số (tối đa 12 số).</span>}
        {lookup.state === "error" && <span className="nc-warn">Không tra cứu được: {lookup.message}</span>}
        {lookup.state === "missing" && (
          <span className="nc-warn">
            Không tìm thấy bệnh nhân có PID này.
            {canRegister && !newPatient && (
              <button type="button" className="btn ghost nc-reg"
                onClick={() => setNewPatient({ full_name: "", gender: "", date_of_birth: "" })}>
                Đăng ký bệnh nhân mới
              </button>
            )}
          </span>
        )}
        {patient && (
          <dl className="nc-card">
            <div><dt>Họ tên</dt><dd><b>{patient.full_name}</b></dd></div>
            <div><dt>Giới tính</dt><dd>{genderLabel(patient.gender)}</dd></div>
            <div><dt>Ngày sinh</dt><dd>{fmtDate(patient.date_of_birth)} ({age(patient.date_of_birth)} tuổi)</dd></div>
            <div><dt>Lần khám trước</dt><dd>{studies === null ? "…" : studies === 0 ? "Chưa có" : `${studies} lần`}</dd></div>
          </dl>
        )}
      </div>

      {newPatient && (
        <fieldset className="nc-new">
          <legend>Bệnh nhân mới – PID {pid.trim()}</legend>
          <label className="field"><span>Họ và tên</span>
            <input value={newPatient.full_name} maxLength={120}
              onChange={(e) => setNewPatient({ ...newPatient, full_name: e.target.value })} /></label>
          <div className="grid2">
            <label className="field"><span>Giới tính</span>
              <select value={newPatient.gender} onChange={(e) => setNewPatient({ ...newPatient, gender: e.target.value })}>
                <option value="">Chọn…</option><option value="female">Nữ</option><option value="male">Nam</option>
              </select></label>
            <label className="field"><span>Ngày sinh</span>
              <input type="date" min="1900-01-01" max={today()} value={newPatient.date_of_birth}
                onChange={(e) => setNewPatient({ ...newPatient, date_of_birth: e.target.value })} /></label>
          </div>
          <div className="nc-new-actions">
            <button type="button" className="btn" onClick={() => setNewPatient(null)}>Bỏ</button>
            <button type="button" className="btn primary" disabled={!validNew} onClick={register}>Lưu bệnh nhân</button>
          </div>
        </fieldset>
      )}

      <label className="field"><span>Hệ RADS</span>
        <select value={form.rads} onChange={(e) => setForm(switchSystem(form, e.target.value, templates))}>
          {systems.map((s) => (
            <option key={s.id} value={s.id} disabled={!s.live}>
              {s.name} – {s.modality} {s.exam.toLowerCase()}{s.live ? "" : " (đang phát triển)"}
            </option>
          ))}
        </select></label>
      <label className="field"><span>Mẫu báo cáo</span>
        <select value={templateId ?? ""} onChange={set("template")}>
          {ownTemplates.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}
        </select></label>
      <label className="field"><span>Chẩn đoán lâm sàng (mục CHẨN ĐOÁN)</span>
        <input value={form.diagnosis} onChange={set("diagnosis")} placeholder={system.diagnosis} /></label>
      <label className="field"><span>Tên chỉ định</span><input value={form.order_name} onChange={set("order_name")} /></label>
      <div className="grid2">
        <label className="field"><span>Ngày chỉ định</span>
          <input type="datetime-local" value={form.ordered_at} onChange={set("ordered_at")} /></label>
        <label className="field"><span>Loại khám</span><input value={form.exam_type} onChange={set("exam_type")} /></label>
      </div>
    </Modal>
  );
}
