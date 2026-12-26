// Landing page (#/): product intro, hero visual, latest case, the RADS systems, dictation vs click calculators,
// intro film with its chapters, features, entry to the case list.
import { useEffect, useRef, useState } from "react";
import { api } from "../api.js";
import { navigate } from "../App.jsx";
import { useSession } from "../auth.js";
import { Icon, Logo, ThemeToggle, Wordmark } from "../components/common.jsx";
import NewCaseDialog from "../components/NewCaseDialog.jsx";
import { useDeployment } from "../deployment.js";
import { PLANNED_SYSTEMS, liveSystems } from "../rads/index.js";
import { filmLabel, systemNames } from "../landing/film.js";
// written by video/render.mjs with the film: its length and where each chapter starts
import film from "../../public/media/voice2rads-intro.chapters.json";
import UserMenu from "../components/UserMenu.jsx";
import { fmtOrderTime, printStatus, toast } from "../util.js";
import "./landing.css";

const FEATURES = [
  ["mic", "Nói tự nhiên bằng tiếng Việt", "Bác sĩ đọc kết quả như vẫn đọc cho thư ký đánh máy, không cần nhớ mẫu câu."],
  ["target", "Đúng từ vựng và thang điểm ACR", "Đặc điểm của từng tổn thương được điền vào đúng ô theo từ vựng ACR; điểm và mức do luật tính."],
  ["check", "Nhắc mục còn thiếu", "Những mục chưa đọc hoặc mâu thuẫn được đánh dấu để bác sĩ xem lại."],
  ["lock", "Chọn nơi xử lý", "Chế độ Nhanh nhận dạng ngay trên máy của khoa. Chế độ Tối ưu dùng dịch vụ nhận dạng giọng nói và mô hình ngôn ngữ qua API, cho độ chính xác cao hơn."],
];
// the online demo is not on the hospital's machine: say where its data goes instead
const DEMO_DATA_FEATURE = ["lock", "Bản thử nghiệm trực tuyến",
  "Ở đây, máy chủ đám mây nhận dạng giọng nói và văn bản được gửi tới mô hình ngôn ngữ qua API. "
  + "Bản triển khai tại bệnh viện chạy hoàn toàn nội bộ."];

const MARQUEE_MAX = 8; // cards the looping strip can show in under a minute
const STATUS = (s) => (s.live ? ["live", "Đang dùng"] : s.planned ? ["planned", "Dự kiến"] : ["dev", "Đang phát triển"]);

// what dictating changes against click-through score calculators
const COMPARE = [
  ["Trả lời từng câu hỏi cho từng tổn thương", "Đọc liền mạch, nhiều tổn thương trong một lần"],
  ["Mỗi hệ RADS một công cụ riêng", "Các hệ RADS trong cùng một ứng dụng, chọn khi tạo ca"],
  ["Ra một mức điểm, bác sĩ tự viết báo cáo", "Ra bản báo cáo theo mẫu của khoa, bác sĩ xác nhận rồi in"],
];

// one line under each chapter of the film, by the chapter's title
const STEP_TEXT = {
  "Đọc kết quả": "Bấm micro và đọc như khi đọc cho thư ký đánh máy.",
  "Xem lại": "Kiểm tra các ô đã điền và mục được đánh dấu.",
  "Xác nhận và in": "Xem trước bản in rồi in cho bệnh nhân.",
};

/** Index that steps through `count` items every `ms`; stays on the first one when motion is reduced. */
function useRotation(count, ms) {
  const [index, setIndex] = useState(0);
  useEffect(() => {
    if (count < 2 || window.matchMedia?.("(prefers-reduced-motion: reduce)").matches) return undefined;
    const timer = setInterval(() => setIndex((n) => (n + 1) % count), ms);
    return () => clearInterval(timer);
  }, [count, ms]);
  return index;
}

/** The systems as a looping strip: the list is drawn twice and slides by one list's width, so the loop has no
 *  seam. The second copy is hidden from assistive tech and the keyboard. The strip stops while pointed at or
 *  focused; on phones and with reduced motion it becomes a row to swipe (landing.css). */
function SystemMarquee({ systems }) {
  // every system as a card: in use, in development, then planned
  const cards = [...systems, ...PLANNED_SYSTEMS.filter((p) => !systems.some((s) => s.name === p.name))];
  // a loop is only readable while it comes round quickly; past that every system is laid out at once
  if (cards.length > MARQUEE_MAX) {
    const order = [...cards.filter((s) => s.live), ...cards.filter((s) => !s.live)];
    return (
      <ul className="c-grid" aria-label="Các hệ RADS">
        {order.map((s) => {
          const [cls, label] = STATUS(s);
          return (
            <li key={s.id} className={`c-card c-system ${cls}`}>
              <h3>{s.name}</h3>
              <p className="c-system-exam">{s.modality} · {s.exam}</p>
              <span className={`c-status ${cls}`}>{label}</span>
            </li>
          );
        })}
      </ul>
    );
  }
  return (
    <div className="c-marquee" style={{ "--n": cards.length }}>
      <ul className="c-marquee-track" aria-label="Các hệ RADS">
        {[0, 1].map((copy) => cards.map((s) => {
          const [cls, label] = STATUS(s);
          return (
            <li key={`${copy}-${s.id}`} className={`c-card c-system ${cls}`}
              {...(copy ? { "aria-hidden": true, inert: "" } : {})}>
              <span className={`c-status ${cls}`}>{label}</span>
              <h3>{s.name}</h3>
              <p className="c-system-exam">{s.modality} · {s.exam}</p>
              <p>{s.scores}</p>
              <small>{s.standard} {s.version}</small>
            </li>
          );
        }))}
      </ul>
    </div>
  );
}

/** Intro film: shows its poster and a play button; nothing loads until the visitor starts it.
 *  The click is a user gesture, so the film plays with its narration and music from the start.
 *  Its three chapters (the three steps) sit under it and play the film from their start. */
function IntroFilm() {
  const ref = useRef(null);
  const [started, setStarted] = useState(false);
  const play = (from) => {
    const video = ref.current;
    if (!video) return;
    video.muted = false;
    setStarted(true);
    if (typeof from === "number") {
      // with preload="none" the position can only be set once the metadata is in
      const seek = () => { video.currentTime = from; };
      if (video.readyState >= 1) seek(); else video.addEventListener("loadedmetadata", seek, { once: true });
    }
    video.play().catch(() => setStarted(false));
  };

  return (
    <>
      <figure className={`c-film ${started ? "started" : ""}`}>
        <video ref={ref} controls={started} playsInline preload="none" width="1920" height="1080"
          poster="/media/voice2rads-intro-poster.jpg" onClick={started ? undefined : () => play()}
          aria-label={filmLabel(film.duration)}>
          <source src="/media/voice2rads-intro.mp4" type="video/mp4" />
          <source src="/media/voice2rads-intro.webm" type="video/webm" />
          <track kind="captions" src="/media/voice2rads-intro.vi.vtt" srcLang="vi" label="Tiếng Việt" />
          Trình duyệt không phát được video.
        </video>
        <figcaption className="c-film-cap">Ví dụ: TI-RADS và Lung-RADS.</figcaption>
        {!started && (
          <button className="c-play" onClick={() => play()} aria-label="Xem video giới thiệu, có âm thanh">
            <svg viewBox="0 0 24 24" width="30" height="30" aria-hidden="true"><path d="M8 5.5v13l11-6.5z" fill="currentColor" /></svg>
            Xem video
          </button>
        )}
      </figure>
        <ol className="c-chapters" aria-label="Các bước trong video">
          {film.chapters.map((c, i) => (
            <li key={c.title}>
              <button onClick={() => play(c.start)}>
                <span className="sr-only">Xem bước </span>
                <span className="c-num">{i + 1}</span>
                <span className="c-chapter-text"><b>{c.title}</b><small>{STEP_TEXT[c.title]}</small></span>
              </button>
            </li>
          ))}
        </ol>
    </>
  );
}

export default function Landing() {
  const [data, setData] = useState(null);
  const [creating, setCreating] = useState(false);
  const { user, consentPending } = useSession();
  const { demo } = useDeployment();
  // which systems are in use: the server's ready forms once signed in, else TI-RADS only
  const [systems, setSystems] = useState(() => liveSystems(null));
  // the example dictated on the picture: only systems that can be dictated today
  const live = systems.filter((s) => s.live);
  const example = live[useRotation(live.length, 4500) % live.length] ?? systems[0];
  // the page is public; cases are read only for a signed-in user who has answered the consent screen
  const ready = Boolean(user) && !consentPending;

  useEffect(() => {
    setData(null);
    if (!ready) return;
    Promise.all([api.reports(), api.templates()])
      .then(([reports, templates]) => setData({ reports, templates }))
      .catch((err) => toast(err.message));
    api.forms().then((forms) => setSystems(liveSystems(forms))).catch(() => {});
  }, [ready]);

  const latest = data
    ? [...data.reports].sort((a, b) => String(b.updated_at).localeCompare(String(a.updated_at)))[0]
    : null;

  return (
    <div className="calm">
      <div className="calm-wash" aria-hidden="true" />

      <nav className="c-nav">
        <a className="c-brand" href="#/">
          <Logo className="c-logo" />
          <span className="c-divider" aria-hidden="true" />
          <Wordmark />
        </a>
        <div className="c-links">
          <a href="#c-rads">Hệ RADS</a>
          <a href="#c-compare">So sánh</a>
          <a href="#c-film">Giới thiệu</a>
          <a href="#c-features">Tính năng</a>
        </div>
        <ThemeToggle />
        <UserMenu />
        <button className={`c-btn pink sm${user ? " c-enter" : ""}`} onClick={() => navigate("#/cases")}>{user ? "Vào danh sách ca" : "Đăng nhập"}</button>
      </nav>

      <header className="c-hero">
        <div className="c-copy">
          <a className="c-live" href="#c-rads"><i aria-hidden="true" />Đang dùng <b>{systemNames(systems)}</b></a>
          <h1>Báo cáo chẩn đoán hình ảnh có cấu trúc, theo <span className="c-grad">các hệ thống RADS của ACR</span></h1>
          <p>Bác sĩ đọc kết quả, hệ thống điền mẫu báo cáo và tính điểm theo khuyến cáo ACR.
            Bác sĩ xem lại, xác nhận rồi{"\u00a0"}in.</p>
          <div className="c-ctas">
            <button className="c-btn pink" onClick={() => (ready ? setCreating(true) : navigate("#/cases"))} disabled={ready && !data}>
              Tạo ca mới <Icon name="arrow" size={16} />
            </button>
            <button className="c-btn outline" onClick={() => navigate("#/cases")}>Xem danh sách ca</button>
          </div>
        </div>

        <div className="c-visual">
          <div className="c-halo" aria-hidden="true" />
          <div className="c-arch">
            <img className="c-img-day" src="/assets/thyroid-blue.webp"
              alt="Minh họa giải phẫu vùng cổ với tuyến giáp" />
            {/* recolored night version (navy, blue anatomy, magenta gland) shown in dark theme */}
            <img className="c-img-night" src="/assets/thyroid-night.webp" alt="" />
          </div>
          <div className="c-float c-listen" aria-hidden="true">
            <span className="c-mic"><Icon name="mic" size={18} /></span>
            <span key={example.id} className="c-listen-text">
              <small>{example.name} · Đang lắng nghe</small>
              <b>“{example.example}”</b>
            </span>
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

      <section className="c-section" id="c-rads">
        <h2>Một cách đọc, <em className="c-em blue">nhiều hệ RADS</em></h2>
        <SystemMarquee systems={systems} />
      </section>

      <section className="c-section" id="c-compare">
        <h2>Đọc một lần, <em className="c-em pink">không bấm</em> từng câu hỏi</h2>
        <div className="c-compare" role="table" aria-label="So sánh máy tính điểm bấm chọn với Voice2RADS">
          <div className="c-compare-row c-compare-head" role="row">
            <span role="columnheader">Máy tính điểm bấm chọn</span>
            <span role="columnheader">Voice2RADS</span>
          </div>
          {COMPARE.map(([click, voice]) => (
            <div key={click} className="c-compare-row" role="row">
              <span role="cell">{click}</span>
              <span role="cell"><Icon name="check" size={16} />{voice}</span>
            </div>
          ))}
        </div>
      </section>

      <section className="c-section" id="c-film">
        <h2>Một ca khám, từ <em className="c-em blue">lời đọc</em> đến <em className="c-em pink">bản in</em></h2>
        <IntroFilm />
      </section>

      <section className="c-section" id="c-features">
        <h2>Thiết kế quanh <em className="c-em blue">lời đọc</em> của bác sĩ</h2>
        <div className="c-cards">
          {(demo ? [...FEATURES.slice(0, -1), DEMO_DATA_FEATURE] : FEATURES).map(([icon, title, text]) => (
            <article key={icon} className="c-card">
              <span className="c-card-icon"><Icon name={icon} size={22} /></span>
              <h3>{title}</h3>
              <p>{text}</p>
            </article>
          ))}
        </div>
      </section>

      <footer className="c-foot">
        <span>Voice2RADS là công cụ hỗ trợ. Quyết định chẩn đoán thuộc về bác sĩ.</span>
        <a href="#/cases">Danh sách ca →</a>
      </footer>

      {creating && data && <NewCaseDialog templates={data.templates} onDone={() => setCreating(false)} />}
    </div>
  );
}
