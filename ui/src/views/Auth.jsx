// Sign-in (#/login) and sign-up (#/signup). After sign-up the physician lands on the consent
// screen (Consent.jsx): creating an account never implies agreeing to voice-data processing.
import { useEffect, useState } from "react";
import { api } from "../api.js";
import { signIn, signUp } from "../auth.js";
import { Icon, Logo, Spinner, ThemeToggle } from "../components/common.jsx";
import "./auth.css";

const USERNAME_RE = /^[a-z0-9][a-z0-9._-]{2,31}$/;

const ERRORS = {
  INVALID_CREDENTIALS: "Tên đăng nhập hoặc mật khẩu không đúng.",
  USERNAME_TAKEN: "Tên đăng nhập này đã có người dùng.",
  SIGNUP_CODE_INVALID: "Mã đăng ký của khoa không đúng.",
  SIGNUP_CLOSED: "Máy này không cho tự đăng ký. Liên hệ quản trị của khoa để được cấp tài khoản.",
  INVALID_PASSWORD: "Mật khẩu chưa đạt yêu cầu.",
};

function errorText(err) {
  if (err.code === "LOGIN_THROTTLED") {
    const minutes = Math.max(1, Math.ceil((err.details.retry_after_s ?? 60) / 60));
    return `Sai mật khẩu quá nhiều lần. Thử lại sau ${minutes} phút.`;
  }
  return ERRORS[err.code] || `Không thực hiện được: ${err.message}`;
}

// what the product does, beside the form on wide screens (hidden on phones)
const POINTS = [
  ["mic", "Bác sĩ đọc kết quả, hệ thống điền mẫu báo cáo."],
  ["target", "Điểm và mức RADS tính theo khuyến cáo ACR, bác sĩ xác nhận."],
  ["lock", "Giọng nói chỉ được lưu khi anh/chị đồng ý, và rút lại được bất cứ lúc nào."],
];

/** Page frame shared by sign-in and sign-up: brand bar, product panel, form panel. */
function AuthShell({ title, lead, children, footer }) {
  return (
    <div className="au">
      <div className="au-wash" aria-hidden="true" />
      <nav className="au-nav">
        <a className="brand" href="#/"><Logo /><span>Voice2RADS</span></a>
        <ThemeToggle />
      </nav>
      <main className="au-frame">
        <aside className="au-visual" aria-hidden="true">
          <img className="au-img-day" src="/assets/thyroid-blue.webp" alt="" />
          <img className="au-img-night" src="/assets/thyroid-night.webp" alt="" />
          <div className="au-visual-copy">
            <span className="au-eyebrow">Voice2RADS</span>
            <p className="au-headline">Báo cáo chẩn đoán hình ảnh theo <span className="nowrap">các hệ thống RADS</span> của ACR, bằng giọng nói</p>
            <ul className="au-points">
              {POINTS.map(([icon, text]) => (
                <li key={icon}><span><Icon name={icon} size={16} /></span>{text}</li>
              ))}
            </ul>
          </div>
        </aside>
        <section className="au-pane">
          <header className="au-head">
            <h1>{title}</h1>
            {lead && <p>{lead}</p>}
          </header>
          {children}
          {footer && <p className="au-alt">{footer}</p>}
        </section>
      </main>
    </div>
  );
}

/** A labelled input with a leading icon; password inputs get a show/hide switch. */
function Field({ label, icon, hint, hintId, type = "text", ...input }) {
  const [shown, setShown] = useState(false);
  const isPassword = type === "password";
  return (
    <label className="au-field">
      <span className="au-label">{label}</span>
      <span className={`au-input${hint ? " has-hint" : ""}`}>
        <Icon name={icon} size={18} />
        <input type={isPassword && shown ? "text" : type} aria-describedby={hint ? hintId : undefined} {...input} />
        {isPassword && (
          <button type="button" className="au-eye" onClick={() => setShown(!shown)} aria-pressed={shown}
            aria-label={shown ? "Ẩn mật khẩu" : "Hiện mật khẩu"} title={shown ? "Ẩn mật khẩu" : "Hiện mật khẩu"}>
            <Icon name={shown ? "eyeOff" : "eye"} size={18} />
          </button>
        )}
      </span>
      {hint && <small id={hintId} className="au-hint">{hint}</small>}
    </label>
  );
}

function Login({ signupOpen }) {
  const [form, setForm] = useState({ username: "", password: "" });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value });

  async function submit(e) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      await signIn(form);
    } catch (err) {
      setError(errorText(err));
      setBusy(false);
    }
  }

  return (
    <AuthShell title="Đăng nhập" lead="Chào mừng anh/chị quay lại."
      footer={signupOpen && <>Chưa có tài khoản? <a href="#/signup">Đăng ký</a></>}>
      <form className="au-form" onSubmit={submit}>
        <Field label="Tên đăng nhập" icon="user" value={form.username} onChange={set("username")}
          autoComplete="username" autoCapitalize="none" spellCheck={false} placeholder="VD: bs.lan" autoFocus required />
        <Field label="Mật khẩu" icon="lock" type="password" value={form.password} onChange={set("password")}
          autoComplete="current-password" required />
        {error && <p className="au-error" role="alert">{error}</p>}
        <button className="au-submit" disabled={busy || !form.username || !form.password}>
          {busy && <Spinner size={14} />} Đăng nhập
        </button>
      </form>
    </AuthShell>
  );
}

function Signup({ policy }) {
  const [form, setForm] = useState({ full_name: "", username: "", password: "", confirm: "", signup_code: "" });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value });

  const username = form.username.trim().toLowerCase();
  const hints = {
    username: form.username && !USERNAME_RE.test(username)
      ? "3–32 ký tự: chữ thường không dấu, số, dấu chấm, gạch ngang; bắt đầu bằng chữ hoặc số." : "",
    confirm: form.confirm && form.confirm !== form.password ? "Hai lần nhập mật khẩu chưa khớp." : "",
  };
  // password rules shown as a checklist that ticks while the physician types
  const rules = [
    [`Ít nhất ${policy.password_min_length} ký tự`, form.password.length >= policy.password_min_length],
    ["Khác tên đăng nhập", Boolean(form.password) && form.password.toLowerCase() !== username],
  ];
  const ready = form.full_name.trim().length >= 2 && USERNAME_RE.test(username)
    && rules.every(([, ok]) => ok) && form.confirm === form.password
    && (!policy.signup_code_required || form.signup_code);

  async function submit(e) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      const { confirm, ...body } = form;
      await signUp({ ...body, username });
    } catch (err) {
      setError(errorText(err));
      setBusy(false);
    }
  }

  return (
    <AuthShell title="Đăng ký tài khoản" lead="Mỗi bác sĩ dùng một tài khoản riêng."
      footer={<>Đã có tài khoản? <a href="#/login">Đăng nhập</a></>}>
      <form className="au-form" onSubmit={submit}>
        <p className="au-step"><b>Bước 1/2</b> · Thông tin tài khoản</p>
        <Field label="Họ và tên" icon="id" value={form.full_name} onChange={set("full_name")} autoComplete="name"
          maxLength={120} placeholder="VD: Nguyễn Thị Lan" autoFocus required />
        <Field label="Tên đăng nhập" icon="user" value={form.username} onChange={set("username")}
          autoComplete="username" autoCapitalize="none" spellCheck={false} placeholder="VD: bs.lan"
          hint={hints.username} hintId="au-h-user" required />
        <Field label="Mật khẩu" icon="lock" type="password" value={form.password} onChange={set("password")}
          autoComplete="new-password" maxLength={128} aria-describedby="au-rules" required />
        <ul id="au-rules" className="au-rules">
          {rules.map(([text, ok]) => (
            <li key={text} className={ok ? "ok" : ""}><Icon name="tick" size={14} strokeWidth={2.5} />{text}</li>
          ))}
        </ul>
        <Field label="Nhập lại mật khẩu" icon="lock" type="password" value={form.confirm} onChange={set("confirm")}
          autoComplete="new-password" maxLength={128} hint={hints.confirm} hintId="au-h-confirm" required />
        {policy.signup_code_required && (
          <Field label="Mã đăng ký của khoa" icon="shield" value={form.signup_code} onChange={set("signup_code")}
            autoComplete="off" required />
        )}
        <p className="au-note"><Icon name="shield" size={18} />
          <span>Bước tiếp theo, anh/chị quyết định có cho hệ thống lưu giọng nói của mình hay không.
            Tạo tài khoản không có nghĩa là đồng ý.</span></p>
        {error && <p className="au-error" role="alert">{error}</p>}
        <button className="au-submit" disabled={busy || !ready}>
          {busy && <Spinner size={14} />} Tạo tài khoản
        </button>
      </form>
    </AuthShell>
  );
}

export default function Auth({ mode }) {
  const [policy, setPolicy] = useState(null);
  useEffect(() => {
    api.authPolicy().then(setPolicy)
      .catch(() => setPolicy({ signup_open: false, signup_code_required: false, password_min_length: 10 }));
  }, []);

  if (mode === "signup" && policy?.signup_open) return <Signup policy={policy} />;
  if (mode === "signup" && policy) {
    return (
      <AuthShell title="Đăng ký tài khoản" lead={ERRORS.SIGNUP_CLOSED}
        footer={<a href="#/login">Về trang đăng nhập</a>} />
    );
  }
  return <Login signupOpen={Boolean(policy?.signup_open)} />;
}

/** Shown while the session is being read, or when the server cannot be reached. */
export function SessionSplash({ failed, onRetry }) {
  return (
    <div className="au au-splash">
      {failed ? (
        <>
          <p>Không kết nối được máy chủ Voice2RADS.</p>
          <button className="btn" onClick={onRetry}>Thử lại</button>
        </>
      ) : <Spinner size={22} />}
    </div>
  );
}
