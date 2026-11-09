// Landing page (#/): calm product intro, thyroid visual, latest case, how it works, entry to the case list.
import { useEffect, useState } from "react";
import { api } from "../api.js";
import { navigate } from "../App.jsx";
import { Icon, Logo, ThemeToggle } from "../components/common.jsx";
import { fmtOrderTime, printStatus, toast } from "../util.js";
import { NewCaseDialog } from "./CaseList.jsx";
import "./landing.css";

const FEATURES = [
  ["mic", "Nói tự nhiên bằng tiếng Việt", "Đọc kết quả như khi đọc cho điều dưỡng ghi, không cần nhớ mẫu câu."],
  ["target", "Đúng cấu trúc ACR TI-RADS", "Thành phần, độ hồi âm, hình dạng, bờ, ổ hồi âm được điền vào đúng ô."],
  ["check", "Nhắc mục còn thiếu", "Những mục chưa đọc hoặc mâu thuẫn được đánh dấu để bác sĩ xem lại."],
  ["lock", "Dữ liệu ở lại trên máy", "Âm thanh, bản ghi và báo cáo không rời khỏi máy tính tại phòng siêu âm."],
];

const STEPS = [
  ["Đọc kết quả", "Bấm micro và đọc trong lúc siêu âm."],
  ["Xem lại", "Kiểm tra các ô đã điền và mục được đánh dấu."],
  ["Xác nhận và in", "Xem trước bản in rồi in cho bệnh nhân."],
];

export default function Landing() {
  const [data, setData] = useState(null);
  const [creating, setCreating] = useState(false);

  useEffect(() => {
    Promise.all([api.reports(), api.templates(), api.patients()])
      .then(([reports, templates, patients]) => setData({ reports, templates, patients }))
      .catch((err) => toast(err.message));
  }, []);

  const latest = data
    ? [...data.reports].sort((a, b) => String(b.updated_at).localeCompare(String(a.updated_at)))[0]
    : null;
  const unprinted = data ? data.reports.filter((r) => printStatus(r).cls === "unprinted").length : null;

  return (
    <div className="calm">
      <div className="calm-wash" aria-hidden="true" />

      <nav className="c-nav">
        <a className="c-brand" href="#/">
          <Logo className="c-logo" />
          <span className="c-divider" aria-hidden="true" />
          Voice2TI-RADS
        </a>
        <div className="c-links">
          <a href="#c-features">Tính năng</a>
          <a href="#c-steps">Quy trình</a>
          <a href="#/cases">Hồ sơ ca</a>
        </div>
        <ThemeToggle />
        <button className="c-btn pink sm" onClick={() => navigate("#/cases")}>Vào danh sách ca</button>
      </nav>

      <header className="c-hero">
        <div className="c-copy">
          <span className="c-eyebrow"><span className="c-pulse" />Đọc kết quả bằng giọng nói tiếng Việt</span>
          <h1>Hệ thống báo cáo siêu âm tuyến giáp chuẩn <span className="c-grad">ACR TI-RADS</span></h1>
          <p>Bác sĩ đọc kết quả, hệ thống điền mẫu báo cáo và tính điểm TI-RADS theo khuyến cáo ACR.
            Bác sĩ xem lại, xác nhận rồi in.</p>
          <div className="c-ctas">
            <button className="c-btn pink" onClick={() => setCreating(true)} disabled={!data}>
              Tạo ca mới <Icon name="arrow" size={16} />
            </button>
            <button className="c-btn outline" onClick={() => navigate("#/cases")}>Xem danh sách hồ sơ</button>
          </div>
          <dl className="c-stats">
            <div><dt>Hồ sơ</dt><dd>{data ? data.reports.length : "—"}</dd></div>
            <div><dt>Chưa in</dt><dd className="pink">{unprinted ?? "—"}</dd></div>
            <div><dt>Xử lý</dt><dd>Trên máy</dd></div>
          </dl>
        </div>

        <div className="c-visual">
          <div className="c-halo" aria-hidden="true" />
          <div className="c-arch">
            <img className="c-img-day" src="/assets/thyroid-blue.webp"
              alt="Minh họa giải phẫu vùng cổ với tuyến giáp hình cánh bướm ôm trước khí quản" />
            {/* recolored night version (navy, blue anatomy, magenta gland) shown in dark theme */}
            <img className="c-img-night" src="/assets/thyroid-night.webp" alt="" />
          </div>
          <div className="c-float c-listen" aria-hidden="true">
            <span className="c-mic"><Icon name="mic" size={18} /></span>
            <span><small>Đang lắng nghe</small><b>“Nhân thùy phải, giảm âm…”</b></span>
            <span className="c-wave">{Array.from({ length: 7 }, (_, i) => <i key={i} style={{ "--i": i }} />)}</span>
          </div>
          {latest && (
            <button className="c-float c-latest" onClick={() => navigate(`#/cases/${latest.id}`)}>
              <small>Ca cập nhật gần nhất</small>
              <b>PID {latest.patient.pid}</b>
              <span>{fmtOrderTime(latest.order.ordered_at)}</span>
              <span className={`c-tag ${printStatus(latest).cls}`}>{printStatus(latest).label}</span>
            </button>
          )}
        </div>
      </header>

      <section className="c-section" id="c-features">
        <h2>Được làm cho <span className="c-grad">phòng siêu âm</span></h2>
        <div className="c-cards">
          {FEATURES.map(([icon, title, text], i) => (
            <article key={icon} className={`c-card ${i % 2 ? "blue" : "pink"}`}>
              <span className="c-card-icon"><Icon name={icon} size={22} /></span>
              <h3>{title}</h3>
              <p>{text}</p>
            </article>
          ))}
        </div>
      </section>

      <section className="c-section" id="c-steps">
        <h2>Ba bước, <span className="c-grad">không vội vàng</span></h2>
        <ol className="c-steps">
          {STEPS.map(([title, text], i) => (
            <li key={title}><span className="c-num">{i + 1}</span><h3>{title}</h3><p>{text}</p></li>
          ))}
        </ol>
      </section>

      <footer className="c-foot">
        <span>Voice2TI-RADS là công cụ hỗ trợ. Quyết định chẩn đoán thuộc về bác sĩ.</span>
        <a href="#/cases">Danh sách hồ sơ →</a>
      </footer>

      {creating && <NewCaseDialog patients={data.patients} templates={data.templates} onDone={() => setCreating(false)} />}
    </div>
  );
}
