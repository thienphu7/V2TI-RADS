// The exam bar of a system made from its form pack (ReportRead.result + field definitions' `result`): one cell
// per category, the printed one filled, the physician's marked, the computed one shown apart when it differs.
import { UNKNOWN_NOTICE, fieldName } from "../exam.js";

/** Everything the bar draws, or null for a report or form without `result`. */
export function packBar(report, defs) {
  const view = report?.result;
  const spec = defs?.result;
  if (!view || !spec?.categories?.length) return null;
  const { name } = spec;
  const texts = (view.notices ?? []).map((code) => spec.texts?.notices?.[code] ?? UNKNOWN_NOTICE);
  if (view.applicable === false) {
    return { name, applicable: false, banner: texts.join(" ") || `Không áp dụng ${name} cho trường hợp này.`, cells: [], notes: [], rulesVersion: view.rules_version ?? "" };
  }
  const stated = report.fields?.[spec.category_path];
  const physician = view.category_source === "physician";
  const perExam = spec.exam_category !== false && Boolean(spec.category_path);
  const cells = perExam ? spec.categories.map((c) => ({
    ...c,
    printed: c.code === view.category,
    physician: physician && c.code === view.category,
    computed: physician && view.computed_category !== view.category && c.code === view.computed_category,
    heard: stated?.status === "suggested" && stated.value === c.code,
  })) : []; // the standard gives a category to each lesion only
  const printed = cells.find((c) => c.printed) ?? null;
  const heard = printed ? null : cells.find((c) => c.heard); // nothing computed: the dictated one waits
  const review = (view.awaiting_review ?? []).map((id) => spec.texts?.awaiting_review?.[id]).filter(Boolean);
  return {
    name, applicable: true, banner: null, cells, printed, stated,
    categoryPath: spec.category_path,
    source: view.category_source ?? null,
    computedCode: view.computed_category ?? null,
    title: !perExam ? null : printed ? `${name} ${printed.code}` : heard ? `${name} ${heard.code}, chờ xác nhận` : `${name} chưa đủ dữ liệu`,
    management: view.management ?? null,
    awaitingReview: review.length > 0,
    notes: [
      ...(view.missing ?? []).map((path) => ({ kind: "missing", text: `${name} cần: ${fieldName(path, report, defs)}`, field: path })),
      ...texts.map((text) => ({ kind: "notice", text })),
      ...(review.length ? [{ kind: "review", text: `Kết quả dựa trên cách đọc chờ bác sĩ duyệt: ${review.join("; ")}.` }] : []),
    ],
    rulesVersion: view.rules_version ?? "",
  };
}

/** What is said of one lesion above its rows, or null when it was not scored by such a system,
 * or when the standard gives a lesion no category of its own (BI-RADS). */
export function packLesion(lesion, report, defs) {
  const own = lesion?.result;
  const spec = defs?.result;
  if (!own || !spec || !defs.fields?.["nodule.physician_category"] || report?.result?.applicable === false) return null;
  const mine = report.fields?.[`nodules.${lesion.id}.physician_category`];
  const said = mine?.status === "confirmed" && mine.value ? mine.value : null;
  const code = said ?? own.category ?? null;
  const row = spec.categories.find((c) => c.code === code);
  const none = own.complete ? "không xếp mức" : "chưa đủ dữ liệu";
  return {
    code,
    title: `${spec.name}: ${code ?? none}`,
    label: row?.label ?? null,
    physician: Boolean(said),
    computed: said && own.category && own.category !== said ? `Theo dữ liệu: ${own.category}` : null,
    management: (spec.exam_category === false && row?.management) || null,
    notes: (own.notices ?? []).map((c) => spec.texts?.notices?.[c] ?? UNKNOWN_NOTICE),
  };
}
