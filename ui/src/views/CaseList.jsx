// Case list: find a case by PID, copy the PID, see order date/name and where each case stands.
import { useEffect, useMemo, useRef, useState } from "react";
import { api } from "../api.js";
import { navigate } from "../App.jsx";
import { Icon, Logo, Modal, ThemeToggle } from "../components/common.jsx";
import { AudioSettingsButton, useAudioSettings } from "../components/AudioSettings.jsx";
import PatientHistory from "../components/PatientHistory.jsx";
import PidChip from "../components/PidChip.jsx";
import { fmtDate, toast, workflowStatus } from "../util.js";

const FILTERS = [["all", "Tất cả"], ["draft", "Đang soạn"], ["ready", "Chờ in"], ["printed", "Đã in"]];

export default function CaseList() {
  const [data, setData] = useState(null);
  const [query, setQuery] = useState("");
  const [filter, setFilter] = useState("all");
  const [history, setHistory] = useState(null);
  const [creating, setCreating] = useState(false);
  const searchRef = useRef(null);

  useEffect(() => {
    Promise.all([api.reports(), api.templates(), api.patients()])
      .then(([reports, templates, patients]) => setData({ reports, templates, patients }))
      .catch((err) => toast(err.message));
  }, []);

  // "/" jumps to the search box from anywhere on the page
  useEffect(() => {
    const onKey = (e) => {
      if (e.key === "/" && !/^(INPUT|TEXTAREA|SELECT)$/.test(document.activeElement?.tagName)) {
        e.preventDefault();
        searchRef.current?.focus();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const counts = useMemo(() => {
    const c = { all: 0, draft: 0, ready: 0, printed: 0 };
    for (const r of data?.reports ?? []) { c.all += 1; c[workflowStatus(r).cls] += 1; }
    return c;
  }, [data]);

  // studies per patient, to offer "Lịch sử" only when there is something to show
  const visits = useMemo(() => {
    const m = {};
    for (const r of data?.reports ?? []) m[r.patient.id] = (m[r.patient.id] ?? 0) + 1;
    return m;
  }, [data]);

  const groups = useMemo(() => {
    if (!data) return [];
    const q = query.replace(/\D/g, "");
    const rows = data.reports
      .filter((r) => filter === "all" || workflowStatus(r).cls === filter)
      .filter((r) => !q || String(r.patient.pid).includes(q))
      .sort((a, b) => String(b.order.ordered_at).localeCompare(String(a.order.ordered_at)));
    const today = new Date().toDateString();
    const isToday = (r) => new Date(r.order.ordered_at).toDateString() === today;
    return [["Hôm nay", rows.filter(isToday)], ["Trước đó", rows.filter((r) => !isToday(r))]]
      .filter(([, list]) => list.length);
  }, [data, query, filter]);

  const audioSettings = useAudioSettings();
  const shown = groups.reduce((n, [, list]) => n + list.length, 0);
  const open = (r) => navigate(`#/cases/${r.id}`);
  const onSearchKey = (e) => {
    if (e.key === "Enter" && groups[0]?.[1][0]) open(groups[0][1][0]);
    if (e.key === "Escape") setQuery("");
  };

  return (
    <div className="page cl">
      {audioSettings.dialog}
      <nav className="topnav">
        <a className="brand" href="#/">
          <Logo />
          <span>Voice2TI-RADS</span>
        </a>
        <span className="spacer" />
        <AudioSettingsButton onOpen={audioSettings.open} />
        <ThemeToggle />
        <button className="cl-new" onClick={() => setCreating(true)} disabled={!data}>+ Tạo ca mới</button>
      </nav>

      <div className="cl-head">
        <h1>Hồ sơ siêu âm tuyến giáp</h1>
        {!data && <p className="muted">Đang tải danh sách…</p>}
      </div>

      <div className="cl-toolbar">
        <label className="cl-search">
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"
            strokeLinecap="round" aria-hidden="true"><circle cx="11" cy="11" r="7" /><path d="m20 20-3.5-3.5" /></svg>
          <input ref={searchRef} type="search" placeholder="Tìm theo PID" aria-label="Tìm theo PID" inputMode="numeric"
            value={query} onChange={(e) => setQuery(e.target.value)} onKeyDown={onSearchKey} />
          <kbd title="Nhấn / để tìm nhanh">/</kbd>
        </label>
        <div className="cl-tabs" role="group" aria-label="Lọc theo trạng thái">
          {FILTERS.map(([v, l]) => (
            <button key={v} aria-pressed={filter === v} onClick={() => setFilter(v)}>
              {l}<span className="cl-count">{counts[v]}</span>
            </button>
          ))}
        </div>
      </div>

      {!data && <div className="cl-empty">Đang tải…</div>}
      {data && !shown && (
        <div className="cl-empty">
          Không có hồ sơ phù hợp.
          {(query || filter !== "all") && (
            <button className="link" onClick={() => { setQuery(""); setFilter("all"); }}>Xóa bộ lọc</button>
          )}
        </div>
      )}

      {shown > 0 && (
        <div className="cl-cols" aria-hidden="true">
          <span className="cl-cols-main"><span>PID</span><span>Ngày chỉ định</span><span>Tên chỉ định</span><span>Trạng thái</span></span>
          <span className="cl-cols-side">Lịch sử khám</span>
        </div>
      )}
      {groups.map(([title, list]) => (
        <section key={title} className="cl-group">
          <h2>{title} <span>{list.length} ca</span></h2>
          <ul className="cl-list">
            {list.map((r) => (
              <CaseRow key={r.id} r={r} visits={visits[r.patient.id] ?? 1}
                onOpen={() => open(r)} onHistory={() => setHistory(r)} />
            ))}
          </ul>
        </section>
      ))}

      {history && <PatientHistory patient={history.patient} currentId={history.id} onClose={() => setHistory(null)} />}
      {creating && <NewCaseDialog patients={data.patients} templates={data.templates} onDone={() => setCreating(false)} />}
    </div>
  );
}

/** One case: PID (copyable), order date, order name, where it stands. */
function CaseRow({ r, visits, onOpen, onHistory }) {
  const p = r.patient;
  const st = workflowStatus(r);
  const others = visits - 1;
  const ordered = new Date(r.order.ordered_at);
  const hm = `${String(ordered.getHours()).padStart(2, "0")}:${String(ordered.getMinutes()).padStart(2, "0")}`;
  return (
    <li className={`cl-row s-${st.cls}`}>
      {/* the open button's ::after covers the whole card, so a click anywhere opens the case;
          the PID chip and history link sit above it and keep their own action */}
      <button className="cl-open" onClick={onOpen}><span className="sr-only">Mở hồ sơ PID {p.pid}</span></button>
      <div className="cl-main">
        <span className="cl-who"><PidChip pid={p.pid} label={false} /></span>
        <span className="cl-date"><b>{fmtDate(r.order.ordered_at)}</b> <span>{hm}</span></span>
        <span className="cl-order" title={r.order.order_name}>{r.order.order_name}</span>
        <span className="cl-when"><span className={`cl-status ${st.cls}`}>{st.label}</span></span>
      </div>
      <span className="cl-side">
        {others > 0 ? (
          <button className="cl-hist" onClick={onHistory} title="Các lần siêu âm khác của bệnh nhân">
            <Icon name="history" size={15} />{others} lần khác
          </button>
        ) : <span className="cl-hist-none">Chưa có</span>}
      </span>
    </li>
  );
}

export function NewCaseDialog({ patients, templates, onDone }) {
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
