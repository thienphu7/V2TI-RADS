// Sign-in (#/login) and sign-up (#/signup). After sign-up the physician lands on the consent
// screen (Consent.jsx): creating an account never implies agreeing to voice-data processing.
import { useEffect, useState } from "react";
import { api } from "../api.js";
import { signIn, signUp } from "../auth.js";
import { Logo, Spinner, ThemeToggle } from "../components/common.jsx";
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

function AuthShell({ title, lead, children }) {
  return (
    <div className="au">
      <nav className="au-nav">
        <a className="brand" href="#/"><Logo /><span>Voice2TI-RADS</span></a>
        <ThemeToggle />
      </nav>
      <main className="au-card">
        <h1>{title}</h1>
        {lead && <p className="muted">{lead}</p>}
        {children}
      </main>
    </div>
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
    <AuthShell title="Đăng nhập">
      <form className="au-form" onSubmit={submit}>
        <label className="field"><span>Tên đăng nhập</span>
          <input value={form.username} onChange={set("username")} autoComplete="username" autoCapitalize="none"
            spellCheck={false} autoFocus required /></label>
        <label className="field"><span>Mật khẩu</span>
          <input type="password" value={form.password} onChange={set("password")} autoComplete="current-password" required /></label>
        {error && <p className="au-error" role="alert">{error}</p>}
        <button className="btn primary au-submit" disabled={busy || !form.username || !form.password}>
          {busy && <Spinner size={14} />} Đăng nhập
        </button>
      </form>
      {signupOpen && <p className="au-alt">Chưa có tài khoản? <a href="#/signup">Đăng ký</a></p>}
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
    password: form.password && form.password.length < policy.password_min_length
      ? `Cần ít nhất ${policy.password_min_length} ký tự.`
      : form.password && form.password.toLowerCase() === username ? "Mật khẩu phải khác tên đăng nhập." : "",
    confirm: form.confirm && form.confirm !== form.password ? "Hai lần nhập mật khẩu chưa khớp." : "",
  };
  const ready = form.full_name.trim().length >= 2 && USERNAME_RE.test(username)
    && form.password.length >= policy.password_min_length && form.password.toLowerCase() !== username
    && form.confirm === form.password && (!policy.signup_code_required || form.signup_code);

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
    <AuthShell title="Đăng ký tài khoản" lead="Mỗi bác sĩ dùng một tài khoản riêng.">
      <form className="au-form" onSubmit={submit}>
        <label className="field"><span>Họ và tên</span>
          <input value={form.full_name} onChange={set("full_name")} autoComplete="name" maxLength={120} autoFocus required /></label>
        <label className="field"><span>Tên đăng nhập</span>
          <input value={form.username} onChange={set("username")} autoComplete="username" autoCapitalize="none"
            spellCheck={false} placeholder="VD: bs.lan" aria-describedby="au-h-user" required />
          {hints.username && <small id="au-h-user" className="au-hint">{hints.username}</small>}</label>
        <label className="field"><span>Mật khẩu (ít nhất {policy.password_min_length} ký tự)</span>
          <input type="password" value={form.password} onChange={set("password")} autoComplete="new-password"
            maxLength={128} aria-describedby="au-h-pass" required />
          {hints.password && <small id="au-h-pass" className="au-hint">{hints.password}</small>}</label>
        <label className="field"><span>Nhập lại mật khẩu</span>
          <input type="password" value={form.confirm} onChange={set("confirm")} autoComplete="new-password"
            maxLength={128} aria-describedby="au-h-confirm" required />
          {hints.confirm && <small id="au-h-confirm" className="au-hint">{hints.confirm}</small>}</label>
        {policy.signup_code_required && (
          <label className="field"><span>Mã đăng ký của khoa</span>
            <input value={form.signup_code} onChange={set("signup_code")} autoComplete="off" required /></label>
        )}
        <p className="au-note">Bước tiếp theo, anh/chị sẽ quyết định có cho hệ thống lưu giọng nói của mình hay không.
          Tạo tài khoản không có nghĩa là đồng ý.</p>
        {error && <p className="au-error" role="alert">{error}</p>}
        <button className="btn primary au-submit" disabled={busy || !ready}>
          {busy && <Spinner size={14} />} Tạo tài khoản
        </button>
      </form>
      <p className="au-alt">Đã có tài khoản? <a href="#/login">Đăng nhập</a></p>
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
      <AuthShell title="Đăng ký tài khoản" lead={ERRORS.SIGNUP_CLOSED}>
        <p className="au-alt"><a href="#/login">Về trang đăng nhập</a></p>
      </AuthShell>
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
          <p>Không kết nối được máy chủ Voice2TI-RADS.</p>
          <button className="btn" onClick={onRetry}>Thử lại</button>
        </>
      ) : <Spinner size={22} />}
    </div>
  );
}
