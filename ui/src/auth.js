// Who is signed in. The session itself is an HttpOnly cookie the browser sends on its own
// (REST and the dictation WebSocket); this store only mirrors GET /auth/session for the views.
import { useSyncExternalStore } from "react";
import { api, SIGNED_OUT_EVENT } from "./api.js";

const OUT = { status: "out", user: null, consentPending: false };
let state = { ...OUT, status: "loading" };
const listeners = new Set();

function set(next) {
  state = next;
  listeners.forEach((notify) => notify());
}

const signedIn = (session) => ({ status: "in", user: session.user, consentPending: session.consent_pending });

/** { status: "loading" | "in" | "out" | "error", user, consentPending } */
export function useSession() {
  return useSyncExternalStore(
    (notify) => {
      listeners.add(notify);
      return () => listeners.delete(notify);
    },
    () => state,
  );
}

/** The signed-in user, for code outside a component (null when signed out). */
export function sessionUser() {
  return state.user;
}

export async function loadSession() {
  try {
    set(signedIn(await api.session()));
  } catch (err) {
    set(err.status === 401 ? OUT : { ...OUT, status: "error" });
  }
}

export async function signIn(form) {
  set(signedIn(await api.signIn(form)));
}

export async function signUp(form) {
  set(signedIn(await api.signUp(form)));
}

export async function signOut() {
  await api.signOut().catch(() => {});
  set(OUT);
}

export function consentDecided() {
  set({ ...state, consentPending: false });
}

// any request answered 401 (session expired, signed out in another tab) returns to the sign-in page
window.addEventListener(SIGNED_OUT_EVENT, () => {
  if (state.status === "in") set(OUT);
});
