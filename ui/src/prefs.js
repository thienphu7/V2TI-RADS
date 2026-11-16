// Personal choices kept in this browser (localStorage, keys "v2t-…"): theme, layout, microphone,
// cue volume, the skipped reminder. They never go to the backend or into a report. The browser can
// refuse storage (private mode, policy): a read then gives "" and a write reports false, so the
// caller keeps the choice in memory until the page is reloaded.

/** The stored value, "" when there is none or storage is refused. */
export function readPref(key) {
  try {
    return localStorage.getItem(key) || "";
  } catch {
    return "";
  }
}

/** Store a value ("" removes it); false when the browser refused. */
export function writePref(key, value) {
  try {
    if (value === "") localStorage.removeItem(key);
    else localStorage.setItem(key, value);
    return true;
  } catch {
    return false;
  }
}

/** Whether this browser lets the app read its storage at all. */
export function prefsAvailable() {
  try {
    localStorage.getItem("v2t-probe");
    return true;
  } catch {
    return false;
  }
}
