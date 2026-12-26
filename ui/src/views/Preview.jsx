// A4 print preview built from the same report sections as the editor (no app UI inside).
import { useEffect, useState } from "react";
import { api } from "../api.js";
import { navigate } from "../App.jsx";
import { useDeployment } from "../deployment.js";
import LoadFailed from "../components/LoadFailed.jsx";
import RadsChip from "../components/RadsChip.jsx";
import { fmtDate, fmtOrderTime, genderLabel, toast } from "../util.js";
import { contactLine } from "../report/header.js";

export default function Preview({ id, fromHistory }) {
  const [data, setData] = useState(null);
  const [failed, setFailed] = useState(null);
  const [attempt, setAttempt] = useState(0);
  const [logoOk, setLogoOk] = useState(true);
  const { demo } = useDeployment();

  // scale the A4 sheet down on narrow screens (print is unaffected)
  useEffect(() => {
    const fit = () => document.documentElement.style.setProperty(
      "--sheet-zoom", String(Math.min(1, (window.innerWidth - 24) / 794)));
    fit();
    window.addEventListener("resize", fit);
    return () => window.removeEventListener("resize", fit);
  }, []);

  useEffect(() => {
    setFailed(null);
    Promise.all([api.report(id), api.reportHeader()])
      .then(([report, header]) => setData({ report, header }))
      .catch(setFailed);
  }, [id, attempt]);

  if (failed) {
    return (
      <LoadFailed error={failed} onRetry={() => setAttempt((n) => n + 1)}>
        <button className="btn" onClick={() => navigate("#/cases")}>Danh sách ca</button>
      </LoadFailed>
    );
  }
  if (!data) return <div className="page muted">Đang dựng bản in…</div>;
  const { report: r, header } = data;
  const draft = r.status !== "finalized";
  const done = r.finalized_at ? new Date(r.finalized_at) : null;

  /** The report changed since this sheet was drawn: draw it again and say so. */
  async function showChanged(err) {
    if (err.code !== "REPORT_CHANGED") return false;
    toast("Báo cáo vừa được thay đổi ở nơi khác. Hãy xem lại bản mới.", { ms: 6000 });
    await api.report(id).then((report) => setData({ report, header })).catch(setFailed);
    return true;
  }

  async function backToEdit() {
    try {
      if (!draft) await api.reopen(id, r.version);
      navigate(`#/cases/${id}`);
    } catch (err) {
      if (!(await showChanged(err))) toast(err.message);
    }
  }

  async function print() {
    try {
      setData({ report: await api.markPrinted(id, r.version), header });
    } catch (err) {
      if (await showChanged(err)) return; // the sheet on screen is not the report any more
      toast(err.message);
    }
    window.print();
  }

  return (
    <>
      <div className="pv-bar">
        {fromHistory ? <button className="btn" onClick={() => history.back()}>← Quay lại</button> : (
          <>
            <button className="btn" onClick={() => navigate("#/cases")}>Danh sách ca</button>
            <button className="btn" onClick={backToEdit}>Quay lại chỉnh sửa</button>
          </>
        )}
        <button className="btn primary" onClick={print} disabled={draft}
          title={draft ? "Cần hoàn tất báo cáo trước khi in" : ""}>{r.printed_at ? "In lại" : "In báo cáo"}</button>
        {/* which system and version the sheet below was scored with; not printed */}
        <span className="center"><RadsChip report={r} withVersion /></span>
        {draft && <span className="muted small center">Bản nháp – chưa hoàn tất</span>}
      </div>
      <div className="pv-wrap">
        <article className={demo ? "sheet demo" : "sheet"}>
          <div className="sheet-head">
            <div className="logo">
              {logoOk ? <img src={header.logo} alt="Logo bệnh viện" onError={() => setLogoOk(false)} />
                : <div className="ph">LOGO</div>}
            </div>
            <div className="hosp">
              <div className="h1">{header.hospital}</div>
              <div className="h2">{header.department}</div>
              <div className="h3">Địa chỉ: {header.address}</div>
              {contactLine(header) && <div className="h3">{contactLine(header)}</div>}
            </div>
          </div>
          <h2>KẾT QUẢ CHẨN ĐOÁN{draft ? " (BẢN NHÁP)" : ""}</h2>
          <div className="pv-info">
            <div className="row"><span><b>PID:</b> {r.patient.pid}</span></div>
            <div className="row"><span><b>Bệnh nhân:</b> {r.patient.full_name.toUpperCase()}</span></div>
            <div className="row"><span><b>Giới tính:</b> {genderLabel(r.patient.gender)}</span>
              <span><b>Ngày sinh:</b> {fmtDate(r.patient.date_of_birth)}</span></div>
            <div className="row"><span><b>Ngày chỉ định:</b> {fmtOrderTime(r.order.ordered_at)}</span></div>
            <div className="row"><span><b>Loại khám:</b> {r.order.exam_type}</span></div>
            <div className="row"><span><b>Dịch vụ:</b> {r.order.service}</span></div>
            <div className="row"><span><b>Tên chỉ định:</b> {r.order.order_name}</span>
              <span><b>Ngày hoàn thành chỉ định:</b> {done ? fmtOrderTime(r.finalized_at) : "—"}</span>
              <span><b>RPID:</b> {r.order.rpid}</span></div>
          </div>
          {r.report.sections.map((s) => (
            <div className="pv-sec" key={s.key}>
              <h4>{s.title}:</h4>
              {s.lines.map((l, i) => (
                <div key={i} className={`line i${l.indent}`}>{l.spans.map((sp) => sp.text).join("")}</div>
              ))}
            </div>
          ))}
          <div className="signs">
            <div className="date">{done ? `Ngày ${done.getDate()} tháng ${done.getMonth() + 1} năm ${done.getFullYear()}` : "Ngày … tháng … năm …"}</div>
            <div><div className="who">{header.typist_title || "THƯ KÝ"}</div><div className="space" /><div>{r.typist_name}</div></div>
            <div><div className="who">{header.signer_title || "BÁC SĨ"}</div><div className="space" /><div>{r.doctor_name}</div></div>
          </div>
        </article>
      </div>
    </>
  );
}
