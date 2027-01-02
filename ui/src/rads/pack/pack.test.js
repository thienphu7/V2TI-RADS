// The shared parts of systems made from a form pack, on data of the shape the API gives (docs/api.md).
import assert from "node:assert/strict";
import { test } from "node:test";
import { orderOf } from "../index.js";
import { packBar, packLesion } from "./bar.js";
import { packSystem } from "./system.js";

const CATEGORIES = ["1", "2", "3", "4", "5"].map((code) => ({ code, label: `Nhãn ${code}`, management: `Xử trí ${code}` }));
const defs = {
  fields: { "nodule.physician_category": { label: "X-RADS" }, "nodule.dwi": { label: "Điểm DWI" }, "exam.protocol": { label: "Kỹ thuật chụp" } },
  layout: { sections: [{ id: "lesion", repeat: "nodules", def_prefix: "nodule.", tab: "Tổn thương", rows: [] }] },
  result: {
    name: "X-RADS", exam_category: true, category_path: "impression.category", categories: CATEGORIES,
    texts: { notices: { TREATED: "Đã điều trị." }, awaiting_review: { P1: "vùng trung tâm" } },
  },
  default_phrases: { bones: "Xương bình thường.", conclusion_none: "Không thấy tổn thương." },
  default_labels: { bones: "xương", conclusion_none: "kết luận bình thường" },
};
const view = (over = {}) => ({
  applicable: true, category: "4", computed_category: "4", category_source: "computed", complete: true, label: "Nhãn 4",
  management: null, missing: [], notices: [], awaiting_review: [], rules_version: "X", ...over,
});
const report = (result, fields = {}, nodules = []) => ({ result, fields, nodules });

test("no bar without a result or without the form's categories", () => {
  assert.equal(packBar(report(undefined), defs), null);
  assert.equal(packBar(report(view()), { ...defs, result: undefined }), null);
  assert.equal(packBar(null, null), null);
});

test("the printed category is filled; the computed one shows beside the physician's", () => {
  const bar = packBar(report(view({ category: "5", category_source: "physician" })), defs);
  const marks = (key) => bar.cells.filter((c) => c[key]).map((c) => c.code);
  assert.deepEqual([marks("printed"), marks("physician"), marks("computed")], [["5"], ["5"], ["4"]]);
  assert.equal(bar.title, "X-RADS 5");
  const heard = packBar(report(view(), { "impression.category": { value: "3", status: "suggested" } }), defs);
  assert.deepEqual(heard.cells.filter((c) => c.heard).map((c) => c.code), ["3"]);
});

test("what is missing opens its field; codes are said in words, unknown ones too", () => {
  const result = view({ category: null, computed_category: null, category_source: null, missing: ["exam.protocol", "nodules.7.dwi"], notices: ["TREATED", "NEW"], awaiting_review: ["P1"] });
  const bar = packBar(report(result, {}, [{ id: 7, index: 2 }]), defs);
  assert.equal(bar.title, "X-RADS chưa đủ dữ liệu");
  assert.deepEqual(bar.notes.map((n) => [n.kind, n.field ?? null]), [["missing", "exam.protocol"], ["missing", "nodules.7.dwi"], ["notice", null], ["notice", null], ["review", null]]);
  assert.equal(bar.notes[1].text, "X-RADS cần: Tổn thương 2 – Điểm DWI");
  assert.equal(bar.notes[2].text, "Đã điều trị.");
  assert.ok(!bar.notes[3].text.includes("NEW"));
});

test("outside the standard only the reason shows", () => {
  const bar = packBar(report(view({ applicable: false, category: null, notices: ["TREATED"], missing: ["exam.protocol"] })), defs);
  assert.deepEqual([bar.banner, bar.cells, bar.notes], ["Đã điều trị.", [], []]);
  assert.equal(packLesion({ id: 1, result: { category: null } }, report(view({ applicable: false })), defs), null);
});

test("a standard with a category per lesion only has no exam scale, and its lesions say the management", () => {
  const own = { ...defs, result: { ...defs.result, exam_category: false } };
  const bar = packBar(report(view({ missing: ["exam.protocol"] })), own);
  assert.deepEqual([bar.title, bar.cells.length, bar.notes.length], [null, 0, 1]);
  const lesion = { id: 1, result: { category: "4", complete: true, notices: [] } };
  assert.equal(packLesion(lesion, report(view()), own).management, "Xử trí 4");
  assert.equal(packLesion(lesion, report(view()), defs).management, null);
});

test("a lesion shows the physician's category once confirmed, beside the computed one", () => {
  const lesion = { id: 1, result: { category: "4", complete: true, notices: ["TREATED"] } };
  const said = (status) => packLesion(lesion, report(view(), { "nodules.1.physician_category": { value: "5", status } }), defs);
  assert.deepEqual([said("confirmed").code, said("confirmed").computed], ["5", "Theo dữ liệu: 4"]);
  assert.deepEqual([said("suggested").code, said("suggested").computed], ["4", null]);
  assert.deepEqual(said("suggested").notes, ["Đã điều trị."]);
  const empty = (complete) => packLesion({ id: 1, result: { category: null, complete } }, report(view()), defs).title;
  assert.deepEqual([empty(false), empty(true)], ["X-RADS: chưa đủ dữ liệu", "X-RADS: không xếp mức"]);
});

test("a dictated category with nothing computed is named, and waits to be confirmed", () => {
  const none = view({ category: null, computed_category: null, category_source: null });
  const bar = packBar(report(none, { "impression.category": { value: "4", status: "suggested" } }), defs);
  assert.deepEqual([bar.title, bar.printed], ["X-RADS 4, chờ xác nhận", null]);
});

test("nothing is said of a lesion's category when the standard gives it none", () => {
  const { "nodule.physician_category": _, ...fields } = defs.fields;
  assert.equal(packLesion({ id: 1, result: { category: null, complete: true } }, report(view()), { ...defs, fields }), null);
});

const system = packSystem({ id: "x", name: "X-RADS", forms: ["x-us", "x-mg"], order: "Siêu âm vú", orders: { "x-mg": "Nhũ ảnh" } });

test("a lesion's level has the name of its system, and the order name that of the form", () => {
  assert.deepEqual(system.lesionLevel({ result: { category: "4" } }), { tr: "4", provisional: false, label: "X-RADS 4" });
  assert.equal(system.lesionLevel({ assessment: {} }), null);
  assert.equal(orderOf(system), "Siêu âm vú");
  assert.equal(orderOf(system, { form_id: "x-mg" }), "Nhũ ảnh");
});

test("the editor shows a section's own sentence and sends back only what was reworded", () => {
  const { phrasesOf, toSave, phraseLabels } = system.template;
  const blocks = [{ type: "section", id: "bones", title: "Xương", default_phrase: "Xương đều." }, { type: "lesions", title: "Tổn thương" }];
  const phrases = phrasesOf({ blocks, phrases: {} }, defs);
  assert.deepEqual(phrases, { bones: "Xương đều.", conclusion_none: "Không thấy tổn thương." });
  assert.deepEqual(phraseLabels(defs), { bones: "Xương", conclusion_none: "Kết luận bình thường" });
  const body = (over) => toSave({ blocks: [...blocks, { type: "custom", text: " " }], phrases: { ...phrases, ...over } }, defs);
  assert.deepEqual(body({}), { blocks, phrases: {} });
  assert.equal(body({ bones: "Xương bình thường." }).blocks[0].default_phrase, null); // the pack's again
  assert.equal(body({ bones: " " }).blocks[0].default_phrase, null);
  assert.deepEqual(body({ conclusion_none: "Không có tổn thương." }).phrases, { conclusion_none: "Không có tổn thương." });
});
