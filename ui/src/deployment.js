// What kind of deployment this is (GET /deployment): the online demo shows a banner, a feedback
// link, its own logo and a watermark on the printed report. Read once, before sign-in.
import { useSyncExternalStore } from "react";
import { api } from "./api.js";

let state = { demo: false, feedback_url: "" };
const listeners = new Set();
let loaded = false;

function load() {
  if (loaded) return;
  loaded = true;
  api.deployment()
    .then((d) => {
      state = { demo: Boolean(d?.demo), feedback_url: d?.feedback_url || "" };
      listeners.forEach((notify) => notify());
    })
    .catch(() => { loaded = false; }); // an older backend without the endpoint: no demo
}

/** { demo, feedback_url } */
export function useDeployment() {
  load();
  return useSyncExternalStore(
    (notify) => {
      listeners.add(notify);
      return () => listeners.delete(notify);
    },
    () => state,
  );
}
