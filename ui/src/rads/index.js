// The reporting systems the app knows: the only list. To add one, write its folder next to this file
// (system.js: texts, form, levels) and add it to RADS_SYSTEMS here and to panels.jsx.
//
// `live` in a system is the fallback when the server has not said which forms
// are ready (TI-RADS only); liveSystems() derives it from GET /forms. A system that is not live is shown as
// "in development" and no case can be opened for it. `forms` lists the backend form packs of a system
// (data/forms/<form_id>, ADR 0012: one id per standard version); a report's form_id is one of them. Reports
// made before forms existed carry none and are TI-RADS.
import birads from "./birads/system.js";
import lirads from "./lirads/system.js";
import lungrads from "./lungrads/system.js";
import orads from "./orads/system.js";
import pirads from "./pirads/system.js";
import tirads from "./tirads/system.js";

/** In the order they are offered. Lung-RADS stays the first with a category of the exam: a history row of an
 *  older server names no form, and only Lung-RADS had such a category then (rowLevel, TONES). */
export const RADS_SYSTEMS = [tirads, lungrads, pirads, birads, lirads, orads];

export const DEFAULT_RADS = tirads.id;
const DEFAULT_FORM = tirads.forms[0];

/** The form a new case of this system is opened with, if it has one: its template's, else the first the server
 *  offers (`offered`, from liveSystems), else its first pack. */
export function formOf(system, template = null) {
  return template?.form_id ?? system?.offered?.[0] ?? system?.forms?.[0];
}

/** The version of the standard a report was made with ("v2022"). */
export function versionOf(report) {
  const system = radsOf(report);
  return system.versions?.[report?.form_id] ?? system.version;
}

/** The templates of a system: a template names its form; one without a form is TI-RADS. */
export function templatesOf(templates, system) {
  return templates.filter((t) => system.forms.includes(t.form_id || DEFAULT_FORM));
}

/** Whether the physician can make and edit templates for this report's system in the app. */
export function templatesEditable(report) {
  return radsOf(report).customTemplates === true;
}

/** What a lesion of this report is called in a sentence. */
export const lesionNoun = (report) => radsOf(report).lesion ?? "nốt";

/** The system of a report (by its form_id; TI-RADS when it has none), or of a system id. */
export function radsOf(reportOrId) {
  const found = typeof reportOrId === "string"
    ? RADS_SYSTEMS.find((s) => s.id === reportOrId)
    : RADS_SYSTEMS.find((s) => s.forms.includes(reportOrId?.form_id));
  return found || RADS_SYSTEMS.find((s) => s.id === DEFAULT_RADS);
}

/** Every system with `live` from GET /forms: live when one of its forms is listed with `ready: true`; `offered`:
 *  those forms in the server's order; `version`: that of the first.
 *  When the answer is unusable (request failed, or a server from before `ready`), TI-RADS only. */
export function liveSystems(forms) {
  const known = Array.isArray(forms) && forms.some((f) => f && typeof f === "object" && "ready" in f);
  const ready = known ? forms.filter((f) => f?.ready === true).map((f) => f.id) : [];
  return RADS_SYSTEMS.map((s) => {
    const offered = ready.filter((id) => s.forms.includes(id));
    return {
      ...s, offered, version: s.versions?.[offered[0]] ?? s.version,
      live: known ? offered.length > 0 : s.id === DEFAULT_RADS,
    };
  });
}

const TONES = Object.assign({}, ...RADS_SYSTEMS.map((s) => s.tones).reverse()); // the first system wins

/** Colour step ("0"–"5") of a level: from the tones of its system, else its number ("TR4"). `system` is
 *  needed only where two systems use the same code. */
export function levelTone(level, system) {
  if (!level) return "0";
  return system?.tones?.[level] ?? TONES[level] ?? level.replace(/\D/g, "");
}

/** The level a case-list or history row shows: the exam category (with " S"), else the highest TI-RADS level. */
export function rowLevel(row) {
  if (row?.category) {
    // a history row of an older server has no form_id: the first system that gives the exam a category
    const own = radsOf(row);
    const system = own.examCategory ? own : RADS_SYSTEMS.find((s) => s.examCategory);
    return { text: `${row.category}${row.s ? " S" : ""}`, system: system.id, tone: levelTone(row.category, system) };
  }
  return row?.highest_tr ? { text: row.highest_tr, system: DEFAULT_RADS, tone: levelTone(row.highest_tr) } : null;
}

/** The level of one lesion ({ tr, provisional, label }), from the system of its report; without the report,
 *  from the first system that knows the lesion's result. */
export function lesionLevel(lesion, report = null) {
  const own = report?.form_id && radsOf(report).lesionLevel?.(lesion);
  if (own) return own;
  for (const s of RADS_SYSTEMS) {
    const level = s.id === DEFAULT_RADS ? null : s.lesionLevel?.(lesion);
    if (level) return level;
  }
  return tirads.lesionLevel(lesion);
}

/** The order name of a new case: that of its template's form, where the forms of a system differ. */
export function orderOf(system, template = null) {
  return system?.orders?.[formOf(system, template)] ?? system?.order ?? "";
}

/** The new-case form with another template: the order name follows unless the physician typed another. */
export function switchTemplate(form, id, templates) {
  const system = radsOf(form.rads);
  const find = (x) => templates.find((t) => t.id === x) ?? null;
  const typed = form.order_name && form.order_name !== orderOf(system, find(form.template));
  return { ...form, template: id, order_name: typed ? form.order_name : orderOf(system, find(id)) };
}

/** The new-case form after choosing a system (or re-checking the current one): the template stays when it
 *  belongs to that system, else its first template (null when it has none); the order name follows the
 *  system unless the physician typed another. */
export function switchSystem(form, systemId, templates) {
  const prev = radsOf(form.rads);
  const next = radsOf(systemId);
  const own = templatesOf(templates, next);
  const template = own.some((t) => t.id === form.template) ? form.template : own[0]?.id ?? null;
  const find = (x) => templates.find((t) => t.id === x) ?? null;
  const typed = form.order_name && form.order_name !== orderOf(prev, find(form.template));
  return { ...form, rads: next.id, template, order_name: typed ? form.order_name : orderOf(next, find(template)) };
}

/** Where a new-case form must move once the server has said which systems are live (`systems`, from
 *  liveSystems; null while unanswered): null to stay, else the first live system. */
export function systemToMoveTo(chosen, systems) {
  if (!systems || systems.some((s) => s.id === chosen && s.live)) return null;
  return systems.find((s) => s.live)?.id ?? null;
}
