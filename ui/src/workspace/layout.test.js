// The findings column drawn from the server's layout (GET /field-definitions → layout).
// Run with `npm test` (node --test, no extra dependency).
import assert from "node:assert/strict";
import { test } from "node:test";
import { findingTabs, rowShows, sectionRows, stripLesionName, tabFor } from "./layout.js";

// a trimmed copy of the TI-RADS layout the server sends (backend/app/domain/findings/layout.py)
const defs = {
  layout: {
    sections: [
      { id: "gland", tab: "Tuyến giáp", short: "TG", title: "Nhu mô tuyến giáp", prefixes: ["gland."],
        rows: [{ path: "gland.right_lobe" }, { path: "gland.echotexture" }] },
      { id: "lesion", repeat: "nodules", def_prefix: "nodule.", tab: "Nốt", short: "N", add: "Thêm nốt",
        rows: [{ path: "lobe" }, { path: "composition" },
          { path: "predominant", show_if: [{ equals: { path: "composition", value: "mixed_cystic_solid" } }] }],
        non_mass: { tab: "Vùng KTK", short: "K", title: "Vùng không tạo khối", rows: [{ path: "kind" }, { path: "lobe" }] } },
      { id: "other", tab: "Hạch & khác", short: "H", prefixes: ["lymph.", "comparison", "postop.", "impression"],
        rows: [{ path: "lymph.right.status" },
          { path: "comparison", show_if: [{ template_kind: "follow_up" }, { has_value: "comparison" }] }] },
    ],
  },
};

const report = {
  nodules: [
    { id: 3, index: 1, assessment: { tr_level: "TR4", tr_status: "complete" } },
    { id: 1001, index: 2, non_mass: true, assessment: { tr_level: null, tr_status: "not_scored" } },
  ],
};

test("tabs follow the layout: fixed sections and one tab per lesion, in order", () => {
  const tabs = findingTabs(report, defs);
  assert.deepEqual(tabs.map((t) => [t.id, t.label, t.short]), [
    ["gland", "Tuyến giáp", "TG"], ["n3", "Nốt 1", "N1"], ["n1001", "Vùng KTK 2", "K2"], ["other", "Hạch & khác", "H"]]);
  assert.equal(tabs[1].tr, "TR4");
  assert.equal(tabs[1].provisional, false);
});

test("no layout yet: no tabs, no crash", () => {
  assert.deepEqual(findingTabs(report, null), []);
  assert.equal(tabFor("gland.right_lobe", null), null);
});

test("a path opens the tab of its section", () => {
  assert.equal(tabFor("gland.right_lobe", defs), "gland");
  assert.equal(tabFor("nodules.3.margin", defs), "n3");
  assert.equal(tabFor("lymph.left.status", defs), "other");
  assert.equal(tabFor("postop.bed", defs), "other");
  assert.equal(tabFor("history.radiation_exposure", defs), null);
  assert.equal(tabFor(null, defs), null);
});

test("lesion rows are the lesion's own paths and field definitions", () => {
  const s = defs.layout.sections[1];
  const rows = sectionRows(s, { fields: {}, lesion: report.nodules[0] });
  assert.deepEqual(rows, [{ path: "nodules.3.lobe", key: "nodule.lobe" }, { path: "nodules.3.composition", key: "nodule.composition" }]);
});

test("the predominant part shows only on a mixed nodule", () => {
  const s = defs.layout.sections[1];
  const fields = { "nodules.3.composition": { value: "mixed_cystic_solid" } };
  assert.ok(sectionRows(s, { fields, lesion: report.nodules[0] }).some((r) => r.path === "nodules.3.predominant"));
  // another nodule's composition does not count
  assert.ok(!sectionRows(s, { fields, lesion: { id: 4, index: 3 } }).some((r) => r.key === "nodule.predominant"));
});

test("a non-mass lesion gets its own rows", () => {
  const s = defs.layout.sections[1];
  assert.deepEqual(sectionRows(s, { fields: {}, lesion: report.nodules[1] }).map((r) => r.path),
    ["nodules.1001.kind", "nodules.1001.lobe"]);
});

test("comparison shows on a follow-up template or once it has a value", () => {
  const row = defs.layout.sections[2].rows[1];
  assert.equal(rowShows(row, { fields: {}, templateKind: "nodule" }), false);
  assert.equal(rowShows(row, { fields: {}, templateKind: "follow_up" }), true);
  assert.equal(rowShows(row, { fields: { comparison: { value: "Nốt giảm kích thước" } }, templateKind: "nodule" }), true);
  assert.equal(rowShows(row, { fields: { comparison: { value: "" } }, templateKind: "nodule" }), false);
});

test("checklist messages lose the lesion name under the lesion's tab", () => {
  assert.equal(stripLesionName("Nốt 2: chưa có kích thước.", defs), "chưa có kích thước.");
  assert.equal(stripLesionName("Vùng KTK 1: chưa rõ vị trí.", defs), "chưa rõ vị trí.");
  assert.equal(stripLesionName("Chưa đề cập hạch cổ phải.", defs), "Chưa đề cập hạch cổ phải.");
});

test("a Lung-RADS nodule's tab shows its category, never the TI-RADS level", () => {
  const lung = { nodules: [
    { id: 5, index: 1, lungrads: { category: "4A", complete: true }, assessment: { tr_level: null, tr_status: "not_scored" } },
    { id: 6, index: 2, lungrads: { category: null, complete: false }, assessment: { tr_level: null, tr_status: "not_scored" } },
  ] };
  const tabs = findingTabs(lung, defs).filter((t) => t.id.startsWith("n"));
  assert.deepEqual(tabs.map((t) => [t.tr, t.provisional]), [["4A", false], [null, false]]);
  // TI-RADS nodules carry lungrads: null and keep their level
  const ti = findingTabs({ nodules: [{ id: 3, index: 1, lungrads: null, assessment: { tr_level: "TR3", tr_status: "partial" } }] }, defs);
  assert.deepEqual([ti[1].tr, ti[1].provisional], ["TR3", true]);
});
