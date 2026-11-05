// Left panel: the report as it will print, with provenance styling and section editing.
// MÔ TẢ is the longest section, so editing it switches the panel into a full-height editor.
import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { age, fmtDate, fmtOrderTime, genderLabel } from "../util.js";

const SPAN_TITLES = {
  suggested: "Gợi ý từ giọng nói – chưa xác nhận",
  default: "Mô tả mặc định – bác sĩ chưa đọc, cần xác nhận",
  missing: "Chưa có thông tin",
};

function sectionText(sec) {
  return sec.lines.map((l) => "  ".repeat(l.indent) + l.spans.map((s) => s.text).join("")).join("\n");
}

function AutoTextarea({ value, onChange, onKeyDown, className = "", minRows = 3, autoFocus }) {
  const ref = useRef(null);
  useLayoutEffect(() => {
    const el = ref.current;
    el.style.height = "auto";
    el.style.height = `${el.scrollHeight + 2}px`;
  }, [value]);
  return <textarea ref={ref} className={className} value={value} rows={minRows} autoFocus={autoFocus}
    onChange={(e) => onChange(e.target.value)} onKeyDown={onKeyDown} spellCheck={false} />;
}

function Span({ sp, onFieldClick }) {
  if (["text", "record", "edited", "default_confirmed"].includes(sp.status) && !sp.field) return sp.text;
  return (
    <span className={`s-${sp.status}`} data-field={sp.field || undefined} data-default={sp.default_key || undefined}
      title={SPAN_TITLES[sp.status]} onClick={sp.field ? () => onFieldClick(sp.field) : undefined}>{sp.text}</span>
  );
}

function SectionEditor({ sec, initial, onSave, onCancel, full }) {
  const [text, setText] = useState(initial);
  const keys = (e) => {
    if (e.key === "Escape") onCancel();
    if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) onSave(text);
  };
  return (
    <div className={full ? "focus-editor" : "section editing"}>
      <div className="section-head">
        <h3>{full ? `Đang sửa ${sec.title}` : `${sec.title}:`}</h3>
        <div className="acts">
          <span className="muted small">Ctrl+Enter lưu · Esc hủy</span>
          <button className="btn ghost" onClick={onCancel}>Hủy</button>
          <button className="btn primary" onClick={() => onSave(text)}>Lưu</button>
        </div>
      </div>
      <AutoTextarea className={full ? "big" : ""} value={text} onChange={setText} onKeyDown={keys}
        minRows={full ? 18 : 2} autoFocus />
    </div>
  );
}

export default function ReportPanel({
  report, templates, readonly, onFieldClick, onTemplateChange, onTemplateEdit, onSaveSection,
  onSign, children,
}) {
  const [editing, setEditing] = useState(null);
  const r = report;
  const p = r.patient;
  const sections = Object.fromEntries(r.report.sections.map((s) => [s.key, s]));
  useEffect(() => { if (readonly) setEditing(null); }, [readonly]);

  const save = async (key, text) => {
    setEditing(null);
    await onSaveSection(key, text);
  };
  const initialText = (sec) => (sec.key === "diagnosis" && sec.lines[0]?.spans[0]?.status === "missing"
    ? "" : sectionText(sec));

  if (editing === "description") {
    const sec = sections.description;
    return (
      <section className="left">
        <SectionEditor sec={sec} initial={initialText(sec)} full
          onSave={(t) => save("description", t)} onCancel={() => setEditing(null)} />
        {children}
      </section>
    );
  }

  const renderSection = (sec) => {
    if (editing === sec.key) {
      return <SectionEditor key={sec.key} sec={sec} initial={initialText(sec)}
        onSave={(t) => save(sec.key, t)} onCancel={() => setEditing(null)} />;
    }
    return (
      <div className={`section sec-${sec.key}`} data-key={sec.key} key={sec.key}>
        <div className="section-head">
          <h3>{sec.title}:</h3>
          {!readonly && (
            <div className="acts"><button className="link" onClick={() => setEditing(sec.key)}>Sửa</button></div>
          )}
        </div>
        <div className="lines">
          {sec.lines.map((l, i) => (
            <div key={i} className={`line i${l.indent}`}>
              {l.spans.map((sp, j) => <Span key={j} sp={sp} onFieldClick={onFieldClick} />)}
            </div>
          ))}
        </div>
      </div>
    );
  };

  return (
    <section className="left">
      <div className="toolbar">
        <label>Mẫu báo cáo
          <select value={r.template_id} disabled={readonly} onChange={(e) => onTemplateChange(e.target.value)}>
            {templates.map((t) => <option key={t.id} value={t.id}>{t.name}{t.builtin ? "" : " (tùy chỉnh)"}</option>)}
          </select>
        </label>
        <button className="link" disabled={readonly} onClick={onTemplateEdit}>Tùy chỉnh mẫu</button>
      </div>
      <div className="report-scroll">
        <div className="paper">
          <div className="pinfo">
            <Info k="Bệnh nhân" v={<b>{p.full_name}</b>} />
            <Info k="PID" v={p.pid} />
            <Info k="Giới tính" v={genderLabel(p.gender)} />
            <Info k="Ngày sinh" v={`${fmtDate(p.date_of_birth)} (${age(p.date_of_birth)} tuổi)`} />
            <Info k="Ngày chỉ định" v={fmtOrderTime(r.order.ordered_at)} />
            <Info k="Loại khám" v={r.order.exam_type} />
            <Info k="Dịch vụ" v={r.order.service} />
            <Info k="RPID" v={r.order.rpid} />
            <Info k="Tên chỉ định" v={r.order.order_name} wide />
            <SignField label="Bác sĩ" value={r.doctor_name} readonly={readonly} onSave={(v) => onSign("doctor_name", v)} />
            <SignField label="Thư ký" value={r.typist_name} readonly={readonly} onSave={(v) => onSign("typist_name", v)} />
          </div>
          <div className="sec-row">
            {renderSection(sections.diagnosis)}
            {renderSection(sections.technique)}
          </div>
          {renderSection(sections.description)}
          {renderSection(sections.conclusion)}
        </div>
      </div>
      {children}
    </section>
  );
}

function Info({ k, v, wide = false }) {
  return <div className={wide ? "wide" : ""}><span className="k">{k}</span><span className="v">{v}</span></div>;
}

function SignField({ label, value, readonly, onSave }) {
  const [v, setV] = useState(value);
  useEffect(() => setV(value), [value]);
  return (
    <div><span className="k">{label}</span>
      {readonly ? <span className="v">{value || "—"}</span> : (
        <input className="sign" value={v} placeholder={`Tên ${label.toLowerCase()}`} onChange={(e) => setV(e.target.value)}
          onBlur={() => v !== value && onSave(v)} onKeyDown={(e) => e.key === "Enter" && e.target.blur()} />
      )}
    </div>
  );
}
