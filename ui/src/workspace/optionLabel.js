import { fmtNum } from "../util.js";

/** A field value in words, from the options of its definition. */
export function optionLabel(def, value) {
  if (value === null || value === undefined) return "chưa xác định";
  if (Array.isArray(value)) return value.map((v) => optionLabel(def, v)).join(", ");
  if (typeof value === "object") return `${Object.values(value).filter((v) => v !== null).map(fmtNum).join(" × ")} mm`;
  if (typeof value === "boolean") return value ? "có" : "không";
  return def.options.find((o) => o.value === value)?.label || String(value);
}
