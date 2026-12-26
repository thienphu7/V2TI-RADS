// A change is saved only on what the physician was looking at. The version of the case moves with
// every dictated line and AI answer, so a newer version alone is no reason to stop: the change is
// sent again when the part it rests on is still the same, and refused when that part differs.
import { sameValue } from "../util.js";

/** The part of the case a change rests on now differs from what was on the screen. */
export class StaleEditError extends Error {
  constructor(latest) {
    super("Nội dung vừa được thay đổi ở nơi khác.");
    this.code = "STALE_EDIT";
    this.latest = latest;
  }
}

/**
 * Save a change made on a screen that showed `was`.
 * current: () => the newest case view this page has; reload: () => promise of the stored one;
 * read: view => the part the change rests on; send: version => the request.
 */
export async function saveOnSeen({ current, reload, read, was, send, tries = 4 }) {
  let view = current();
  for (let left = tries; ; left -= 1) {
    if (!sameValue(read(view), was)) throw new StaleEditError(view);
    try {
      return await send(view.version);
    } catch (err) {
      if (err.code !== "REPORT_CHANGED") throw err;
      view = await reload();
      if (left <= 1) throw new StaleEditError(view);
    }
  }
}

/** Text of a report section, as shown and as its editor opens it. */
export function sectionText(sec) {
  return sec.lines.map((l) => "  ".repeat(l.indent) + l.spans.map((s) => s.text).join("")).join("\n");
}

const nodulePrefix = (path) => /^nodules\.\d+\./.exec(path)?.[0] ?? null;

/** What each kind of change rests on, as `read` functions. */
export const rests = {
  /** One field, and which nodule its number stands for. */
  field: (path) => (r) => {
    const prefix = nodulePrefix(path);
    const nodule = prefix && r.nodules.find((n) => `nodules.${n.id}.` === prefix);
    return [r.status, r.fields[path]?.value, r.fields[path]?.status, nodule?.anchor];
  },
  /** Everything known of a nodule, for its removal. */
  nodule: (nid) => (r) => [r.status, r.nodules.find((n) => n.id === nid)?.anchor,
    Object.entries(r.fields).filter(([p]) => p.startsWith(`nodules.${nid}.`)).map(([p, f]) => [p, f.value])],
  suggestions: (r) => [r.status, Object.values(r.fields).filter((f) => f.status === "suggested").map((f) => [f.path, f.value])],
  defaults: (r) => [r.status, r.report.defaults_in_use],
  section: (key) => (r) => [r.status, sectionText(r.report.sections.find((s) => s.key === key))],
  history: (r) => [r.status, r.patient.history],
  template: (r) => [r.status, r.template_id],
  signatory: (key) => (r) => [r.status, r[key]],
  segment: (segId) => (r) => [r.status, r.transcript.find((s) => s.id === segId)?.text],
  /** Signing, reopening and printing rest on the whole case: the exact version. */
  all: (r) => r.version,
};
