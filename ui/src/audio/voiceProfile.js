// The voice profile this browser dictates with (made by the enrollment reading), and whether the
// one-time reminder to read it was dismissed. Only the profile id is stored here; the profile
// itself lives on the local backend.
import { api, connectProfileStore } from "../api.js";

const KEY = "v2t-voice-profile";
const SKIP_KEY = "v2t-voice-enroll-skip";
const listeners = new Set();

function read(key) {
  try {
    return localStorage.getItem(key) || "";
  } catch {
    return "";
  }
}

function write(key, value) {
  try {
    if (value) localStorage.setItem(key, value);
    else localStorage.removeItem(key);
  } catch {
    // storage refused: the choice lasts until the page is reloaded
  }
}

let current = read(KEY);
connectProfileStore(() => current, () => setProfileId(""));

/** Profile id sent with dictation ("" = none: dictation works exactly as without profiles). */
export function getProfileId() {
  return current;
}

export function setProfileId(id) {
  current = id || "";
  write(KEY, current);
  listeners.forEach((fn) => fn(current));
}

export function onProfileChange(fn) {
  listeners.add(fn);
  return () => listeners.delete(fn);
}

/** Forget a stored profile the backend no longer has (database reset), so dictation never fails on it. */
export async function checkProfile() {
  const id = current;
  if (!id) return;
  try {
    await api.voiceProfile(id);
  } catch (err) {
    if (err.code === "VOICE_PROFILE_NOT_FOUND" && current === id) setProfileId("");
  }
}

export function enrollmentSkipped() {
  return read(SKIP_KEY) === "1";
}

export function skipEnrollment() {
  write(SKIP_KEY, "1");
  listeners.forEach((fn) => fn(current));
}
