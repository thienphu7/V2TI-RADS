// What the exam bars of several systems share: a field in words, and what a click on a category does.
import { lesionSection } from "../workspace/layout.js";

// a code this page has no text for (a newer server): never shown as it is
export const UNKNOWN_NOTICE = "Có nhắc nhở khác của hệ thống; xem danh sách kiểm tra.";
const UNKNOWN_FIELD = "một mục chưa có tên";

/** A field path in words: "Nốt 2 – Kích thước" for a lesion's field, never the path itself. */
export function fieldName(path, report, defs) {
  const m = /^nodules\.(\d+)\.(.+)$/.exec(path);
  if (m) {
    const section = lesionSection(defs);
    const label = defs.fields?.[`${section?.def_prefix ?? "nodule."}${m[2]}`]?.label;
    const n = report.nodules?.find((x) => x.id === Number(m[1]));
    if (!label) return UNKNOWN_FIELD;
    return n ? `${section?.tab ?? "Nốt"} ${n.index} – ${label}` : label;
  }
  return defs.fields?.[path]?.label ?? UNKNOWN_FIELD;
}

/** What a click on a category cell does: confirm a heard one, clear the physician's own, else set it. */
export function categoryClick(bar, code) {
  if (bar.stated?.status === "suggested" && bar.stated.value === code) return { set: code };
  if (bar.source === "physician" && bar.printed?.code === code) return { clear: true };
  return { set: code };
}
