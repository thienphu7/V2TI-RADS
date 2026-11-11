// Landing page (#/): calm product intro, thyroid visual, latest case, intro film, how it works, entry to the case list.
import { useEffect, useRef, useState } from "react";
import { api } from "../api.js";
import { navigate } from "../App.jsx";
import { Icon, Logo, ThemeToggle } from "../components/common.jsx";
import { fmtOrderTime, printStatus, toast } from "../util.js";
import { NewCaseDialog } from "./CaseList.jsx";
import "./landing.css";

const FEATURES = [
  ["mic", "Nói tự nhiên bằng tiếng Việt", "Bác sĩ đọc kết quả như vẫn đọc cho thư ký đánh máy, không cần nhớ mẫu câu."],
  ["target", "Đúng cấu trúc ACR TI-RADS", "Thành phần, độ hồi âm, hình dạng, bờ, ổ hồi âm được điền vào đúng ô."],
  ["check", "Nhắc mục còn thiếu", "Những mục chưa đọc hoặc mâu thuẫn được đánh dấu để bác sĩ xem lại."],
  ["lock", "Dữ liệu ở lại trên máy", "Âm thanh, bản ghi và báo cáo không rời khỏi máy tính tại phòng siêu âm."],
];

const STEPS = [
  ["Đọc kết quả", "Bấm micro và đọc trong lúc siêu âm."],
  ["Xem lại", "Kiểm tra các ô đã điền và mục được đánh dấu."],
  ["Xác nhận và in", "Xem trước bản in rồi in cho bệnh nhân."],
];

// What the intro film shows, for people who cannot watch or hear it.
const FILM_TEXT = [
  "Trong phòng siêu âm tuyến giáp, bác sĩ tay phải cầm đầu dò, mắt nhìn màn hình máy siêu âm, miệng đọc kết quả cho thư ký ngồi bên trái đánh máy. Nghe chưa rõ thì thư ký phải hỏi lại: theo khảo sát nội bộ, mỗi ca có 3–5 lần hỏi lại và mỗi ngày có khoảng 60 ca siêu âm tuyến giáp.",
  "Voice2TI-RADS là màn hình thứ hai đặt cạnh máy siêu âm: bác sĩ vẫn đọc như mọi ngày, lời đọc đi thẳng vào mẫu báo cáo.",
  "Bước 1, đọc kết quả: bác sĩ đọc tự nhiên bằng tiếng Việt, hệ thống nhận dạng ngay trên máy, với hai chế độ Nhanh (Zipformer, CPU) và Tối ưu (PhoWhisper-large, GPU). Khi nghe thấy nhân đầu tiên, mẫu “Bình thường” tự đổi sang mẫu “Có nốt tuyến giáp” và cho hoàn tác.",
  "Bước 2, xem lại: luật bóc tách từng đặc điểm của nốt và ghi rõ lấy từ câu đọc nào. Mục luật bỏ sót do một mô hình ngôn ngữ nhỏ điền, có nhãn “AI” và chờ bác sĩ xác nhận. Lựa chọn của bác sĩ không bao giờ bị ghi đè.",
  "Điểm và mức TR được tính theo ACR TI-RADS 2017. Ví dụ trong ca mẫu giả lập: đặc 2, tăng âm 1, rộng hơn cao 0, bờ đều 0, vôi hóa thô 1, tổng 4 điểm, TR4; nốt 11.3 mm nên khuyến nghị theo dõi định kỳ.",
  "Nhắc nhở có ba mức: đỏ chặn hoàn tất (ví dụ mức TR bác sĩ đọc khác mức tính được), vàng nên bổ sung, xám lưu ý. Mục đã đủ được gạch và có dấu tick xanh.",
  "Bước 3, xác nhận và in: bác sĩ hoàn tất, xem trước bản in A4 rồi in.",
  "Thư ký bớt phải gõ và hỏi lại; bác sĩ chưa có thư ký riêng vẫn có báo cáo đúng mẫu. Âm thanh, bản ghi và báo cáo đều xử lý trên máy tại phòng siêu âm, không gửi ra ngoài. Hệ thống không phân tích ảnh siêu âm và không chẩn đoán; quyết định thuộc về bác sĩ.",
];

/** Intro film: muted, with controls and a poster. It starts by itself once, when scrolled into
 *  view, unless the visitor asked for reduced motion; it pauses when scrolled away. Browsers only
 *  allow muted autoplay, so the narration and music start when the visitor unmutes. */
function IntroFilm() {
  const ref = useRef(null);
  useEffect(() => {
    const video = ref.current;
    if (!video || !("IntersectionObserver" in window)) return undefined;
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return undefined;
    let started = false;
    const observer = new IntersectionObserver(([entry]) => {
      if (entry.isIntersecting && !started) {
        started = true;
        // a browser may refuse to autoplay; the poster and the controls stay usable
        video.play().catch(() => {});
      } else if (!entry.isIntersecting && !video.paused) {
        video.pause();
      }
    }, { threshold: 0.6 });
    observer.observe(video);
    return () => observer.disconnect();
  }, []);

  return (
    <figure className="c-film">
      <video ref={ref} controls muted playsInline preload="none" width="1920" height="1080"
        poster="/media/voice2tirads-intro-poster.jpg" aria-describedby="c-film-text"
        aria-label="Video giới thiệu Voice2TI-RADS, 86 giây, có lời đọc tiếng Việt">
        <source src="/media/voice2tirads-intro.mp4" type="video/mp4" />
        <source src="/media/voice2tirads-intro.webm" type="video/webm" />
        <track kind="captions" src="/media/voice2tirads-intro.vi.vtt" srcLang="vi" label="Tiếng Việt" />
        Trình duyệt không phát được video. Nội dung video được viết lại ở ngay bên dưới.
      </video>
      <figcaption>Video tự phát ở chế độ tắt tiếng. Bấm biểu tượng loa để nghe lời đọc và nhạc nền. Minh họa bằng ca mẫu giả lập.</figcaption>
      <details id="c-film-text">
        <summary>Đọc nội dung video dạng chữ</summary>
        <ol>{FILM_TEXT.map((text) => <li key={text}>{text}</li>)}</ol>
      </details>
    </figure>
  );
}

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
          <a href="#c-film">Video</a>
          <a href="#c-features">Tính năng</a>
          <a href="#c-steps">Quy trình</a>
          <a href="#/cases">Hồ sơ ca</a>
        </div>
        <ThemeToggle />
        <button className="c-btn pink sm" onClick={() => navigate("#/cases")}>Vào danh sách ca</button>
      </nav>

      <header className="c-hero">
        <div className="c-copy">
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

      <section className="c-section" id="c-film">
        <h2>Xem cách hoạt động trong <span className="c-grad">chưa đầy 90 giây</span></h2>
        <IntroFilm />
      </section>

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
