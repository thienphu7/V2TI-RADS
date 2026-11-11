// Workspace side pieces: completeness reminders, the transcript and typed lines.
import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { Icon } from "../components/common.jsx";
import { fmtClock } from "../util.js";

const SEVERITY_ORDER = { error: 0, warning: 1, info: 2 };

// open items first (errors, warnings, notes), then the satisfied ones struck through
export function RemindersPanel({ checklist, readonly, onConfirm, onFocus }) {
  const pending = checklist.filter((i) => !i.done)
    .sort((a, b) => SEVERITY_ORDER[a.severity] - SEVERITY_ORDER[b.severity]);
  const done = checklist.filter((i) => i.done);
  return (
    <div className="panel p-reminders">
      <div className="panel-head"><Icon name="check" size={17} />Đề xuất bổ sung
        <span className="aside">{pending.length ? `${pending.length} mục` : "Đủ thông tin"}</span>
      </div>
      {pending.length > 0 && (
        <div className="rem-legend">
          <span className="error"><i />Bắt buộc</span>
          <span className="warning"><i />Nên bổ sung</span>
          <span className="info"><i />Lưu ý</span>
        </div>
      )}
      <div className="reminders">
        {pending.map((i, k) => (
          <div key={`p${k}`} className={`rem ${i.severity}`}><i />
            <span>
              <span className="go" onClick={() => onFocus(i.field)}>{i.message}</span>
              {!readonly && i.code === "DEFAULTS_UNCONFIRMED" && <> <button className="link small" onClick={() => onConfirm("defaults")}>Xác nhận mặc định</button></>}
              {!readonly && i.code === "SUGGESTIONS_UNCONFIRMED" && <> <button className="link small" onClick={() => onConfirm("suggestions")}>Xác nhận tất cả</button></>}
            </span>
          </div>
        ))}
        {!pending.length && <div className="muted small">Không còn mục nào cần bổ sung. Bác sĩ có thể hoàn tất báo cáo.</div>}
        {done.map((i, k) => (
          <div key={`d${k}`} className="rem done" onClick={() => onFocus(i.field)}>
            <Icon name="tick" size={14} strokeWidth={2.6} /><s>{i.message}</s>
          </div>
        ))}
      </div>
    </div>
  );
}

function SegmentLine({ seg, readonly, onEdit, onDelete }) {
  const [editing, setEditing] = useState(false);
  const [text, setText] = useState(seg.text);
  useEffect(() => { if (!editing) setText(seg.text); }, [seg.text, editing]);
  const tag = seg.edited ? "đã sửa" : seg.source === "typed" ? "nhập tay" : seg.source === "seed" ? "dữ liệu mẫu" : "";
  const finish = (save) => {
    setEditing(false);
    if (save && text.trim() && text.trim() !== seg.text) onEdit(seg.id, text.trim());
    else setText(seg.text);
  };
  return (
    <div className="seg-line">
      <time>{fmtClock(seg.started_at)}</time>
      {editing ? (
        <textarea className="seg-edit" value={text} autoFocus rows={2} onChange={(e) => setText(e.target.value)}
          onBlur={() => finish(true)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); finish(true); }
            if (e.key === "Escape") finish(false);
          }} />
      ) : (
        <span>
          <span className="t" title={seg.edited ? `Bản ghi gốc: ${seg.original_text}` : "Bấm để sửa"}
            onClick={() => !readonly && setEditing(true)}>{seg.text}</span>
          {tag && <span className="tag">{tag}</span>}
        </span>
      )}
      <button className="x" title="Xóa câu" aria-label="Xóa câu" disabled={readonly} onClick={() => onDelete(seg.id)}>✕</button>
    </div>
  );
}

/** Type a sentence instead of speaking it; it is added to the dictation and extracted the same way. */
export function TypeLine({ onSend }) {
  const [text, setText] = useState("");
  const [sending, setSending] = useState(false);
  async function send() {
    const value = text.trim();
    if (!value || sending) return;
    setSending(true);
    await onSend(value);
    setSending(false);
    setText("");
  }
  return (
    <form className="type-line" onSubmit={(e) => { e.preventDefault(); send(); }}>
      <textarea rows={2} value={text} aria-label="Gõ thêm câu thay cho đọc"
        placeholder="Gõ thêm câu thay cho đọc, ví dụ: thùy phải có nhân đặc giảm âm, bờ đều"
        onChange={(e) => setText(e.target.value)}
        onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(); } }} />
      <button className="btn primary" disabled={!text.trim() || sending}><Icon name="send" size={16} />Thêm</button>
    </form>
  );
}

/** The latest heard (or typed) line, pinned under the scoring column; the full list opens on demand. */
export function TranscriptDock({ transcript, partial, onOpen }) {
  const last = transcript[transcript.length - 1];
  const text = partial || last?.text;
  return (
    <div className={`tx-dock ${partial ? "live" : ""}`}>
      <Icon name="quote" size={16} />
      <span className="tx-dock-label">Nội dung nhận dạng</span>
      {last && !partial && <time>{fmtClock(last.started_at)}</time>}
      <span className="tx-dock-text" title={text || ""}>{text || "Chưa có lời đọc."}</span>
      <button className="tx-dock-all" onClick={onOpen}>Xem tất cả <b>{transcript.length}</b></button>
    </div>
  );
}

/** Every line of the dictation in a window over the workspace: edit, delete, or type a new line. */
export function TranscriptPopup({ onClose, children }) {
  const box = useRef(null);
  useEffect(() => {
    box.current?.focus();
  }, []);

  useEffect(() => {
    const key = (e) => { if (e.key === "Escape") onClose(); };
    document.addEventListener("keydown", key);
    return () => document.removeEventListener("keydown", key);
  }, [onClose]);
  return (
    <div className="tx-pop-backdrop" onPointerDown={(e) => { if (e.target === e.currentTarget) onClose(); }}>
      <div className="tx-pop" role="dialog" aria-modal="true" aria-label="Nội dung nhận dạng" tabIndex={-1} ref={box}>
        <div className="tx-pop-head">
          <b>Nội dung nhận dạng</b>
          <button className="btn ghost icon-btn" onClick={onClose} aria-label="Đóng"><Icon name="close" /></button>
        </div>
        {children}
      </div>
    </div>
  );
}

export function TranscriptPanel({ transcript, partial, readonly, onEdit, onDelete }) {
  const scroller = useRef(null);
  const atBottom = useRef(true);
  useLayoutEffect(() => {
    const el = scroller.current;
    if (el && atBottom.current) el.scrollTop = el.scrollHeight;
  }, [transcript.length, partial]);
  return (
    <div className="panel p-transcript">
      <div className="panel-head"><Icon name="quote" size={17} />Nội dung nhận dạng</div>
      <div className="transcript" ref={scroller}
        onScroll={(e) => { const el = e.currentTarget; atBottom.current = el.scrollTop + el.clientHeight >= el.scrollHeight - 24; }}>
        {transcript.map((s) => <SegmentLine key={s.id} seg={s} readonly={readonly} onEdit={onEdit} onDelete={onDelete} />)}
        {partial && <div className="partial">{partial} …</div>}
        {!transcript.length && !partial && <div className="muted small empty">Chưa có lời đọc. Bật micro để bắt đầu.</div>}
      </div>
    </div>
  );
}
