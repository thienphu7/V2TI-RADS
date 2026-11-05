// Case list: open, create, filter, view history.
import { useEffect, useMemo, useState } from "react";
import { api } from "../api.js";
import { navigate } from "../App.jsx";
import { Icon, Modal, ThemeToggle } from "../components/common.jsx";
import PatientHistory from "../components/PatientHistory.jsx";
import { fmtDateTime, fmtOrderTime, printStatus, toast } from "../util.js";

export default function CaseList() {
  const [data, setData] = useState(null);
  const [query, setQuery] = useState("");
  const [filter, setFilter] = useState("all");
  const [history, setHistory] = useState(null);
  const [creating, setCreating] = useState(false);

  useEffect(() => {
    Promise.all([api.reports(), api.templates(), api.patients()])
      .then(([reports, templates, patients]) => setData({ reports, templates, patients }))
      .catch((err) => toast(err.message));
  }, []);

  const rows = useMemo(() => {
    if (!data) return [];
    const q = query.trim().toLowerCase();
    return data.reports.filter((r) => (filter === "all" || printStatus(r).cls === filter)
      && (!q || String(r.patient.pid).includes(q)));
  }, [data, query, filter]);

  return (
    <div className="page">
      <div className="page-head">
        <h1>Hồ sơ siêu âm tuyến giáp điện tử</h1>
        <ThemeToggle />
        <button className="btn primary" onClick={() => setCreating(true)} disabled={!data}>+ Tạo ca mới</button>
      </div>
      <div className="filters">
        <input type="search" placeholder="Tìm theo PID" aria-label="Tìm hồ sơ" value={query}
          onChange={(e) => setQuery(e.target.value)} />
        <div className="seg" role="group" aria-label="Lọc trạng thái">
          {[["all", "Tất cả"], ["unprinted", "Chưa in"], ["printed", "Đã in"]].map(([v, l]) => (
            <button key={v} aria-pressed={filter === v} onClick={() => setFilter(v)}>{l}</button>
          ))}
        </div>
        <span className="muted small">{data ? `${rows.length} hồ sơ` : ""}</span>
      </div>
      <table className="cases">
        <thead>
          <tr><th>PID</th><th>Ngày chỉ định</th><th>Tên chỉ định</th><th>Trạng thái</th><th>Cập nhật</th><th /></tr>
        </thead>
        <tbody>
          {!data && <tr><td colSpan={6} className="muted">Đang tải…</td></tr>}
          {data && !rows.length && <tr><td colSpan={6} className="muted">Không có hồ sơ phù hợp.</td></tr>}
          {rows.map((r) => {
            const st = printStatus(r);
            return (
              <tr key={r.id} onClick={() => navigate(`#/cases/${r.id}`)}>
                <td><span className="pid">{r.patient.pid}</span><CopyButton text={String(r.patient.pid)} /></td>
                <td data-label="Ngày chỉ định" className="nowrap">{fmtOrderTime(r.order.ordered_at)}</td>
                <td data-label="Tên chỉ định">{r.order.order_name}</td>
                <td><span className={`badge ${st.cls}`}>{st.label}</span></td>
                <td data-label="Cập nhật" className="muted small nowrap">{fmtDateTime(r.updated_at)}</td>
                <td onClick={(e) => e.stopPropagation()}>
                  <div className="case-actions">
                    <button className="btn" onClick={() => navigate(`#/cases/${r.id}`)}>Mở</button>
                    <button className="btn ghost" onClick={() => setHistory(r)}>Lịch sử khám</button>
                  </div>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
      {history && <PatientHistory patient={history.patient} currentId={history.id} onClose={() => setHistory(null)} />}
      {creating && <NewCaseDialog patients={data.patients} templates={data.templates} onDone={() => setCreating(false)} />}
    </div>
  );
}

function NewCaseDialog({ patients, templates, onDone }) {
  const now = new Date();
  const local = new Date(now.getTime() - now.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
  const [form, setForm] = useState({
    patient: patients[0]?.id, template: "nodule", diagnosis: "",
    order_name: "Siêu âm tuyến giáp và hạch vùng cổ", ordered_at: local, exam_type: "Ngoại trú",
  });
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value });

  async function close(value) {
    if (value !== "ok") return onDone();
    try {
      const r = await api.createReport({
        patient_id: form.patient,
        template_id: form.template,
        order: {
          ordered_at: new Date(form.ordered_at).toISOString(), exam_type: form.exam_type, service: "Siêu âm",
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

  return (
    <Modal title="Tạo ca siêu âm mới" onClose={close}
      footer={<><button className="btn" value="cancel">Hủy</button><button className="btn primary" value="ok">Tạo và mở</button></>}>
      <label className="field"><span>Bệnh nhân (dữ liệu giả lập)</span>
        <select value={form.patient} onChange={set("patient")}>
          {patients.map((p) => <option key={p.id} value={p.id}>{p.full_name} – PID {p.pid}</option>)}
        </select></label>
      <label className="field"><span>Mẫu báo cáo</span>
        <select value={form.template} onChange={set("template")}>
          {templates.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}
        </select></label>
      <label className="field"><span>Chẩn đoán lâm sàng (mục CHẨN ĐOÁN)</span>
        <input value={form.diagnosis} onChange={set("diagnosis")} placeholder="VD: Theo dõi bướu nhân tuyến giáp" /></label>
      <label className="field"><span>Tên chỉ định</span><input value={form.order_name} onChange={set("order_name")} /></label>
      <div className="grid2">
        <label className="field"><span>Ngày chỉ định</span>
          <input type="datetime-local" value={form.ordered_at} onChange={set("ordered_at")} /></label>
        <label className="field"><span>Loại khám</span><input value={form.exam_type} onChange={set("exam_type")} /></label>
      </div>
    </Modal>
  );
}

/** Copies a PID for pasting into other hospital systems. */
function CopyButton({ text }) {
  const [done, setDone] = useState(false);
  async function copy(e) {
    e.stopPropagation();
    try {
      await navigator.clipboard.writeText(text);
      setDone(true);
      setTimeout(() => setDone(false), 1400);
    } catch {
      toast("Trình duyệt không cho phép sao chép");
    }
  }
  return (
    <button className={`copy-btn ${done ? "done" : ""}`} onClick={copy} title={done ? "Đã sao chép" : "Sao chép PID"}
      aria-label={done ? "Đã sao chép" : `Sao chép PID ${text}`}>
      <Icon name={done ? "tick" : "copy"} size={15} />
    </button>
  );
}
