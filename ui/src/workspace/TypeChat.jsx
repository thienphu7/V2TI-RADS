// Floating "type instead of speaking" widget in the corner of the report. A typed line is
// added to the physician's dictation and extracted exactly like a spoken one.
import { useEffect, useRef, useState } from "react";
import { AgentLogo, Icon } from "../components/common.jsx";
import { fmtClock } from "../util.js";

export default function TypeChat({ transcript, onSend }) {
  const [open, setOpen] = useState(false);
  const [text, setText] = useState("");
  const [sending, setSending] = useState(false);
  const input = useRef(null);
  const typed = transcript.filter((s) => s.source === "typed").slice(-4);

  useEffect(() => {
    if (open) input.current?.focus();
  }, [open]);

  async function send() {
    const value = text.trim();
    if (!value || sending) return;
    setSending(true);
    await onSend(value);
    setSending(false);
    setText("");
    input.current?.focus();
  }

  return (
    <div className="type-chat">
      {open && (
        <div className="chat-pop" role="dialog" aria-label="Nhập câu bằng bàn phím">
          <div className="chat-head">
            <span className="chat-avatar"><AgentLogo size={20} /></span>
            <div className="chat-title"><b>Trợ lý ghi chép</b><span>Gõ thay cho đọc khi cần</span></div>
            <button className="btn ghost icon-btn" onClick={() => setOpen(false)} aria-label="Thu gọn"><Icon name="close" size={16} /></button>
          </div>
          <div className="chat-body">
            {typed.length === 0 && (
              <div className="chat-hint">Câu gõ ở đây được thêm vào lời đọc và cập nhật báo cáo như khi đọc bằng giọng nói.</div>
            )}
            {typed.map((s) => (
              <div className="chat-msg" key={s.id}><span>{s.text}</span><time>{fmtClock(s.started_at)}</time></div>
            ))}
          </div>
          <form className="chat-input" onSubmit={(e) => { e.preventDefault(); send(); }}>
            <textarea ref={input} rows={2} value={text} placeholder="VD: thùy phải có nhân đặc giảm âm, bờ đều…"
              onChange={(e) => setText(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(); }
                if (e.key === "Escape") setOpen(false);
              }} />
            <button className="btn primary icon-btn" disabled={!text.trim() || sending} aria-label="Gửi"><Icon name="send" size={18} /></button>
          </form>
        </div>
      )}
      <button className={`chat-fab ${open ? "open" : ""}`} onClick={() => setOpen(!open)}
        aria-label={open ? "Thu gọn trợ lý ghi chép" : "Mở trợ lý ghi chép"} title="Trợ lý ghi chép – gõ thay cho đọc">
        {open ? <Icon name="close" size={22} /> : <AgentLogo size={28} />}
      </button>
    </div>
  );
}
