// Personal microphone choice: one per browser origin, shared by every case. Only the device id the
// browser issued is stored ("" = system default); it never goes to the backend or into a report.

const KEY = "v2t-mic";
export const DEFAULT_MIC = "";
/** Shortcut that opens the audio settings (case list and workspace). */
export const SETTINGS_SHORTCUT = { label: "Ctrl+Shift+M", match: (e) => e.ctrlKey && e.shiftKey && !e.altKey && e.code === "KeyM" };

let current = read();
let stored = current.ok;
const listeners = new Set();

function read() {
  try {
    return { id: localStorage.getItem(KEY) || DEFAULT_MIC, ok: true };
  } catch {
    return { id: DEFAULT_MIC, ok: false };
  }
}

export function getMic() {
  return current.id;
}

/** False when the browser refused storage; the choice then lasts until the page is reloaded. */
export function micStored() {
  return stored;
}

export function setMic(id) {
  current = { ...current, id: id || DEFAULT_MIC };
  try {
    if (current.id) localStorage.setItem(KEY, current.id);
    else localStorage.removeItem(KEY);
    stored = true;
  } catch {
    stored = false;
  }
  listeners.forEach((fn) => fn(current.id));
}

export function onMicChange(fn) {
  listeners.add(fn);
  return () => listeners.delete(fn);
}

/** getUserMedia audio constraints for a choice; a chosen device is required, never swapped. */
export function micConstraints(id, extra = {}) {
  return id ? { ...extra, deviceId: { exact: id } } : extra;
}

/** Audio inputs the browser exposes (labels are empty until microphone permission is granted). */
export async function listMics() {
  if (!navigator.mediaDevices?.enumerateDevices) return [];
  const all = await navigator.mediaDevices.enumerateDevices();
  return all.filter((d) => d.kind === "audioinput" && d.deviceId && d.deviceId !== "default" && d.deviceId !== "communications");
}

export const MIC_HINT = `Nhấn ${SETTINGS_SHORTCUT.label} để chọn micro khác.`;
