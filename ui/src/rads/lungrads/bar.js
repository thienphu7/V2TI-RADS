// The Lung-RADS exam bar (ReportRead.lungrads + field definitions' `lungrads`): one cell per category, the
// printed one filled, the physician's marked, the computed one shown apart when it differs; the S modifier;
// and reminders. Suggestions (0, S) are never applied here: the physician picks.
import { fmtDate } from "../../util.js";
import { lesionSection } from "../../workspace/layout.js";

/** Everything the bar draws, or null when the report or its form has no Lung-RADS (TI-RADS). */
export function lungBar(report, defs) {
  const view = report?.lungrads;
  const spec = defs?.lungrads;
  if (!view || !spec?.categories?.length) return null;
  const fields = report.fields ?? {};
  const stated = fields[spec.category_path];
  const physician = view.category_source === "physician";
  const heard = stated?.status === "suggested" ? stated.value : null;
  const cells = spec.categories.map((c) => ({
    ...c,
    printed: c.code === view.category,
    physician: physician && c.code === view.category,
    computed: physician && Boolean(view.computed_category) && view.computed_category !== view.category
      && c.code === view.computed_category,
    heard: heard === c.code,
  }));
  const printed = cells.find((c) => c.printed) ?? null;
  const sFs = fields[spec.s_path];
  const s = {
    on: Boolean(view.s), path: spec.s_path, fs: sFs,
    hint: Boolean(view.suggest_s) && !view.s, reasons: view.s_reasons ?? [],
  };
  const applicable = view.applicable !== false;
  const notes = [];
  if (applicable) {
    if (view.suggest_0 && view.category !== "0") {
      notes.push({ kind: "suggest_0", text: `Gợi ý xếp mức 0${reasons(view.zero_reasons)}. Bác sĩ tự chọn nếu đồng ý.` });
    }
    if (s.hint) notes.push({ kind: "suggest_s", text: `Gợi ý thêm S${reasons(view.s_reasons)}. Bác sĩ tự bật S nếu đồng ý.` });
    for (const path of view.missing ?? []) {
      notes.push({ kind: "missing", text: `Lung-RADS cần: ${fieldName(path, report, defs)}`, field: path });
    }
  }
  for (const text of view.notices ?? []) notes.push({ kind: "notice", text });
  return {
    applicable,
    banner: applicable ? null : "Không áp dụng Lung-RADS: bệnh nhân đã có chẩn đoán ung thư phổi (ACR, ghi chú 16).",
    categoryPath: spec.category_path,
    source: view.category_source ?? null,
    computedCode: view.computed_category ?? null,
    stated,
    cells,
    printed,
    title: printed ? `Lung-RADS ${printed.code}${s.on ? " S" : ""}` : "Lung-RADS chưa đủ dữ liệu",
    complete: view.complete !== false,
    s,
    recommendation: view.recommendation_text || null,
    followUp: followUpText(view.follow_up),
    notes,
    rulesVersion: view.rules_version || "",
  };
}

const reasons = (list) => (list?.length ? `: ${list.join("; ")}` : "");

/** A field path in words: "Nốt 2 – Kích thước" for a nodule's field, the path itself when unknown. */
function fieldName(path, report, defs) {
  const m = /^nodules\.(\d+)\.(.+)$/.exec(path);
  if (m) {
    const section = lesionSection(defs);
    const label = defs.fields?.[`${section?.def_prefix ?? "nodule."}${m[2]}`]?.label;
    const n = report.nodules?.find((x) => x.id === Number(m[1]));
    if (!label) return path;
    return n ? `${section?.tab ?? "Nốt"} ${n.index} – ${label}` : label;
  }
  return defs.fields?.[path]?.label ?? path;
}

/** What a click on a category cell does: confirm a heard one, clear the physician's own, else set it. */
export function categoryClick(bar, code) {
  if (bar.stated?.status === "suggested" && bar.stated.value === code) return { set: code };
  if (bar.source === "physician" && bar.printed?.code === code) return { clear: true };
  return { set: code };
}

/** The S value a click sends: a heard S is confirmed, otherwise S is switched. */
export function sClick(bar) {
  const fs = bar.s.fs;
  if (fs?.status === "suggested" && fs.value === true && bar.s.on) return true;
  return !bar.s.on;
}

/** The follow-up window in words, or null. */
export function followUpText(fu) {
  if (!fu) return null;
  const { months_min: min, months_max: max, earliest, latest } = fu;
  const months = min === null || min === undefined ? null
    : max === null || max === undefined || max === min ? `${min} tháng` : `${min}–${max} tháng`;
  const dates = earliest && latest ? `từ ${fmtDate(earliest)} đến ${fmtDate(latest)}`
    : earliest ? `từ ${fmtDate(earliest)}` : latest ? `trước ${fmtDate(latest)}` : null;
  if (!months && !dates) return null;
  return months ? `Chụp lại sau ${months}${dates ? ` (${dates})` : ""}` : `Chụp lại ${dates}`;
}
