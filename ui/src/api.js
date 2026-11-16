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

export const SIGNED_OUT_EVENT = "v2t:signed-out";

async function request(method, path, body) {
  const res = await fetch(BASE + path, {
    method,
    headers: body === undefined ? {} : { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (res.status === 204) return null;
  const data = await res.json().catch(() => null);
  // a 401 anywhere but the session check itself means the session ended: back to sign-in
  if (res.status === 401 && data?.error?.code === "NOT_AUTHENTICATED" && path !== "/auth/session") {
    window.dispatchEvent(new Event(SIGNED_OUT_EVENT));
  }
  if (!res.ok) throw new ApiError(res.status, data);
  return data;
}

const enc = encodeURIComponent;

export const api = {
  authPolicy: () => request("GET", "/auth/policy"),
  session: () => request("GET", "/auth/session"),
  signIn: (body) => request("POST", "/auth/session", body),
  signUp: (body) => request("POST", "/auth/users", body),
  signOut: () => request("DELETE", "/auth/session"),
  voiceConsent: () => request("GET", "/consents/voice"),
  decideVoiceConsent: (body) => request("POST", "/consents/voice", body),
  reports: () => request("GET", "/reports"),
  report: (id) => request("GET", `/reports/${id}`),
  createReport: (body) => request("POST", "/reports", body),
  updateReport: (id, body) => request("PATCH", `/reports/${id}`, body),
  // typed and corrected lines are read with the physician's voice profile, like dictation
  addSegment: (id, text) => withProfile((profile_id) =>
    request("POST", `/reports/${id}/transcript-segments`, { text, profile_id })),
  editSegment: (id, segId, text) => withProfile((profile_id) =>
    request("PATCH", `/reports/${id}/transcript-segments/${segId}`, { text, profile_id })),
  deleteSegment: (id, segId) => request("DELETE", `/reports/${id}/transcript-segments/${segId}`),
  // noduleAnchor: the anchor of the nodule shown under this path, so a stale screen cannot
  // edit another nodule after renumbering (409 NODULE_MOVED)
  setOverride: (id, path, value, unknown = false, noduleAnchor = null) =>
    request("PUT", `/reports/${id}/overrides/${enc(path)}`, { value, unknown, nodule_anchor: noduleAnchor }),
  clearOverride: (id, path, noduleAnchor = null) =>
    request("DELETE", `/reports/${id}/overrides/${enc(path)}${noduleAnchor ? `?nodule_anchor=${enc(noduleAnchor)}` : ""}`),
  addNodule: (id) => request("POST", `/reports/${id}/nodules`),
  confirm: (id, kind) => request("POST", `/reports/${id}/confirmations`, { kind }),
  editSection: (id, key, text) => request("PUT", `/reports/${id}/section-edits/${key}`, { text }),
  restoreSection: (id, key) => request("DELETE", `/reports/${id}/section-edits/${key}`),
  finalize: (id) => request("POST", `/reports/${id}/finalization`),
  reopen: (id) => request("DELETE", `/reports/${id}/finalization`),
  events: (id) => request("GET", `/reports/${id}/events`),
  markPrinted: (id) => request("POST", `/reports/${id}/prints`),
  patientReports: (patientId) => request("GET", `/patients/${patientId}/reports`),
  patients: () => request("GET", "/patients"),
  patientDirectory: () => request("GET", "/patient-directory"),
  // the PID goes in the body, not the URL, so it stays out of access logs (ADR 0008)
  lookupPatient: (pid) => request("POST", "/patients/lookup", { pid }),
  registerPatient: (body) => request("POST", "/patients", body),
  templates: () => request("GET", "/templates"),
  createTemplate: (body) => request("POST", "/templates", body),
  updateTemplate: (id, body) => request("PUT", `/templates/${id}`, body),
  deleteTemplate: (id) => request("DELETE", `/templates/${id}`),
  fieldDefinitions: () => request("GET", "/field-definitions"),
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
  analyseEnrollment: async (version, pcm) => {
    const res = await fetch(`${BASE}/voice-enrollment/analysis?script_version=${enc(version)}`, {
      method: "POST",
      headers: { "Content-Type": "application/octet-stream" },
      body: pcm,
    });
    const data = await res.json().catch(() => null);
    if (!res.ok) throw new ApiError(res.status, data);
    return data;
  },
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

export function dictationUrl(reportId) {
  const proto = location.protocol === "https:" ? "wss:" : "ws:";
  const profile = profileIdGetter();
  const query = profile ? `?profile_id=${enc(profile)}` : "";
  return `${proto}//${location.host}${BASE}/reports/${reportId}/dictation${query}`;
}
