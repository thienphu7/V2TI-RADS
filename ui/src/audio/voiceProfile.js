// The voice profile the signed-in physician dictates with (made by the enrollment reading).
// A profile belongs to an account, not to a browser (ADR 0009): the backend says which one it is
// and whether the physician agreed to its use, so a shared workstation never mixes two people's
// profiles. Only the choice to skip the reminder is kept in this browser, per account.
import { api, connectProfileStore } from "../api.js";
import { sessionUser } from "../auth.js";

export const PROFILE_NAME = "Hồ sơ giọng";
const SKIP_KEY = "v2t-voice-enroll-skip";
const listeners = new Set();
let state = { id: "", consented: false };

function set(next) {
  state = next;
  listeners.forEach((fn) => fn());
}

connectProfileStore(() => getProfileId(), () => set({ ...state, id: "" }));

/** The account's profile, with or without consent: it can always be read and cleared. */
export function ownProfileId() {
  return state.id;
}

/** Profile id sent with dictation; "" without consent or profile: dictation then works as without profiles. */
export function getProfileId() {
  return state.consented ? state.id : "";
}

export function setProfileId(id) {
  set({ ...state, id: id || "" });
}

/** Whether the physician agreed to the `voice_profile` purpose: needed to read the script and to dictate with a profile. */
export function voiceConsented() {
  return state.consented;
}

export function onProfileChange(fn) {
  listeners.add(fn);
  return () => listeners.delete(fn);
}

/** Ask the backend for this account's consent and profile. If it cannot say, dictation goes on without a profile. */
export async function syncProfile() {
  try {
    const [consent, profiles] = await Promise.all([api.voiceConsent(), api.voiceProfiles()]);
    const own = profiles.find((p) => p.name === PROFILE_NAME) || profiles[0];
    set({ id: own?.id || "", consented: consent.status.voice_profile === "granted" });
  } catch {
    set({ id: "", consented: false });
  }
}

function skipKey() {
  return `${SKIP_KEY}:${sessionUser()?.id || ""}`;
}

export function enrollmentSkipped() {
  try {
    return localStorage.getItem(skipKey()) === "1";
  } catch {
    return false;
  }
}

export function skipEnrollment() {
  try {
    localStorage.setItem(skipKey(), "1");
  } catch {
    // storage refused: the reminder comes back after a reload
  }
  listeners.forEach((fn) => fn());
}
