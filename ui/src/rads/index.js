// The reporting systems the app knows. `live` here is the fallback when the server has not said which forms
// are ready (TI-RADS only); liveSystems() derives it from GET /forms. A system that is not live is shown as
// "in development" and no case can be opened for it. `forms` lists the backend form packs of a system
// (data/forms/<form_id>, ADR 0012: one id per standard version); a report's form_id is one of them. Reports
// made before forms existed carry none and are TI-RADS.

export const RADS_SYSTEMS = [
  {
    id: "tirads", forms: ["tirads-acr-2017"], name: "TI-RADS", standard: "ACR TI-RADS", version: "2017",
    modality: "Siêu âm", exam: "Tuyến giáp", live: true, customTemplates: true,
    scores: "Từng nốt: điểm 5 nhóm đặc điểm, mức TR1–TR5, chỉ định chọc hút hoặc theo dõi",
    example: "Nhân thùy phải, giảm âm…",
    order: "Siêu âm tuyến giáp và hạch vùng cổ", diagnosis: "VD: Theo dõi bướu nhân tuyến giáp",
  },
  {
    id: "pirads", forms: [], name: "PI-RADS", standard: "ACR–ESUR PI-RADS", version: "v2.1",
    modality: "MRI", exam: "Tuyến tiền liệt", live: false,
    scores: "Từng tổn thương: PI-RADS 1–5 theo vùng ngoại vi hoặc vùng chuyển tiếp",
    example: "Vùng ngoại vi trái, hạn chế khuếch tán…",
  },
  {
    id: "lungrads", forms: ["lungrads-2022"], name: "Lung-RADS", standard: "ACR Lung-RADS", version: "v2022",
    modality: "CT liều thấp", exam: "Sàng lọc ung thư phổi", live: false,
    scores: "Cả lần chụp: mức 0–4X, so sánh với phim trước",
    example: "Nốt đặc thùy trên phổi phải, 7 mm…",
    order: "CT liều thấp sàng lọc ung thư phổi", diagnosis: "VD: Sàng lọc ung thư phổi ở người nguy cơ cao",
  },
];

/** Systems considered for later: shown on the landing page as planned, never offered for a case. */
export const PLANNED_SYSTEMS = [
  {
    id: "birads", name: "BI-RADS", standard: "ACR BI-RADS", version: "Atlas 2013",
    modality: "Nhũ ảnh, siêu âm, MRI", exam: "Vú", planned: true,
    scores: "Từng tổn thương và cả lần khám: BI-RADS 0–6, mức 4 chia 4A/4B/4C",
  },
  {
    id: "lirads", name: "LI-RADS", standard: "ACR LI-RADS", version: "CT/MRI v2018",
    modality: "CT, MRI, siêu âm", exam: "Gan", planned: true,
    scores: "Từng tổn thương ở người có nguy cơ ung thư gan: LR-1 đến LR-5, LR-M",
  },
  {
    id: "orads", name: "O-RADS", standard: "ACR O-RADS", version: "US v2022",
    modality: "Siêu âm, MRI", exam: "Buồng trứng, phần phụ", planned: true,
    scores: "Khối phần phụ: O-RADS 0–5 theo nguy cơ ác tính",
  },
];

export const DEFAULT_RADS = "tirads";
const DEFAULT_FORM = "tirads-acr-2017";

/** The form a new case of this system is opened with (its first pack), if it has one. */
export function formOf(system) {
  return system?.forms?.[0];
}

/** The templates of a system: a template names its form; one without a form is TI-RADS. */
export function templatesOf(templates, system) {
  return templates.filter((t) => system.forms.includes(t.form_id || DEFAULT_FORM));
}

/** Whether the physician can make and edit templates for this report's system in the app. Lung-RADS
 *  templates are the form pack's (read-only on the server), so a Lung-RADS case only picks one. */
export function templatesEditable(report) {
  return radsOf(report).customTemplates === true;
}

/** The system of a report (by its form_id; TI-RADS when it has none), or of a system id. */
export function radsOf(reportOrId) {
  const found = typeof reportOrId === "string"
    ? RADS_SYSTEMS.find((s) => s.id === reportOrId)
    : RADS_SYSTEMS.find((s) => s.forms.includes(reportOrId?.form_id));
  return found || RADS_SYSTEMS.find((s) => s.id === DEFAULT_RADS);
}

/** Every system with `live` from GET /forms: live when one of its forms is listed with `ready: true`.
 *  When the answer is unusable (request failed, or a server from before `ready`), TI-RADS only. */
export function liveSystems(forms) {
  const known = Array.isArray(forms) && forms.some((f) => f && typeof f === "object" && "ready" in f);
  const ready = new Set(known ? forms.filter((f) => f?.ready === true).map((f) => f.id) : []);
  return RADS_SYSTEMS.map((s) => ({
    ...s, live: known ? s.forms.some((id) => ready.has(id)) : s.id === DEFAULT_RADS,
  }));
}

// Lung-RADS categories on the colour scale of the TI-RADS levels (0: neutral … 4B/4X: highest)
const LUNG_TONES = { 0: "0", 1: "1", 2: "2", 3: "3", "4A": "4", "4B": "5", "4X": "5" };

/** Colour step ("0"–"5") of a level: a TI-RADS level ("TR4") by its number, a Lung-RADS category by suspicion. */
export function levelTone(level) {
  if (!level) return "0";
  return LUNG_TONES[level] ?? level.replace(/\D/g, "");
}

/** The level a case-list or history row shows: the Lung-RADS category (with " S"), else the highest TI-RADS level. */
export function rowLevel(row) {
  if (row?.category) {
    return { text: `${row.category}${row.s ? " S" : ""}`, system: "lungrads", tone: levelTone(row.category) };
  }
  return row?.highest_tr ? { text: row.highest_tr, system: "tirads", tone: levelTone(row.highest_tr) } : null;
}

/** The new-case form after choosing a system (or re-checking the current one): the template stays when it
 *  belongs to that system, else its first template (null when it has none); the order name follows the
 *  system unless the physician typed another. */
export function switchSystem(form, systemId, templates) {
  const prev = radsOf(form.rads);
  const next = radsOf(systemId);
  const own = templatesOf(templates, next);
  const template = own.some((t) => t.id === form.template) ? form.template : own[0]?.id ?? null;
  const typed = form.order_name && form.order_name !== prev.order;
  return { ...form, rads: next.id, template, order_name: typed ? form.order_name : next.order ?? "" };
}

/** Where a new-case form must move once the server has said which systems are live (`systems`, from
 *  liveSystems; null while unanswered): null to stay, else the first live system. */
export function systemToMoveTo(chosen, systems) {
  if (!systems || systems.some((s) => s.id === chosen && s.live)) return null;
  return systems.find((s) => s.live)?.id ?? null;
}
