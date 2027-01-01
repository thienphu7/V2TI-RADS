// One section of the report rewritten by hand: with formatting, or as plain text (the diagnosis).
import { useEffect, useLayoutEffect, useRef, useState } from "react";
import FormattedText from "../components/FormattedText.jsx";
import { sameContent, sectionContent, withMarkers } from "../report/lines.js";

function AutoTextarea({ value, onChange, onKeyDown, className = "", minRows = 3, autoFocus, selectLine = null }) {
  const ref = useRef(null);
  useLayoutEffect(() => {
    const el = ref.current;
    el.style.height = "auto";
    el.style.height = `${el.scrollHeight + 2}px`;
  }, [value]);
  // opened from a right click on a line: put the caret on that line and bring it into view
  useEffect(() => {
    const el = ref.current;
    if (!el || selectLine === null) return;
    const lines = el.value.split("\n");
    const n = Math.min(selectLine, lines.length - 1);
    const start = lines.slice(0, n).reduce((acc, l) => acc + l.length + 1, 0);
    const text = lines[n] || "";
    const lead = text.length - text.trimStart().length;
    el.focus();
    el.setSelectionRange(start + lead, start + text.length);
    const lh = parseFloat(getComputedStyle(el).lineHeight) || 24;
    const top = el.getBoundingClientRect().top + n * lh;
    const scroller = el.closest(".focus-editor, .report-scroll");
    if (scroller) scroller.scrollTop += top - scroller.getBoundingClientRect().top - 120;
  }, []); // eslint-disable-line react-hooks/exhaustive-deps
  return <textarea ref={ref} className={className} value={value} rows={minRows} autoFocus={autoFocus}
    onChange={(e) => onChange(e.target.value)} onKeyDown={onKeyDown} spellCheck={false} />;
}

/** onSave({ text } or { lines }, what the edit replaces); a section saved unchanged is left alone. */
export default function SectionEditor({ sec, plain = false, initial = "", onSave, onCancel, full = false, focusLine = null }) {
  const [was] = useState(() => ({ lines: sec.lines, content: sectionContent(sec) })); // dictation may move on meanwhile
  const edit = useRef(plain ? { text: initial } : { lines: was.lines });
  const [text, setText] = useState(initial);
  const save = () => {
    const { lines } = edit.current;
    const same = lines ? sameContent(sectionContent({ lines: withMarkers(lines) }), was.content) : edit.current.text === initial;
    if (same) onCancel();
    else onSave(edit.current, was.content);
  };
  const keys = (e) => {
    if (e.key === "Escape") onCancel();
    if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) save();
  };
  return (
    <div className={full ? "focus-editor" : "section editing"}>
      <div className="section-head">
        <h3>{full ? `Đang sửa ${sec.title}` : `${sec.title}:`}</h3>
        <div className="acts">
          <button className="btn ghost" onClick={onCancel}>Hủy</button>
          <button className="btn primary" onClick={save}>Lưu</button>
        </div>
      </div>
      {plain ? (
        <AutoTextarea value={text} onChange={(t) => { edit.current = { text: t }; setText(t); }} onKeyDown={keys}
          minRows={2} autoFocus selectLine={focusLine} />
      ) : (
        <>
          <FormattedText label={`Nội dung ${sec.title}`} lines={was.lines} focusLine={focusLine} big={full}
            onChange={(lines) => { edit.current = { lines }; }} onSave={save} onCancel={onCancel} />
          {!sec.edited && <div className="muted small">Mục đã sửa tay sẽ không tự cập nhật theo lời đọc nữa.</div>}
        </>
      )}
    </div>
  );
}
