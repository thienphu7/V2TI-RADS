// What is kept of content pasted from Word, Google Docs and web pages.
import assert from "node:assert/strict";
import { test } from "node:test";
import { Window } from "happy-dom";
import { cleanHtml, htmlToLines, textToLines } from "./paste.js";

const window = new Window();
Object.assign(globalThis, { document: window.document, DOMParser: window.DOMParser });

const span = (text, ...marks) => (marks.length ? { text, marks } : { text });
const line = (spans, rest = {}) => ({ spans: typeof spans === "string" ? [span(spans)] : spans, ...rest });
const bullet = (text, indent = 0) => line(text, { list_kind: "bullet", indent });
const number = (text, indent = 0) => line(text, { list_kind: "number", indent });

const item = (marker, text, level = 1) => `<p class=MsoListParagraph style='margin-left:.5in;text-indent:-.25in;mso-list:l0 level${level} lfo1'>`
  + `<![if !supportLists]><span style='font-family:Symbol'><span style='mso-list:Ignore'>${marker}<span style='font:7.0pt "Times New Roman"'>&nbsp;&nbsp;&nbsp; </span></span></span><![endif]>${text}<o:p></o:p></p>`;
const word = (body) => `<html xmlns:o="urn:schemas-microsoft-com:office:office"><head><style>p {color:red}</style></head><body><!--StartFragment-->${body}<!--EndFragment--></body></html>`;

const CASES = {
  "Word: paragraphs and marks": [word(`<p class=MsoNormal><b><span style='font-size:14.0pt;color:red'>Nhân
    giáp</span></b><span style='font-size:14.0pt'> thùy <i>phải</i> <u>đặc</u><o:p></o:p></span></p><p class=MsoNormal><o:p>&nbsp;</o:p></p><p>Hết</p>`),
  [line([span("Nhân giáp", "bold"), span(" thùy "), span("phải", "italic"), span(" "), span("đặc", "underline")]), line([]), line("Hết")]],
  "Word: lists with levels": [word(item("1.", "Một") + item("·", "a", 2) + item("o", "b", 2) + item("2.", "Hai")),
    [number("Một"), bullet("a", 1), bullet("b", 1), number("Hai")]],
  "Word: numbers out of a longer list stay as they were": [word(item("3.", "Ba") + item("4.", "Bốn")),
    [line([span("3. "), span("Ba")], { indent: 0 }), line([span("4. "), span("Bốn")], { indent: 0 })]],
  "Word: letters and 1.2. stay text": [word(item("a)", "Một") + item("1.2.", "Hai")), [line([span("a)"), span(" "), span("Một")]), line([span("1.2."), span(" "), span("Hai")])]],
  "Google Docs: a light <b> around everything is not bold": [
    `<meta charset="utf-8"><b style="font-weight:normal;" id="docs-internal-guid-1"><p dir="ltr"><span style="font-weight:700">Đậm</span><span style="font-weight:400;font-style:italic;text-decoration:none"> nghiêng</span></p><ul><li style="font-weight:400"><p>Một</p></li><ul><li><p>Hai</p></li></ul></ul></b>`,
    [line([span("Đậm", "bold"), span(" nghiêng", "italic")]), bullet("Một"), bullet("Hai", 1)]],
  "web: nested and restarted lists": ["<ol><li>Một<ul><li>a</li></ul></li><li>Hai</li></ol><ol><li>Mới</li></ol>",
    [line([span("1. "), span("Một")], { indent: 0 }), bullet("a", 1), line([span("2. "), span("Hai")], { indent: 0 }), line([span("1. "), span("Mới")], { indent: 0 })]],
  "web: an ordered list that starts at 1": ["<ol><li>Một<br>tiếp</li><li><p>Hai</p></li></ol>", [number("Một"), line("tiếp", { indent: 1 }), number("Hai")]],
  "web: words in tables, headings, links and boxes are kept": [
    `<h2>Kết quả</h2><table><tr><td>Thùy phải</td><td>12 mm</td></tr><tr><td>Eo</td><td>3 mm</td></tr></table><div>Xem <a href="javascript:alert(1)">tại đây</a><img src=x onerror=alert(1)><div>hộp</div>sau</div><script>alert(1)</script>`,
    [line("Kết quả"), line([span("Thùy phải"), span(" "), span("12 mm")]), line([span("Eo"), span(" "), span("3 mm")]),
      line([span("Xem "), span("tại đây")]), line("hộp"), line("sau")]],
  "web: line breaks": ["<div>a<br><br>b<br></div><pre>x\n  y</pre>", [line("a"), line([]), line("b"), line("x"), line("y")]],
  "levels deeper than the editor has": [`${"<ul><li>".repeat(7)}sâu`, [bullet("sâu", 4)]],
};
for (const [name, [html, expected]] of Object.entries(CASES)) {
  test(name, () => assert.deepEqual(htmlToLines(html), expected));
}

test("no word is lost from a mixed page", () => {
  const html = `<section>một <span>hai</span><dl><dt>ba</dt><dd>bốn</dd></dl><custom-x>năm</custom-x> <button>sáu</button><blockquote>bảy<p>tám</p></blockquote>chín</section>`;
  assert.equal(htmlToLines(html).map((l) => l.spans.map((s) => s.text).join("")).join(" ").replace(/\s+/g, " "), "một hai ba bốn năm sáu bảy tám chín");
});

test("the editor gets nothing but its own tags", () => {
  const html = cleanHtml(`<p onclick="x()" style="color:red"><b>a</b><font size=7>&lt;b&gt;</font></p><ul><li>c</li></ul>`);
  assert.equal(html, `<p><strong>a</strong>&lt;b&gt;</p><p data-list="bullet">c</p>`);
  const own = `<p data-list="number" data-pm-slice="1 1 []">a  b</p>`;
  assert.equal(cleanHtml(own), own);
  assert.equal(cleanHtml(`<h1 data-pm-slice="1 1 []">a</h1>`), "<p>a</p>");
});

test("plain text keeps its lines, empty ones and spaces included", () => {
  assert.deepEqual(textToLines("a\r\n\r\n  b\r\n"), [line("a"), line(""), line("  b")]);
});
