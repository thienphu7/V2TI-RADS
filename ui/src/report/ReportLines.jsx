// The lines of a report section, drawn the same on the screen, on the printed sheet and in the history.
import { Fragment } from "react";

const TAGS = { bold: "strong", italic: "em", underline: "u" };

/** Text of a span with its formatting; plain text stays a bare text node. */
export function SpanText({ sp }) {
  return (sp.marks || []).reduceRight((text, mark) => {
    const Tag = TAGS[mark];
    return Tag ? <Tag>{text}</Tag> : text;
  }, sp.text);
}

/** `Span`: how a span is drawn where its values can be clicked. */
export default function ReportLines({ lines, Span = SpanText, ...spanProps }) {
  return lines.map((l, i) => {
    const text = l.spans.map((sp, j) => <Span key={j} sp={sp} {...spanProps} />);
    return (
      <div key={i} className={l.marker ? "line item" : "line"} style={l.indent ? { "--indent": l.indent } : undefined} data-line={i}>
        {l.marker ? <Fragment><span className="marker">{`${l.marker} `}</span><span>{text}</span></Fragment> : text}
      </div>
    );
  });
}
