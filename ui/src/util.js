// Formatting helpers shared by the views.

const pad = (n) => String(n).padStart(2, "0");

/** dd/mm/yy hh:mm AM/PM, as on the printed report header. */
export function fmtOrderTime(iso) {
  if (!iso) return "";
  const d = new Date(iso);
  let h = d.getHours();
  const ampm = h >= 12 ? "PM" : "AM";
  h = h % 12 || 12;
  return `${pad(d.getDate())}/${pad(d.getMonth() + 1)}/${String(d.getFullYear()).slice(2)} ${pad(h)}:${pad(d.getMinutes())} ${ampm}`;
}

export function fmtDate(iso) {
  if (!iso) return "";
  const d = new Date(iso.length === 10 ? `${iso}T00:00:00` : iso);
  return `${pad(d.getDate())}/${pad(d.getMonth() + 1)}/${d.getFullYear()}`;
}

export function fmtDateTime(iso) {
  if (!iso) return "";
  const d = new Date(iso);
  return `${fmtDate(iso)} ${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

export function fmtClock(iso) {
  if (!iso) return "";
  const d = new Date(iso);
  return `${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`;
}

export function fmtDuration(seconds) {
  const s = Math.max(0, Math.floor(seconds));
  return `${pad(Math.floor(s / 60))}:${pad(s % 60)}`;
}

export function age(dob) {
  const d = new Date(`${dob}T00:00:00`);
  const now = new Date();
  let a = now.getFullYear() - d.getFullYear();
  if (now < new Date(now.getFullYear(), d.getMonth(), d.getDate())) a -= 1;
  return a;
}

export const genderLabel = (g) => (g === "male" ? "Nam" : g === "female" ? "Nữ" : "");

export function fmtNum(v) {
  if (v === null || v === undefined || v === "") return "";
  return String(Math.round(Number(v) * 100) / 100);
}

export function sameValue(a, b) {
  return JSON.stringify(a ?? null) === JSON.stringify(b ?? null);
}

export function capitalize(s) {
  return s ? s[0].toUpperCase() + s.slice(1) : s;
}

/** Show a short status message at the bottom of the screen. */
export function toast(message, ms = 2800) {
  const el = document.createElement("div");
  el.className = "toast";
  el.textContent = message;
  document.body.append(el);
  setTimeout(() => el.remove(), ms);
}

let actionEl = null;
/** A notice with one action (undo, keep). It replaces the previous one and, unlike a notice drawn
 *  by a screen, stays when the screen changes, so the action is still there after "xem trước". */
export function actionToast(message, action, ms = 8000) {
  actionEl?.remove();
  const el = document.createElement("div");
  el.className = "toast toast-action toast-voice";
  el.setAttribute("role", "status");
  const text = document.createElement("span");
  text.textContent = message;
  el.append(text);
  if (action) {
    const button = document.createElement("button");
    button.className = "toast-btn";
    button.textContent = action.label;
    button.onclick = () => { el.remove(); action.run(); };
    el.append(button);
  }
  document.body.append(el);
  actionEl = el;
  setTimeout(() => el.remove(), ms);
}

/** Where a case is in the physician's workflow: still being written, done but not printed, printed. */
export function workflowStatus(report) {
  if (report.printed_at) return { cls: "printed", label: "Đã in" };
  if (report.status === "finalized" || report.finalized_at) return { cls: "ready", label: "Chờ in" };
  return { cls: "draft", label: "Đang soạn" };
}

/** Print status shown to physicians: a report is "Đã in" once its completed version was printed. */
export function printStatus(report) {
  return report.printed_at ? { cls: "printed", label: "Đã in" } : { cls: "unprinted", label: "Chưa in" };
}

/** Enter that commits text: not Shift+Enter, and not the Enter a Vietnamese IME (Unikey, Telex)
 *  uses to finish a word while it is still composing. */
export function isCommitEnter(e) {
  return e.key === "Enter" && !e.shiftKey && !e.nativeEvent?.isComposing && e.keyCode !== 229;
}
