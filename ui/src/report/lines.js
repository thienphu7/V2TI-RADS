// Report lines as text, and as what two versions of a section are compared by.
import { sameValue } from "../util.js";

/** One line as it reads, with its list marker. */
export const lineText = (line) => (line.marker ? `${line.marker} ` : "") + line.spans.map((s) => s.text).join("");

/** Text of a report section, two spaces per indent: the same text the server makes of it. */
export const sectionText = (sec) => sec.lines.map((l) => "  ".repeat(l.indent) + lineText(l)).join("\n");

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

export const sameContent = (a, b) => sameValue(a, b);
