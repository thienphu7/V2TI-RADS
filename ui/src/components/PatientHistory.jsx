// Earlier ultrasound reports of the same patient (not the audit trail of the current case).
import { useEffect, useState } from "react";
import { api } from "../api.js";
import { navigate } from "../App.jsx";
import { fmtOrderTime, printStatus, toast } from "../util.js";
import { Drawer } from "./common.jsx";

export default function PatientHistory({ patient, currentId, onClose }) {
  const [studies, setStudies] = useState(null);
  useEffect(() => {
    api.patientReports(patient.id)
      .then((all) => setStudies(all.filter((s) => s.id !== currentId)))
      .catch((err) => toast(err.message));
  }, [patient.id, currentId]);

  return (
    <Drawer title={`Lịch sử siêu âm – ${patient.full_name}`} onClose={onClose}>
      {!studies && <div className="muted">Đang tải…</div>}
      {studies && !studies.length && <div className="muted">Bệnh nhân chưa có lần siêu âm nào khác.</div>}
      {studies?.map((s) => {
        const st = printStatus(s);
        return (
          <article className="study" key={s.id}>
            <div className="study-head">
              <b>{fmtOrderTime(s.ordered_at)}</b>
              <span className={`badge ${st.cls}`}>{st.label}</span>
              {s.nodule_count > 0 && <span className="muted small">{s.nodule_count} nốt · <span className="tr">{s.highest_tr}</span></span>}
            </div>
            <div className="muted small">{s.order_name} · {s.template_name}</div>
            <ul>{s.conclusion.map((line, i) => <li key={i}>{line}</li>)}</ul>
            <div className="study-actions">
              <button className="btn" onClick={() => navigate(`#/cases/${s.id}/preview/history`)}>Xem bản in</button>
            </div>
          </article>
        );
      })}
    </Drawer>
  );
}
