// Thin client for the local backend. Everything stays on this machine.
const BASE = "/api/v1";

export class ApiError extends Error {
  constructor(status, body) {
    super(body?.error?.message || `HTTP ${status}`);
    this.status = status;
    this.code = body?.error?.code || "HTTP_ERROR";
    this.details = body?.error?.details || {};
  }
}

// A 2xx whose body was cut off (server died, network dropped): the change may or may not be stored.
// Status 0, as for a request that got no answer.
const unreadable = () => new ApiError(0, { error: {
  code: "ANSWER_UNREADABLE", message: "Mất kết nối khi đang nhận trả lời từ máy chủ. Hãy kiểm tra lại rồi thử lại.",
} });

export const SIGNED_OUT_EVENT = "v2r:signed-out";

/**
 * One backend call. `body` is sent as JSON, or as it is (audio) when `binary` is set.
 * `seen`: the version of the case a change was made on; the backend refuses the change
 * (409 REPORT_CHANGED) when the case has moved on.
 */
async function request(method, path, body, { binary = false, seen } = {}) {
  const res = await fetch(BASE + path, {
    method,
    headers: {
      ...(body === undefined ? {} : { "Content-Type": binary ? "application/octet-stream" : "application/json" }),
      ...(seen === undefined ? {} : { "If-Match": `"${seen}"` }),
    },
    body: body === undefined || binary ? body : JSON.stringify(body),
  });
  if (res.status === 204) return null;
  const data = await res.json().catch(() => {
    if (res.ok) throw unreadable();
    return null;
  });
  // a 401 anywhere but the session check itself means the session ended: back to sign-in
  if (res.status === 401 && data?.error?.code === "NOT_AUTHENTICATED" && path !== "/auth/session") {
    window.dispatchEvent(new Event(SIGNED_OUT_EVENT));
  }
  if (!res.ok) throw new ApiError(res.status, data);
  return data;
}

const enc = encodeURIComponent;
const withForm = (path, form) => (form ? `${path}?form=${enc(form)}` : path);

export const api = {
  deployment: () => request("GET", "/deployment"),
  authPolicy: () => request("GET", "/auth/policy"),
  session: () => request("GET", "/auth/session"),
  signIn: (body) => request("POST", "/auth/session", body),
  signUp: (body) => request("POST", "/auth/users", body),
  signOut: () => request("DELETE", "/auth/session"),
  voiceConsent: () => request("GET", "/consents/voice"),
  decideVoiceConsent: (body) => request("POST", "/consents/voice", body),
  reports: (form) => request("GET", withForm("/reports", form)),
  report: (id) => request("GET", `/reports/${id}`),
  createReport: (body) => request("POST", "/reports", body),
  updateReport: (id, body, seen) => request("PATCH", `/reports/${id}`, body, { seen }),
  // a restored line is read with the physician's voice profile, like dictation
  addSegment: (id, text) => withProfile((profile_id) =>
    request("POST", `/reports/${id}/transcript-segments`, { text, profile_id })),
  deleteSegment: (id, segId, seen) => request("DELETE", `/reports/${id}/transcript-segments/${segId}`, undefined, { seen }),
  // noduleAnchor: the anchor of the nodule shown under this path, so a stale screen cannot
  // edit another nodule after renumbering (409 NODULE_MOVED)
  setOverride: (id, path, value, unknown = false, noduleAnchor = null, seen = undefined) =>
    request("PUT", `/reports/${id}/overrides/${enc(path)}`, { value, unknown, nodule_anchor: noduleAnchor }, { seen }),
  clearOverride: (id, path, noduleAnchor = null, seen = undefined) =>
    request("DELETE", `/reports/${id}/overrides/${enc(path)}${noduleAnchor ? `?nodule_anchor=${enc(noduleAnchor)}` : ""}`, undefined, { seen }),
  addNodule: (id) => request("POST", `/reports/${id}/nodules`),
  confirm: (id, kind, seen) => request("POST", `/reports/${id}/confirmations`, { kind }, { seen }),
  editSection: (id, key, text, seen) => request("PUT", `/reports/${id}/section-edits/${key}`, { text }, { seen }),
  restoreSection: (id, key, seen) => request("DELETE", `/reports/${id}/section-edits/${key}`, undefined, { seen }),
  // `seen` is required: a case is signed as it was read, never as it became since
  finalize: (id, seen) => request("POST", `/reports/${id}/finalization`, undefined, { seen }),
  reopen: (id, seen) => request("DELETE", `/reports/${id}/finalization`, undefined, { seen }),
  events: (id) => request("GET", `/reports/${id}/events`),
  markPrinted: (id, seen) => request("POST", `/reports/${id}/prints`, undefined, { seen }),
  patientReports: (patientId) => request("GET", `/patients/${patientId}/reports`),
  patients: () => request("GET", "/patients"),
  patientDirectory: () => request("GET", "/patient-directory"),
  // the PID goes in the body, not the URL, so it stays out of access logs (ADR 0008)
  lookupPatient: (pid) => request("POST", "/patients/lookup", { pid }),
  registerPatient: (body) => request("POST", "/patients", body),
  // the forms (RADS systems) a new report can be made with; `ready` says the UI can work with one
  forms: () => request("GET", "/forms"),
  templates: (form) => request("GET", withForm("/templates", form)),
  createTemplate: (body) => request("POST", "/templates", body),
  updateTemplate: (id, body) => request("PUT", `/templates/${id}`, body),
  deleteTemplate: (id) => request("DELETE", `/templates/${id}`),
  // the fields and findings layout of one form (a report's form_id); the default form when absent
  fieldDefinitions: (form) => request("GET", withForm("/field-definitions", form)),
  reportHeader: () => request("GET", "/report-header"),
  engines: () => request("GET", "/asr/engines"),
  setEngine: (mode) => request("PUT", "/asr/active-engine", { mode }),
  voiceProfiles: () => request("GET", "/voice-profiles"),
  voiceProfile: (id) => request("GET", `/voice-profiles/${enc(id)}`),
  createVoiceProfile: (name) => request("POST", "/voice-profiles", { name }),
  addVoiceVariant: (id, body) => request("POST", `/voice-profiles/${enc(id)}/variants`, body),
  removeVoiceVariant: (id, variantId) => request("DELETE", `/voice-profiles/${enc(id)}/variants/${enc(variantId)}`),
  enrollmentScript: () => request("GET", "/voice-enrollment/script"),
  // one reading as 16 kHz mono PCM16; decoded in memory with the loaded engine, never stored
  analyseEnrollment: (version, pcm) =>
    request("POST", `/voice-enrollment/analysis?script_version=${enc(version)}`, pcm, { binary: true }),
};

/** Run a request with the account's profile; one the backend no longer has, or no longer allows (consent withdrawn), is dropped, never an error. */
async function withProfile(send) {
  const id = profileIdGetter();
  try {
    return await send(id || null);
  } catch (err) {
    if (!id || !PROFILE_GONE.includes(err.code)) throw err;
    profileIdReset();
    return send(null);
  }
}

const PROFILE_GONE = ["VOICE_PROFILE_NOT_FOUND", "VOICE_CONSENT_REQUIRED"];

// set by audio/voiceProfile.js (kept out of this module's imports to avoid a cycle)
let profileIdGetter = () => "";
let profileIdReset = () => {};
export function connectProfileStore(getter, reset) {
  profileIdGetter = getter;
  profileIdReset = reset;
}

/** `query`: which dictation this is and where it stands (audio/link.js). */
export function dictationUrl(reportId, query) {
  const proto = location.protocol === "https:" ? "wss:" : "ws:";
  const profile = profileIdGetter();
  const params = new URLSearchParams(profile ? { ...query, profile_id: profile } : query);
  return `${proto}//${location.host}${BASE}/reports/${reportId}/dictation?${params}`;
}
