// The Lung-RADS exam bar: which category is printed, computed or the physician's, what a click does,
// and the reminders under it. Synthetic data shaped like the API contract (ReportRead.lungrads).
import assert from "node:assert/strict";
import { test } from "node:test";
import { categoryClick, followUpText, lungBar, sClick } from "./lungrads.js";

const CODES = ["0", "1", "2", "3", "4A", "4B", "4X"];
const defs = {
  fields: {
    "nodule.size": { label: "Kích thước (trục dài x trục ngắn)", kind: "dims" },
    "nodule.attenuation": { label: "Đậm độ", kind: "choice" },
    "exam.prior_ct": { label: "Phim CLVT trước", kind: "choice" },
  },
  layout: { sections: [{ id: "nodule", repeat: "nodules", def_prefix: "nodule.", tab: "Nốt", rows: [] }] },
  lungrads: {
    category_path: "impression.category", s_path: "incidental.significant",
    categories: CODES.map((code) => ({ code, label: `Nhãn ${code}`, management: `Xử trí ${code}` })),
  },
};
const view = (over = {}) => ({
  applicable: true, category: "3", computed_category: "3", category_source: "computed", s: false, complete: true,
  recommendation: "ldct_6m", recommendation_text: "CLVT liều thấp sau 6 tháng.",
  follow_up: { months_min: 6, months_max: 6, earliest: null, latest: null },
  suggest_0: false, zero_reasons: [], suggest_s: false, s_reasons: [], missing: [], notices: [],
  rules: [], rules_version: "ACR-LungRADS-v2022", ...over,
});
const report = (lungrads, fields = {}) => ({ lungrads, fields, nodules: [{ id: 7, index: 1 }, { id: 9, index: 2 }] });

test("no bar for a TI-RADS report or a form without Lung-RADS categories", () => {
  assert.equal(lungBar(report(null), defs), null);
  assert.equal(lungBar({ fields: {}, nodules: [] }, defs), null);
  assert.equal(lungBar(report(view()), { ...defs, lungrads: undefined }), null);
  assert.equal(lungBar(report(view()), { ...defs, lungrads: { ...defs.lungrads, categories: [] } }), null);
  assert.equal(lungBar(report(view()), null), null);
});

test("one cell per category in the server's order; the printed one is filled", () => {
  const bar = lungBar(report(view()), defs);
  assert.deepEqual(bar.cells.map((c) => c.code), CODES);
  assert.deepEqual(bar.cells.filter((c) => c.printed).map((c) => c.code), ["3"]);
  assert.equal(bar.cells.some((c) => c.computed || c.physician), false);
  assert.equal(bar.printed.label, "Nhãn 3");
  assert.equal(bar.title, "Lung-RADS 3");
});

test("the physician's category is filled and marked, the computed one shown apart when it differs", () => {
  const bar = lungBar(report(view({ category: "4A", computed_category: "3", category_source: "physician" })), defs);
  const c = Object.fromEntries(bar.cells.map((x) => [x.code, x]));
  assert.ok(c["4A"].printed && c["4A"].physician && !c["4A"].computed);
  assert.ok(c["3"].computed && !c["3"].printed);
  // same as computed: nothing extra to show
  const same = lungBar(report(view({ category: "3", computed_category: "3", category_source: "physician" })), defs);
  assert.equal(same.cells.filter((x) => x.computed).length, 0);
  assert.ok(same.cells.find((x) => x.code === "3").physician);
});

test("no category yet: nothing filled", () => {
  const bar = lungBar(report(view({ category: null, computed_category: null, category_source: null, complete: false })), defs);
  assert.equal(bar.cells.some((c) => c.printed), false);
  assert.equal(bar.printed, null);
  assert.equal(bar.title, "Lung-RADS chưa đủ dữ liệu");
});

test("a click sets the physician's category; a click on the active one goes back to the computed one", () => {
  const computed = lungBar(report(view()), defs);
  assert.deepEqual(categoryClick(computed, "4B"), { set: "4B" });
  assert.deepEqual(categoryClick(computed, "3"), { set: "3" }); // confirming the computed one makes it the physician's
  const doctor = lungBar(report(view({ category: "4A", computed_category: "3", category_source: "physician" }),
    { "impression.category": { value: "4A", status: "confirmed", overridden: true } }), defs);
  assert.deepEqual(categoryClick(doctor, "4A"), { clear: true });
  assert.deepEqual(categoryClick(doctor, "3"), { set: "3" });
});

test("a category heard in the dictation is marked, and a click on it confirms it", () => {
  const bar = lungBar(report(view({ category: "4A", computed_category: "3", category_source: "physician" }),
    { "impression.category": { value: "4A", status: "suggested" } }), defs);
  assert.ok(bar.cells.find((c) => c.code === "4A").heard);
  assert.deepEqual(categoryClick(bar, "4A"), { set: "4A" });
});

test("S follows the report and a click toggles it; a heard S is confirmed first", () => {
  const off = lungBar(report(view()), defs);
  assert.equal(off.s.on, false);
  assert.equal(off.title, "Lung-RADS 3");
  assert.equal(sClick(off), true);
  const on = lungBar(report(view({ s: true }), { "incidental.significant": { value: true, status: "confirmed" } }), defs);
  assert.equal(on.title, "Lung-RADS 3 S");
  assert.equal(sClick(on), false);
  const heard = lungBar(report(view({ s: true }), { "incidental.significant": { value: true, status: "suggested" } }), defs);
  assert.equal(sClick(heard), true);
  assert.equal(on.s.path, "incidental.significant");
});

test("suggestions for 0 and S are reminders only, with their reasons", () => {
  const bar = lungBar(report(view({ suggest_0: true, zero_reasons: ["Nghi viêm nhiễm"], suggest_s: true,
    s_reasons: ["Vôi hóa mạch vành nặng"] })), defs);
  assert.equal(bar.s.on, false);
  assert.ok(bar.s.hint);
  assert.equal(bar.cells.find((c) => c.code === "0").printed, false);
  const kinds = bar.notes.map((n) => n.kind);
  assert.deepEqual(kinds, ["suggest_0", "suggest_s"]);
  assert.match(bar.notes[0].text, /mức 0.*Nghi viêm nhiễm/);
  assert.match(bar.notes[1].text, /S.*Vôi hóa mạch vành nặng/);
  // already chosen: no reminder
  const done = lungBar(report(view({ category: "0", suggest_0: true, s: true, suggest_s: true })), defs);
  assert.deepEqual(done.notes, []);
  assert.equal(done.s.hint, false);
});

test("missing fields are named, a nodule's with its number, and lead to the field", () => {
  const bar = lungBar(report(view({ missing: ["nodules.9.size", "exam.prior_ct", "lungs.unknown"],
    notices: ["Chưa có phim cũ để so sánh."] })), defs);
  assert.deepEqual(bar.notes.map((n) => [n.kind, n.text, n.field ?? null]), [
    ["missing", "Lung-RADS cần: Nốt 2 – Kích thước (trục dài x trục ngắn)", "nodules.9.size"],
    ["missing", "Lung-RADS cần: Phim CLVT trước", "exam.prior_ct"],
    ["missing", "Lung-RADS cần: lungs.unknown", "lungs.unknown"],
    ["notice", "Chưa có phim cũ để so sánh.", null],
  ]);
});

test("not applicable (known lung cancer): no cells, no suggestions, a clear banner", () => {
  const bar = lungBar(report(view({ applicable: false, category: null, computed_category: null, category_source: null,
    suggest_0: true, missing: ["exam.prior_ct"], notices: ["Ghi chú"] })), defs);
  assert.equal(bar.applicable, false);
  assert.match(bar.banner, /^Không áp dụng Lung-RADS/);
  assert.deepEqual(bar.notes.map((n) => n.kind), ["notice"]);
});

test("the follow-up window in words", () => {
  assert.equal(followUpText(null), null);
  assert.equal(followUpText({ months_min: 12, months_max: 12 }), "Chụp lại sau 12 tháng");
  assert.equal(followUpText({ months_min: 1, months_max: 3, earliest: null, latest: null }), "Chụp lại sau 1–3 tháng");
  assert.equal(followUpText({ months_min: 6, months_max: 6, earliest: "2027-06-09", latest: "2027-07-09" }),
    "Chụp lại sau 6 tháng (từ 09/06/2027 đến 09/07/2027)");
  assert.equal(followUpText({ months_min: null, months_max: null, earliest: null, latest: null }), null);
});
