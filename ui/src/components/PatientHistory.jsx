// Earlier ultrasound reports of the same patient (not the audit trail of the current case).
// A click on a study opens its full report in a window; Esc or a click outside closes it.
import { useCallback, useEffect, useState } from "react";
import { api } from "../api.js";
import { navigate } from "../App.jsx";
import { radsOf, rowLevel } from "../rads/index.js";
import { fmtOrderTime, printStatus, toast } from "../util.js";
import { Drawer, Icon } from "./common.jsx";
import { useFocusTrap } from "./focusTrap.js";
import LoadFailed from "./LoadFailed.jsx";

/** One earlier report, read-only, laid out like the printed sheet. */
function StudyPopup({ id, onClose }) {
  const [report, setReport] = useState(null);
  const box = useFocusTrap();
  useEffect(() => {
    api.report(id).then(setReport).catch((err) => { toast(err.message); onClose(); });
  }, [id, onClose]);
  useEffect(() => {
    const key = (e) => { if (e.key === "Escape") { e.stopPropagation(); onClose(); } };
    document.addEventListener("keydown", key, true);
    return () => document.removeEventListener("keydown", key, true);
  }, [onClose]);
  const st = report && printStatus(report);
  return (
    <div className="st-pop-backdrop" onPointerDown={(e) => { if (e.target === e.currentTarget) onClose(); }}>
      <div className="st-pop" role="dialog" aria-modal="true" aria-label="Chi tiết lần khám" tabIndex={-1} ref={box}>
        <div className="st-pop-head">
          <div>
            <b>{report ? fmtOrderTime(report.order.ordered_at) : "Đang mở…"}</b>
            {report && <span className="muted small">{report.order.order_name}</span>}
          </div>
          {st && <span className={`badge ${st.cls}`}>{st.label}</span>}
          <button className="btn ghost icon-btn" onClick={onClose} aria-label="Đóng"><Icon name="close" /></button>
        </div>
        <div className="st-pop-body">
          {!report && <div className="muted">Đang tải báo cáo…</div>}
          {report?.report.sections.map((sec) => (
            <section key={sec.key} className="st-sec">
              <h4>{sec.title}:</h4>
              {sec.lines.map((l, i) => (
                <div key={i} className={`line i${l.indent}`}>{l.spans.map((s) => s.text).join("")}</div>
              ))}
            </section>
          ))}
          {report && (report.doctor_name || report.typist_name) && (
            <div className="st-signs muted small">
              {report.doctor_name && <span>Bác sĩ: {report.doctor_name}</span>}
              {report.typist_name && <span>Thư ký: {report.typist_name}</span>}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

export default function PatientHistory({ patient, currentId, onClose }) {
  const [studies, setStudies] = useState(null);
  const [failed, setFailed] = useState(null);
  const [attempt, setAttempt] = useState(0);
  const [open, setOpen] = useState(null);
  const closeStudy = useCallback(() => setOpen(null), []);
  useEffect(() => {
    setFailed(null);
    api.patientReports(patient.id)
      .then((all) => setStudies(all.filter((s) => s.id !== currentId)))
      .catch(setFailed);
  }, [patient.id, currentId, attempt]);

  return (
    <Drawer title={`Lịch sử khám – ${patient.full_name}`} onClose={onClose}>
      {failed && <LoadFailed error={failed} onRetry={() => setAttempt((n) => n + 1)} />}
      {!studies && !failed && <div className="muted">Đang tải…</div>}
      {studies && !studies.length && <div className="muted">Bệnh nhân chưa có lần khám nào khác.</div>}
      {studies?.map((s) => {
        const st = printStatus(s);
        return (
          <article className="study study-open" key={s.id} role="button" tabIndex={0} onClick={() => setOpen(s.id)}
            onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); setOpen(s.id); } }}
            title="Bấm để xem chi tiết">
            <div className="study-head">
              <b>{fmtOrderTime(s.ordered_at)}</b>
              <span className={`badge ${st.cls}`}>{st.label}</span>
              {s.category ? (
                // one category for the exam (with S), shown even without a nodule
                <span className="muted small">{s.nodule_count > 0 && `${s.nodule_count} nốt · `}
                  <span className="tr">{radsOf(rowLevel(s).system).name} {rowLevel(s).text}</span></span>
              ) : s.nodule_count > 0 && <span className="muted small">{s.nodule_count} nốt · <span className="tr">{s.highest_tr}</span></span>}
            </div>
            <div className="muted small">{s.order_name} · {s.template_name}</div>
            <ul>{s.conclusion.map((line, i) => <li key={i}>{line}</li>)}</ul>
            <div className="study-actions">
              <button className="btn" onClick={(e) => { e.stopPropagation(); navigate(`#/cases/${s.id}/preview/history`); }}>Xem bản in</button>
            </div>
          </article>
        );
      })}
      {open && <StudyPopup id={open} onClose={closeStudy} />}
    </Drawer>
  );
}
