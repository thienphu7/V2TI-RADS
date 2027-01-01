// Report lines as text and as what two screens compare.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { docToLines, linesToDoc } from "./editorDoc.js";
import { sameContent, sectionContent, sectionText, splitFormat, withMarkers } from "./lines.js";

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

// the server counts in the same way (backend/tests/unit/domain/test_formatting.py reads this too)
const CASES = JSON.parse(readFileSync(new URL("../../../backend/tests/fixtures/list_markers.json", import.meta.url), "utf8"));
for (const { why, lines, markers } of CASES) {
  test(`list numbers: ${why}`, () => {
    const counted = withMarkers(lines.map(([kind, indent]) => ({ indent, spans: [], ...(kind && { list_kind: kind }) })));
    assert.deepEqual(counted.map((l) => l.marker ?? null), markers);
  });
}

test("formatting kept beside a text: none when there is nothing to keep", () => {
  assert.deepEqual(splitFormat([{ spans: [{ text: "Nhân " }, { text: "giáp", marks: ["bold"] }] }]),
    { text: "Nhân giáp", format: [{ spans: [{ text: "Nhân " }, { text: "giáp", marks: ["bold"] }] }] });
  assert.deepEqual(splitFormat([{ spans: [{ text: "a" }] }, { spans: [] }, { spans: [{ text: "b" }] }]), { text: "a\n\nb", format: [] });
  assert.equal(splitFormat([{ spans: [{ text: "a" }], list_kind: "number" }]).text, "1. a");
});

test("a section goes through the editor unchanged", () => {
  const all = sec(
    { spans: [span("  hai dấu cách  ở đầu")] },
    { spans: [] },
    { spans: [span("Nhân "), span("giáp", "bold", "underline"), span(" phải", "italic")], list_kind: "number", marker: "1." },
    { spans: [span("o Nhu mô đều.")], indent: 1 },
  );
  const back = { lines: withMarkers(docToLines(linesToDoc(all.lines))) };
  assert.ok(sameContent(sectionContent(back), sectionContent(all)));
  assert.deepEqual(docToLines(linesToDoc([])), [{ spans: [] }]);
});

test("the editor sends marks in the order the server keeps them", () => {
  const doc = { type: "doc", content: [{ type: "paragraph", content: [{ type: "text", text: "a", marks: [{ type: "underline" }, { type: "bold" }] }] }] };
  assert.deepEqual(docToLines(doc), [{ spans: [{ text: "a", marks: ["bold", "underline"] }] }]);
});
