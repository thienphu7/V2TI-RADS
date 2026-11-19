// "Trợ lý ơi, nốt tiếp theo / nốt trước": which tab the physician lands on.
// Run with `npm test` (node --test, no extra dependency).
import assert from "node:assert/strict";
import { test } from "node:test";
import { stepNoduleTab } from "./noduleStep.js";

// Same shape as findingTabs(report): gland, one tab per nodule (`n<server id>`), then "other".
const tabs = (...ids) => [
  { id: "gland", label: "Tuyến giáp" },
  ...ids.map((id, i) => ({ id: `n${id}`, label: `Nốt ${i + 1}` })),
  { id: "other", label: "Hạch & khác" },
];

const target = (list, current, step) => stepNoduleTab(list, current, step)?.id ?? null;

test("next from nodule 1 goes to nodule 2", () => {
  assert.equal(target(tabs(3, 7), "n3", 1), "n7");
});

test("previous from nodule 2 goes to nodule 1", () => {
  assert.equal(target(tabs(3, 7), "n7", -1), "n3");
});

test("next from the last nodule and previous from the first stay put", () => {
  assert.equal(target(tabs(3, 7), "n7", 1), null);
  assert.equal(target(tabs(3, 7), "n3", -1), null);
});

test("from the gland tab, next goes to the first nodule and previous to the last", () => {
  assert.equal(target(tabs(3, 7, 9), "gland", 1), "n3");
  assert.equal(target(tabs(3, 7, 9), "gland", -1), "n9");
});

test("from the other tab, next goes to the first nodule and previous to the last", () => {
  assert.equal(target(tabs(3, 7, 9), "other", 1), "n3");
  assert.equal(target(tabs(3, 7, 9), "other", -1), "n9");
});

test("server ids with several digits work", () => {
  assert.equal(target(tabs(12, 105), "n12", 1), "n105");
  assert.equal(target(tabs(12, 105), "n105", -1), "n12");
});

test("non-nodule tabs are never selected", () => {
  const list = [
    { id: "gland", label: "Tuyến giáp" },
    { id: "nd", label: "nd" },
    { id: "n", label: "n" },
    { id: "nx1", label: "nx1" },
    { id: "other", label: "Hạch & khác" },
    { id: "lymph", label: "lymph" },
  ];
  for (const current of ["gland", "other", "nd", "lymph"]) {
    assert.equal(target(list, current, 1), null);
    assert.equal(target(list, current, -1), null);
  }
});

test("a report without nodules has nowhere to go", () => {
  assert.equal(target(tabs(), "gland", 1), null);
  assert.equal(target(tabs(), "gland", -1), null);
});
