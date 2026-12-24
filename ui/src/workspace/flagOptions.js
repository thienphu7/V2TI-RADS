// A flag is one button, "Có" or "Không ghi": for most findings "no" says the same as nothing. Where "no" is
// a finding of its own the server marks the field `yes_no`, and both answers are offered.

/** The answers of such a flag as [{ value, label }]; null for any other field. */
export function yesNoOptions(def) {
  return def?.kind === "flag" && def.yes_no ? [{ value: true, label: "Có" }, { value: false, label: "Không" }] : null;
}
