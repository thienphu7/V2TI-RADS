// The size control of a `dims` field: the axes its field definition declares (`axes`, e.g. Lung-RADS long and
// short axis), or the three TI-RADS axes when it declares none.

const DEFAULT_AXES = [
  { key: "length_mm", label: "D" },
  { key: "width_mm", label: "R" },
  { key: "ap_mm", label: "C" },
];

/** The axes to draw, as [{ key, label }]. */
export function dimsAxes(def) {
  return Array.isArray(def?.axes) && def.axes.length ? def.axes : DEFAULT_AXES;
}

/** The value sent after one axis was edited: every axis of the control (missing ones null), nothing else. */
export function nextDims(axes, value, key, text) {
  const next = {};
  for (const a of axes) next[a.key] = value?.[a.key] ?? null;
  next[key] = text === "" ? null : Number(text);
  return next;
}
