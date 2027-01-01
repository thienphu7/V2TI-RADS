// Report lines <-> the document of the editor (components/RichText.jsx): one paragraph per line.
const MARKS = ["bold", "italic", "underline"]; // in the order the server keeps them

const spanToText = ({ text, marks }) => ({ type: "text", text, ...(marks?.length && { marks: marks.map((type) => ({ type })) }) });

export function linesToDoc(lines) {
  const content = lines.map((l) => ({
    type: "paragraph",
    attrs: { indent: l.indent || 0, list: l.list_kind ?? null },
    content: l.spans.filter((s) => s.text).map(spanToText),
  }));
  return { type: "doc", content: content.length ? content : [{ type: "paragraph" }] };
}

/** The lines as `PUT section-edits` takes them: nothing that is not set. */
export function docToLines(doc) {
  return doc.content.map(({ attrs, content = [] }) => ({
    spans: content.map(({ text, marks = [] }) => {
      const set = MARKS.filter((m) => marks.some(({ type }) => type === m));
      return set.length ? { text, marks: set } : { text };
    }),
    ...(attrs?.list && { list_kind: attrs.list }),
    ...(attrs?.indent && { indent: attrs.indent }),
  }));
}
