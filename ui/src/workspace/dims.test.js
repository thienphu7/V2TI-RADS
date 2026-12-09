// The size control: the axes a field definition declares, or the three TI-RADS axes.
import assert from "node:assert/strict";
import { test } from "node:test";
import { dimsAxes, nextDims } from "./dims.js";

test("a size without declared axes keeps the three TI-RADS axes", () => {
  assert.deepEqual(dimsAxes({ kind: "dims", unit: "mm" }).map((a) => [a.key, a.label]),
    [["length_mm", "D"], ["width_mm", "R"], ["ap_mm", "C"]]);
  assert.deepEqual(dimsAxes({ kind: "dims", axes: [] }).map((a) => a.key), ["length_mm", "width_mm", "ap_mm"]);
  assert.deepEqual(dimsAxes(undefined).map((a) => a.key), ["length_mm", "width_mm", "ap_mm"]);
});

test("declared axes are drawn as the server names them", () => {
  const def = { kind: "dims", axes: [{ key: "long_mm", label: "Dài" }, { key: "short_mm", label: "Ngắn" }] };
  assert.deepEqual(dimsAxes(def), def.axes);
});

test("a TI-RADS edit sends the same three keys as before", () => {
  const axes = dimsAxes({});
  assert.deepEqual(nextDims(axes, { length_mm: 12, width_mm: 8 }, "ap_mm", "6.5"),
    { length_mm: 12, width_mm: 8, ap_mm: 6.5 });
  assert.deepEqual(Object.keys(nextDims(axes, null, "length_mm", "3")), ["length_mm", "width_mm", "ap_mm"]);
  assert.deepEqual(nextDims(axes, { length_mm: 12, width_mm: 8, ap_mm: 6 }, "width_mm", ""),
    { length_mm: 12, width_mm: null, ap_mm: 6 });
});

test("a Lung size sends only its own axes", () => {
  const axes = [{ key: "long_mm", label: "Dài" }, { key: "short_mm", label: "Ngắn" }];
  assert.deepEqual(nextDims(axes, { long_mm: 7.2 }, "short_mm", "5"), { long_mm: 7.2, short_mm: 5 });
  // a stray key from another layout is not sent back
  assert.deepEqual(nextDims(axes, { long_mm: 7, length_mm: 9 }, "long_mm", ""), { long_mm: null, short_mm: null });
});
