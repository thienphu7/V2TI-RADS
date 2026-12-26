import assert from "node:assert/strict";
import test from "node:test";
import { searchOptions } from "./optionSearch.js";

const OPTIONS = [
  { value: "tirads", label: "TI-RADS", detail: "Siêu âm · Tuyến giáp" },
  { value: "lungrads", label: "Lung-RADS", detail: "CT liều thấp · Sàng lọc ung thư phổi" },
  { value: "pirads", label: "PI-RADS", detail: "MRI · Tuyến tiền liệt" },
  { value: "plain", label: "Đo tay" },
];
const found = (query) => searchOptions(OPTIONS, query).map((o) => o.value);

test("an option is found by its name or its exam, with or without Vietnamese marks", () => {
  assert.deepEqual(found("lung"), ["lungrads"]);
  assert.deepEqual(found("phoi"), ["lungrads"]);
  assert.deepEqual(found("PHỔI"), ["lungrads"]);
  assert.deepEqual(found("do tay"), ["plain"]);
});

test("an option is found by the heading it is listed under", () => {
  const options = [{ value: "a", label: "A", group: "Đầu cổ" }, { value: "b", label: "B", group: "Ngực" }];
  assert.deepEqual(searchOptions(options, "dau co").map((o) => o.value), ["a"]);
});

test("every word must match, in any order", () => {
  assert.deepEqual(found("tuyen mri"), ["pirads"]);
  assert.deepEqual(found("tuyen"), ["tirads", "pirads"]);
});

test("an empty query keeps every option; no match gives none", () => {
  assert.equal(found("  ").length, OPTIONS.length);
  assert.deepEqual(found("xyz"), []);
});
