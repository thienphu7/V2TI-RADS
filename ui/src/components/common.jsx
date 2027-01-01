// Shared small components: icons, theme toggle, modal dialog.
import { useEffect, useRef, useState } from "react";
import { useDeployment } from "../deployment.js";
import { readPref, writePref } from "../prefs.js";
import { useFocusTrap } from "./focusTrap.js";

const paths = {
  mic: "M12 15a3 3 0 0 0 3-3V6a3 3 0 1 0-6 0v6a3 3 0 0 0 3 3Zm5-3a5 5 0 0 1-10 0M12 17v4m-3 0h6",
  pause: "M9 6v12M15 6v12",
  sun: "M12 4V2m0 20v-2m8-8h2M2 12h2m13.66-5.66 1.41-1.41M4.93 19.07l1.41-1.41m0-11.32L4.93 4.93m14.14 14.14-1.41-1.41M12 17a5 5 0 1 0 0-10 5 5 0 0 0 0 10Z",
  moon: "M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5Z",
  back: "M15 18l-6-6 6-6",
  bolt: "M13 2 4 14h7l-1 8 9-12h-7l1-8Z",
  target: "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18Zm0-5a4 4 0 1 0 0-8 4 4 0 0 0 0 8Zm0-3a1 1 0 1 0 0-2 1 1 0 0 0 0 2Z",
  history: "M3 12a9 9 0 1 0 3-6.7L3 8m0-5v5h5m4-1v5l3 2",
  close: "M6 6l12 12M18 6 6 18",
  check: "M9 11l3 3 8-8M20 12v7a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h9",
  quote: "M4 5h16v11H8l-4 4V5Zm4 5h8M8 8h5",
  list: "M9 6h11M9 12h11M9 18h11M4 6h.01M4 12h.01M4 18h.01",
  send: "M4 12 20 4l-4 16-4-7-8-1Z",
  copy: "M9 9h10v12H9zM5 15V3h10",
  tick: "M5 12l5 5L20 7",
  trash: "M4 7h16M10 11v6M14 11v6M5 7l1 13h12l1-13M9 7V4h6v3",
  lock: "M6 11h12v10H6zM8 11V7a4 4 0 0 1 8 0v4",
  arrow: "M7 17 17 7M8 7h9v9",
  print: "M7 9V3h10v6M7 18H4v-8h16v8h-3M7 14h10v7H7z",
  user: "M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8Zm-7 9a7 7 0 0 1 14 0",
  sidebar: "M4 5h16v14H4zM9.5 5v14",
  eye: "M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12Zm10 3a3 3 0 1 0 0-6 3 3 0 0 0 0 6Z",
  eyeOff: "M3 3l18 18M10.6 5.1A9.7 9.7 0 0 1 12 5c6.4 0 10 7 10 7a17 17 0 0 1-2.9 3.8M6.6 6.6A17 17 0 0 0 2 12s3.6 7 10 7a9.6 9.6 0 0 0 5.4-1.6M9.9 9.9a3 3 0 0 0 4.2 4.2",
  alert: "M12 3 2 20h20L12 3Zm0 6v5m0 3h.01",
  logout: "M15 4h3a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2h-3M10 17l-5-5 5-5M5 12h11",
  shield: "M12 3 4 6v6c0 4.5 3.4 8.3 8 9 4.6-.7 8-4.5 8-9V6l-8-3Zm-3 9 2 2 4-4",
  id: "M4 5h16v14H4zM8 10h.01M12 10h4M8 14h8",
  chevron: "M6 9l6 6 6-6",
  stop: "M7 7h10v10H7z",
  undo: "M8 5 4 9l4 4M4 9h10a6 6 0 0 1 0 12h-3",
  redo: "M16 5l4 4-4 4m4-4H10a6 6 0 0 0 0 12h3",
  bullets: "M10 6h10M10 12h10M10 18h10M4.5 6h.01M4.5 12h.01M4.5 18h.01",
  numbers: "M11 6h9M11 12h9M11 18h9M4 5l1.5-1v5M4 14.5c.3-1 2.8-1 2.8.4C6.8 16 4 18 4 19h3",
  indent: "M4 5h16M11 10h9M11 14h9M4 19h16M4 9.5l3 2.5-3 2.5",
  outdent: "M4 5h16M11 10h9M11 14h9M4 19h16M7 9.5l-3 2.5 3 2.5",
  eraser: "M8 20h12M5.5 16.5l9-10a2 2 0 0 1 2.8-.2l2.4 2.2a2 2 0 0 1 .1 2.8L11.5 20H8.6l-3-2.7a.6.6 0 0 1-.1-.8ZM10 11.5l5.2 4.6",
};

export function Icon({ name, size = 18, strokeWidth = 2, className = "" }) {
  return (
    <svg className={`icon ${className}`} width={size} height={size} viewBox="0 0 24 24" fill="none"
      stroke="currentColor" strokeWidth={strokeWidth} strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d={paths[name]} />
    </svg>
  );
}

/** Assistant mark used by the typing widget: a speech bubble with a spark. */
export function AgentLogo({ size = 26 }) {
  return (
    <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden="true">
      <path d="M6 6h20a3 3 0 0 1 3 3v11a3 3 0 0 1-3 3H14l-6 5v-5H6a3 3 0 0 1-3-3V9a3 3 0 0 1 3-3Z" fill="currentColor" opacity=".95" />
      <path d="M16 9.5l1.4 3.1 3.1 1.4-3.1 1.4L16 18.5l-1.4-3.1-3.1-1.4 3.1-1.4Z" fill="var(--agent-spark, #ffd166)" />
      <circle cx="22.5" cy="11.5" r="1.3" fill="var(--agent-spark, #ffd166)" />
    </svg>
  );
}

/** The hospital logo (public/assets/logo.svg), or the product's own in the online demo, which
 *  names no hospital (v2r-logo.svg, same frame). The files have wide empty margins, so they are
 *  shown through a window cropped to the drawing; --logo-h sets the visible height. */
export function Logo({ className = "" }) {
  const { demo } = useDeployment();
  return (
    <span className={`logo-box ${className}`}>
      {demo ? <img src="/assets/v2r-logo.svg" alt="Voice2RADS" />
        : <img src="/assets/logo.svg" alt="Vinmec" />}
    </span>
  );
}

/** The product name beside the logo, set the same way on every page. */
export function Wordmark() {
  return <span className="wordmark">Voice2<b>RADS</b></span>;
}

/** Online demo only: fictional data only, and where to leave feedback. */
export function DemoBanner() {
  const { demo, feedback_url: feedbackUrl } = useDeployment();
  if (!demo) return null;
  return (
    <div className="demo-banner" role="note">
      <span><b>Bản thử nghiệm</b> – chỉ nhập dữ liệu giả lập, không nhập thông tin bệnh nhân thật.</span>
      {feedbackUrl && (
        <a className="demo-feedback" href={feedbackUrl} target="_blank" rel="noopener noreferrer">
          Gửi góp ý
        </a>
      )}
    </div>
  );
}

export function Spinner({ size = 16 }) {
  return <span className="spinner" style={{ width: size, height: size }} aria-hidden="true" />;
}

export function ThemeToggle() {
  const [theme, setTheme] = useState(() => readPref("v2r-theme") || "light");
  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    writePref("v2r-theme", theme);
  }, [theme]);
  const next = theme === "light" ? "dark" : "light";
  return (
    <button className="btn ghost icon-btn" onClick={() => setTheme(next)}
      title={theme === "light" ? "Chuyển giao diện tối" : "Chuyển giao diện sáng"}
      aria-label={theme === "light" ? "Chuyển giao diện tối" : "Chuyển giao diện sáng"}>
      <Icon name={theme === "light" ? "moon" : "sun"} />
    </button>
  );
}

/** A modal on the native <dialog>; onClose receives the value of the button that closed it. Without a title the
 *  body starts at the top (alerts lay out their own heading). */
const MARKS = [["bold", "Đậm", "b"], ["italic", "Nghiêng", "i"], ["underline", "Gạch chân", "u"]];

/** Bold, italic and underline of a text that is formatted as a whole. */
export function MarkButtons({ of, marks, disabled, onChange }) {
  return (
    <span className="mark-buttons" role="group" aria-label={`Định dạng ${of || "tiêu đề"}`}>
      {MARKS.map(([mark, label, Tag]) => {
        const on = marks.includes(mark);
        return (
          <button key={mark} type="button" aria-label={`${label}: ${of || "tiêu đề"}`} title={label} aria-pressed={on} disabled={disabled}
            onClick={() => onChange(on ? marks.filter((m) => m !== mark) : [...marks, mark])}><Tag>{Tag.toUpperCase()}</Tag></button>
        );
      })}
    </span>
  );
}

export function Modal({ title, children, footer, onClose, preventCancel = false, wide = false, className = "" }) {
  const ref = useRef(null);
  const closeRef = useRef(onClose);
  closeRef.current = onClose;
  useEffect(() => {
    const dlg = ref.current;
    if (!dlg.open) {
      // showModal() focuses the first thing it can, and a body long enough to scroll counts: keep the field that asked
      // for the focus, else take the first control
      const wanted = dlg.contains(document.activeElement) ? document.activeElement : null;
      dlg.showModal();
      if (wanted) wanted.focus();
      else if (document.activeElement?.matches(".dlg-body")) dlg.querySelector("input, select, textarea, button")?.focus();
    }
    const handle = () => closeRef.current(dlg.returnValue);
    dlg.addEventListener("close", handle);
    return () => dlg.removeEventListener("close", handle);
  }, []);
  // Enter in a field would press the form's first button, which is Hủy (or Xóa mẫu), and lose what was typed
  const onKeyDown = (e) => { if (e.key === "Enter" && e.target.tagName === "INPUT") e.preventDefault(); };
  return (
    <dialog ref={ref} className={[wide && "wide", className].filter(Boolean).join(" ")} onKeyDown={onKeyDown}
      onCancel={preventCancel ? (e) => e.preventDefault() : undefined}>
      <form method="dialog">
        {title && <div className="dlg-head">{title}</div>}
        <div className="dlg-body">{children}</div>
        <div className="dlg-foot">{footer}</div>
      </form>
    </dialog>
  );
}

/** Side panel over the page; a click outside it or Esc closes it. */
export function Drawer({ title, onClose, children }) {
  const box = useFocusTrap();
  useEffect(() => {
    const key = (e) => { if (e.key === "Escape") onClose(); };
    document.addEventListener("keydown", key);
    return () => document.removeEventListener("keydown", key);
  }, [onClose]);
  return (
    <div className="drawer-backdrop" onPointerDown={(e) => { if (e.target === e.currentTarget) onClose(); }}>
      <aside className="drawer" role="dialog" aria-modal="true" aria-label={title} tabIndex={-1} ref={box}>
        <div className="drawer-head">
          <b>{title}</b>
          <button className="btn ghost icon-btn" onClick={onClose} aria-label="Đóng"><Icon name="close" /></button>
        </div>
        <div className="drawer-body">{children}</div>
      </aside>
    </div>
  );
}
