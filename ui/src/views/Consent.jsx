// Consent to processing the physician's voice recordings. Shown on its own right after sign-up
// (and again whenever the notice changes), and at #/privacy to review or withdraw later.
// Rules the layout follows (Law 91/2025/QH15 Art. 9, Decree 356/2025/ND-CP Art. 6): one decision
// per purpose, nothing pre-selected, both answers equally prominent, the notice says the data is
// sensitive, and declining never blocks the app.
import { useEffect, useState } from "react";
import { api } from "../api.js";
import { navigate } from "../App.jsx";
import { consentDecided, signOut } from "../auth.js";
import { Icon, Logo, Spinner, ThemeToggle } from "../components/common.jsx";
import { fmtDateTime, toast } from "../util.js";
import "./auth.css";

const STATUS = {
  pending: "Chưa quyết định",
  granted: "Đã đồng ý",
  declined: "Không đồng ý",
  withdrawn: "Đã rút lại sự đồng ý",
};
const OPTIONS = [["granted", "Đồng ý"], ["declined", "Không đồng ý"]];

export default function Consent({ user, gate = false }) {
  const [view, setView] = useState(null);
  const [choice, setChoice] = useState({});
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  function show(next) {
    setView(next);
    // a purpose decided on this notice starts on its current answer; an undecided one on nothing
    setChoice(Object.fromEntries(
      Object.entries(next.status).filter(([, s]) => s !== "pending").map(([id, s]) => [id, s === "granted" ? "granted" : "declined"]),
    ));
  }

  useEffect(() => {
    api.voiceConsent().then(show).catch((err) => setError(`Không tải được nội dung: ${err.message}`));
  }, []);

  if (!view) {
    return <div className="au au-splash">{error ? <p className="au-error" role="alert">{error}</p> : <Spinner size={22} />}</div>;
  }

  const { notice, status, history } = view;
  const purposes = notice.purposes;
  const title = Object.fromEntries(purposes.map((p) => [p.id, p.title]));
  const complete = purposes.every((p) => choice[p.id]);
  const current = (id) => (status[id] === "granted" ? "granted" : status[id] === "pending" ? "" : "declined");
  const changed = purposes.some((p) => choice[p.id] !== current(p.id));
  const withdrawing = purposes.some((p) => status[p.id] === "granted" && choice[p.id] === "declined");
  const decidedAt = (id) => history.find((h) => h.purpose === id && h.notice_sha256 === notice.sha256)?.at;

  async function submit(e) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      show(await api.decideVoiceConsent({ notice_sha256: notice.sha256, decisions: choice }));
      consentDecided();
      toast("Đã ghi nhận lựa chọn của anh/chị");
      if (gate && location.hash.match(/^#\/(login|signup)?$/)) navigate("#/cases");
    } catch (err) {
      if (err.code === "CONSENT_NOTICE_OUTDATED") {
        setError("Nội dung thông báo vừa được cập nhật. Vui lòng đọc lại rồi chọn.");
        api.voiceConsent().then(show).catch(() => {});
      } else setError(`Chưa ghi nhận được: ${err.message}`);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="au">
      <nav className="au-nav">
        <a className="brand" href="#/"><Logo /><span>Voice2TI-RADS</span></a>
        <span className="au-who"><Icon name="user" size={16} /> {user.full_name}</span>
        <ThemeToggle />
        {gate
          ? <button className="btn ghost" onClick={signOut}>Đăng xuất</button>
          : <button className="btn" onClick={() => navigate("#/cases")}>Về danh sách ca</button>}
      </nav>

      <main className="au-card wide">
        {gate && <p className="au-step">Bước 2/2 · Quyền riêng tư</p>}
        <h1>{notice.title}</h1>
        <p>{notice.intro}</p>
        <p className="co-sensitive"><Icon name="lock" size={18} /><span>{notice.sensitive_notice}</span></p>

        <dl className="co-terms">
          {notice.sections.map((s) => (
            <div key={s.heading}><dt>{s.heading}</dt><dd>{s.body}</dd></div>
          ))}
        </dl>

        <form onSubmit={submit}>
          <h2>Lựa chọn của anh/chị</h2>
          {purposes.map((p, i) => (
            <fieldset key={p.id} className="co-purpose">
              <legend>{i + 1}. {p.title}</legend>
              <p>{p.description}</p>
              <div className="co-options">
                {OPTIONS.map(([value, label]) => (
                  <label key={value} className={choice[p.id] === value ? "on" : ""}>
                    <input type="radio" name={p.id} value={value} checked={choice[p.id] === value}
                      onChange={() => setChoice({ ...choice, [p.id]: value })} />
                    {label}
                  </label>
                ))}
              </div>
              {status[p.id] !== "pending" && (
                <small className="muted">Hiện tại: {STATUS[status[p.id]]}
                  {decidedAt(p.id) ? `, từ ${fmtDateTime(decidedAt(p.id))}` : ""}</small>
              )}
            </fieldset>
          ))}

          {withdrawing && (
            <p className="au-note">Rút lại sự đồng ý có hiệu lực từ lúc ghi nhận và không ảnh hưởng đến việc xử lý trước đó.
              Để yêu cầu xóa dữ liệu giọng nói đã lưu, liên hệ bộ phận bảo vệ dữ liệu cá nhân của bệnh viện.</p>
          )}
          {error && <p className="au-error" role="alert">{error}</p>}
          <div className="co-actions">
            <button className="btn primary" disabled={busy || !complete || !changed}>
              {busy && <Spinner size={14} />} {gate ? "Ghi nhận và tiếp tục" : "Lưu thay đổi"}
            </button>
            {!complete && <small className="muted">Chọn một phương án cho từng mục đích để tiếp tục.</small>}
          </div>
        </form>

        {!gate && history.length > 0 && (
          <section className="co-history">
            <h2>Lịch sử quyết định</h2>
            <table>
              <thead><tr><th>Thời điểm</th><th>Mục đích</th><th>Quyết định</th><th>Phiên bản thông báo</th></tr></thead>
              <tbody>
                {history.map((h) => (
                  <tr key={h.id}><td>{fmtDateTime(h.at)}</td><td>{title[h.purpose] ?? h.purpose}</td>
                    <td>{STATUS[h.decision]}</td><td>{h.notice_version}</td></tr>
                ))}
              </tbody>
            </table>
          </section>
        )}

        <p className="co-foot muted small">
          Căn cứ: Luật Bảo vệ dữ liệu cá nhân số 91/2025/QH15 và Nghị định 356/2025/NĐ-CP.
          Phiên bản thông báo: {notice.version}. Thời điểm và nội dung anh/chị quyết định được lưu lại.
        </p>
      </main>
    </div>
  );
}
