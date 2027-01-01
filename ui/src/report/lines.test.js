// Report lines as text and as what two screens compare.
import assert from "node:assert/strict";
import { test } from "node:test";
import { sameContent, sectionContent, sectionText } from "./lines.js";

const sec = (...lines) => ({ lines: lines.map((l) => ({ indent: 0, spans: [], ...l })) });
const span = (text, ...marks) => (marks.length ? { text, marks } : { text });

test("text has the list markers and the indent", () => {
  assert.equal(sectionText(sec(
    { spans: [span("Kết luận:")] },
    { spans: [span("Nhân "), span("giáp", "bold")], list_kind: "number", marker: "1." },
    { spans: [span("bờ đều")], list_kind: "bullet", marker: "•", indent: 1 },
  )), "Kết luận:\n1. Nhân giáp\n  • bờ đều");
});

test("formatting counts when two versions of a section are compared", () => {
  const plain = sec({ spans: [span("Nhân giáp")] });
  const bold = sec({ spans: [span("Nhân giáp", "bold")] });
  const partly = sec({ spans: [span("Nhân ", "bold"), span("giáp")] });
  const italic = sec({ spans: [span("Nhân giáp", "italic")] });
  const all = [plain, bold, partly, italic].map(sectionContent);
  all.forEach((a, i) => all.forEach((b, j) => assert.equal(sameContent(a, b), i === j, `${i} ${j}`)));
});

test("a typed number is not a list", () => {
  const typed = sectionContent(sec({ spans: [span("1. Theo dõi")] }));
  const list = sectionContent(sec({ spans: [span("Theo dõi")], list_kind: "number", marker: "1." }));
  assert.equal(typed.text, list.text);
  assert.equal(sameContent(typed, list), false);
});

test("how the text is cut into spans, and where a value came from, is no difference", () => {
  const whole = sec({ spans: [{ text: "Nhân đặc", status: "text" }] });
  const cut = sec({ spans: [{ text: "Nhân ", status: "text" }, { text: "đặc", status: "suggested", field: "x" }] });
  assert.ok(sameContent(sectionContent(whole), sectionContent(cut)));
  const marked = sec({ spans: [span("Nhân ", "bold"), span("đặc", "bold")] });
  assert.ok(sameContent(sectionContent(marked), sectionContent(sec({ spans: [span("Nhân đặc", "bold")] }))));
});

test("text typed in a plain box equals the same section without formatting", () => {
  const shown = sec({ spans: [span("- Thùy phải:")] }, { spans: [span("o Nhu mô đều.")], indent: 1 });
  assert.ok(sameContent(sectionContent(shown), { text: "- Thùy phải:\n  o Nhu mô đều.", formatting: null }));
});
