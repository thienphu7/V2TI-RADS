// Pasted content -> lines the editor knows. Only bold, italic, underline, lists and their levels are
// kept; the words are kept whatever surrounds them (tables, headings, links, other fonts).
import { withMarkers } from "./lines.js";

export const MAX_INDENT = 4; // as the server (backend/app/schemas/formatting.py)
const NO_TEXT = /^(STYLE|SCRIPT|TITLE|TEMPLATE|NOSCRIPT)$/;
const BLOCK = /^(P|DIV|LI|UL|OL|DL|DT|DD|TABLE|TR|H[1-6]|BLOCKQUOTE|PRE|SECTION|ARTICLE|HEADER|FOOTER|MAIN|ASIDE|NAV|FIGURE|FIGCAPTION|CAPTION|HR|ADDRESS|FORM|FIELDSET)$/;
const OWN = /^(BODY|META|P|STRONG|EM|U|SPAN|BR)$/;

const clamp = (n) => Math.min(Math.max(n, 0), MAX_INDENT);

/** The marks inside `el`: what it is, unless its style says otherwise (Google Docs wraps all in a light <b>). */
function marksOf(el, marks) {
  const style = el.getAttribute("style") || "";
  const has = (name) => new RegExp(`(?:^|;)\\s*${name}\\s*:\\s*([^;]+)`, "i").exec(style)?.[1].trim().toLowerCase();
  const weight = has("font-weight");
  const slant = has("font-style");
  const line = has("text-decoration") ?? has("text-decoration-line");
  const next = { ...marks };
  if (weight) next.bold = /^bold/.test(weight) || Number(weight) >= 600;
  else if (/^(B|STRONG)$/.test(el.tagName)) next.bold = true;
  if (slant) next.italic = /^(italic|oblique)/.test(slant);
  else if (/^(I|EM)$/.test(el.tagName)) next.italic = true;
  if (line?.includes("underline") || (!line && /^(U|INS)$/.test(el.tagName))) next.underline = true;
  return next;
}

/** Collects text into lines. */
class Lines {
  lines = [];
  current = null;

  text(text, marks) {
    this.current ??= { spans: [] };
    const set = ["bold", "italic", "underline"].filter((m) => marks[m]);
    this.current.spans.push(set.length ? { text, marks: set } : { text });
  }

  /** Ends the line; an empty one counts only when it was asked for. */
  end(format = {}, evenEmpty = false) {
    const line = this.current;
    this.current = null;
    if (line) trimLine(line);
    if (!line?.spans.length && !evenEmpty) return false;
    this.lines.push({ spans: line?.spans ?? [], ...format });
    return true;
  }
}

function trimLine(line) {
  let space = true; // a space after another, or at the start, is none
  for (const s of line.spans) {
    s.text = s.text.replace(/ +/g, " ");
    if (space && s.text.startsWith(" ")) s.text = s.text.slice(1);
    if (s.text) space = s.text.endsWith(" ");
  }
  line.spans = line.spans.filter((s) => s.text);
  const last = line.spans.at(-1);
  if (last) last.text = last.text.trimEnd();
  line.spans = line.spans.filter((s) => s.text);
}

/** Word writes a list as paragraphs that carry their marker as text. */
function wordItem(el) {
  const level = /mso-list\s*:[^;]*\blevel(\d+)/i.exec(el.getAttribute("style") || "")?.[1];
  if (!level) return null;
  const mark = [...el.querySelectorAll("span")].find((s) => /mso-list\s*:\s*ignore/i.test(s.getAttribute("style") || ""));
  if (!mark) return null;
  const typed = mark.textContent.replace(/\s+/g, " ").trim();
  const number = /^(\d+)[.)]$/.exec(typed);
  // a letter or "1.2." is no list here: it stays as the text it is
  if (!number && /[\p{L}\p{N}]/u.test(typed) && !/^o$/i.test(typed)) return null;
  mark.remove();
  return { list_kind: number ? "number" : "bullet", indent: clamp(level - 1), typed };
}

function read(node, out, marks, place) {
  if (node.nodeType === 3) {
    const text = place.pre ? node.data : node.data.replace(/[\s\u00a0]+/g, " ");
    if (place.pre) {
      text.split(/\r?\n/).forEach((t, i) => { if (i) out.end(place.format, true); if (t) out.text(t, marks); });
    } else if (text) out.text(text, marks);
    return;
  }
  if (node.nodeType !== 1 || NO_TEXT.test(node.tagName)) return;
  const tag = node.tagName;
  if (tag === "BR") { out.end(place.format, true); return; }
  if (/^T[DH]$/.test(tag) && node.previousElementSibling) out.text(" ", {});
  const inside = { ...place, pre: place.pre || tag === "PRE" };
  const block = BLOCK.test(tag);
  if (block) out.end(place.format);
  if (tag === "UL" || tag === "OL") {
    inside.list = { kind: tag === "OL" ? "number" : "bullet", level: (place.list?.level ?? -1) + 1, next: Number(node.getAttribute("start") ?? 1) };
  }
  if (tag === "LI") {
    const list = place.list ?? { kind: "bullet", level: 0 };
    const number = Number(node.getAttribute("value") ?? list.next);
    list.next = number + 1;
    inside.format = { list_kind: list.kind, indent: clamp(list.level), ...(list.kind === "number" && { typed: `${number}.` }) };
  } else if (tag === "P") {
    const item = wordItem(node);
    if (item) inside.format = item;
  }
  const before = out.lines.length;
  const inner = marksOf(node, marks);
  for (const child of [...node.childNodes]) {
    read(child, out, inner, inside);
    // what follows the first line of an item stands under it, without a marker of its own
    if (tag === "LI" && out.lines.length > before && inside.format.list_kind) inside.format = { indent: clamp(inside.format.indent + 1) };
  }
  if (block) out.end(inside.format, tag === "P" && out.lines.length === before);
}

/** Lines of pasted HTML. */
export function htmlToLines(html) {
  const out = new Lines();
  const { body } = new DOMParser().parseFromString(html, "text/html"); // runs and loads nothing
  read(body, out, {}, { format: {} });
  out.end();
  let { lines } = out;
  while (lines.length && !lines[0].spans.length) lines = lines.slice(1);
  while (lines.length && !lines.at(-1).spans.length) lines = lines.slice(0, -1);
  // a number that would change ("3." copied out of a longer list) stays the text it was
  const changed = withMarkers(lines).some((l) => l.list_kind === "number" && parseInt(l.typed, 10) !== parseInt(l.marker, 10));
  return lines.map(({ typed, ...l }) => {
    if (!changed || l.list_kind !== "number") return l;
    const { list_kind: _, ...text } = l;
    return { ...text, spans: [{ text: `${typed} ` }, ...l.spans] };
  });
}

const TAGS = { bold: "strong", italic: "em", underline: "u" };

/** Pasted HTML as the editor reads it; what was copied from the editor itself is left as it is. */
export function cleanHtml(html) {
  const { body } = new DOMParser().parseFromString(html, "text/html");
  if (body.querySelector("[data-pm-slice]") && [...body.querySelectorAll("*")].every((el) => OWN.test(el.tagName))) return html;
  const box = document.createElement("div");
  for (const { spans, list_kind: list, indent } of htmlToLines(html)) {
    const p = document.createElement("p");
    if (list) p.dataset.list = list;
    if (indent) p.dataset.indent = indent;
    for (const { text, marks = [] } of spans) {
      p.append(marks.reduceRight((inner, mark) => {
        const el = document.createElement(TAGS[mark]);
        el.append(inner);
        return el;
      }, document.createTextNode(text)));
    }
    box.append(p);
  }
  return box.innerHTML;
}

/** Pasted plain text, line by line as it is; empty lines at the end are dropped. */
export const textToLines = (text) => text.replace(/\r\n?/g, "\n").replace(/\n+$/, "").split("\n").map((t) => ({ spans: [{ text: t }] }));
