// Report lines as text, and as what two versions of a section are compared by.
import { sameValue } from "../util.js";

/** One line as it reads, with its list marker. */
export const lineText = (line) => (line.marker ? `${line.marker} ` : "") + line.spans.map((s) => s.text).join("");

/** Text of a report section, two spaces per indent: the same text the server makes of it. */
export const sectionText = (sec) => sec.lines.map((l) => "  ".repeat(l.indent || 0) + lineText(l)).join("\n");

/** The lines with their list markers, counted as the server counts them (domain/common/formatting.py). */
export function withMarkers(lines) {
  let counts = []; // the open numbered list at each indent
  return lines.map((l) => {
    const indent = l.indent || 0;
    counts = counts.slice(0, l.list_kind === "number" ? indent + 1 : indent);
    if (!l.list_kind) return l;
    if (l.list_kind === "bullet") return { ...l, marker: "•" };
    counts[indent] = (counts[indent] || 0) + 1;
    return { ...l, marker: `${counts[indent]}.` };
  });
}

/** Text typed in a plain box, as report lines. */
export const plainLines = (text) => text.split("\n").map((t) => ({ indent: 0, spans: [{ text: t }] }));

/** A line's list and the marks of its text, however it is cut into spans; null without formatting. */
function lineFormatting(line) {
  const runs = [];
  for (const { text, marks = [] } of line.spans) {
    const last = runs.at(-1);
    if (last && sameValue(last[1], marks)) last[0] += text;
    else runs.push([text, marks]);
  }
  return line.list_kind || runs.some(([, marks]) => marks.length) ? [line.list_kind ?? null, runs] : null;
}

/** What a section says and how it is formatted; not where its values came from. */
export function sectionContent(sec) {
  const lines = sec.lines.map(lineFormatting);
  return { text: sectionText(sec), formatting: lines.some(Boolean) ? lines : null };
}

/** Edited lines as a template keeps them: their text, and the lines themselves when they have formatting. */
export function splitFormat(edited) {
  const lines = withMarkers(edited);
  const formatted = lines.some((l) => lineFormatting(l) || l.indent);
  return { text: sectionText({ lines }), format: formatted ? edited : [] };
}

/** A section that a plain text box would flatten. */
export const isFormatted = (sec) => Boolean(sectionContent(sec).formatting) || (sec.edited && sec.lines.some((l) => l.indent));

export const sameContent = (a, b) => sameValue(a, b);
