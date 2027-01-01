// The report as it will print, with provenance styling and section editing. MÔ TẢ is the longest
// section, so editing it switches the panel into a full-height editor. A right click on a value opens
// its choices right there; on other text it offers to edit that section.
import { useEffect, useLayoutEffect, useRef, useState } from "react";
import Dropdown from "../components/Dropdown.jsx";
import { age, fmtDate, fmtOrderTime, genderLabel, isCommitEnter } from "../util.js";
import { sectionText } from "./saveGuard.js";

const QUICK_SECTIONS = ["diagnosis", "technique"];

const SPAN_TITLES = {
  suggested: "Gợi ý từ giọng nói – chưa xác nhận · chuột phải để sửa",
  default: "Mô tả mặc định – bác sĩ chưa đọc, cần xác nhận",
  missing: "Chưa có thông tin · chuột phải để điền",
  confirmed: "Chuột phải để sửa",
};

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

function Span({ sp, onFieldClick }) {
  if (["text", "record", "edited", "default_confirmed"].includes(sp.status) && !sp.field) return sp.text;
  return (
    <span className={`s-${sp.status}`} data-field={sp.field || undefined} data-default={sp.default_key || undefined}
      title={SPAN_TITLES[sp.status]} onClick={sp.field ? () => onFieldClick(sp.field) : undefined}>{sp.text}</span>
  );
}

/** Small editor at the pointer, closed by Esc, a click outside, or scrolling the report. */
function ContextEditor({ menu, onClose, children }) {
  const ref = useRef(null);
  const [pos, setPos] = useState({ left: menu.x, top: menu.y });
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return;
    const { width, height } = el.getBoundingClientRect();
    const pad = 12;
    setPos({
      left: Math.max(pad, Math.min(menu.x, window.innerWidth - width - pad)),
      top: menu.y + height + pad > window.innerHeight ? Math.max(pad, menu.y - height - 6) : menu.y + 6,
    });
  }, [menu]);
  useEffect(() => {
    const away = (e) => { if (ref.current && !ref.current.contains(e.target)) onClose(); };
    const key = (e) => { if (e.key === "Escape") onClose(); };
    document.addEventListener("pointerdown", away, true);
    document.addEventListener("keydown", key);
    return () => {
      document.removeEventListener("pointerdown", away, true);
      document.removeEventListener("keydown", key);
    };
  }, [onClose]);
  return <div className="ctx-pop" ref={ref} style={pos} role="dialog" aria-label="Sửa nhanh trên báo cáo">{children}</div>;
}

/** Short sections (diagnosis, technique) edited in the right-click popup: Enter or a click outside
 *  saves, Shift+Enter adds a line, Esc leaves it unchanged. */
function QuickSectionEdit({ title, initial, shown, onSave, onClose }) {
  const [text, setText] = useState(initial);
  const [base] = useState(shown); // the section when the editor opened: what this edit replaces
  const ref = useRef(null);
  const latest = useRef(initial);
  const cancelled = useRef(false);
  latest.current = text;
  useLayoutEffect(() => {
    const el = ref.current;
    el.style.height = "auto";
    el.style.height = `${el.scrollHeight + 2}px`;
  }, [text]);
  useEffect(() => {
    ref.current?.focus();
    ref.current?.select();
    // closing by a click outside also saves
    return () => {
      if (!cancelled.current && latest.current.trim() !== initial.trim()) onSave(latest.current.trim(), base);
    };
  }, []); // eslint-disable-line react-hooks/exhaustive-deps
  return (
    <div className="ctx-quick">
      <div className="attr-label">{title}</div>
      <textarea ref={ref} value={text} rows={1} spellCheck={false} onChange={(e) => setText(e.target.value)}
        onKeyDown={(e) => {
          if (isCommitEnter(e)) { e.preventDefault(); onClose(); }
          if (e.key === "Escape") { cancelled.current = true; }
        }} />
    </div>
  );
}

function SectionEditor({ sec, initial, onSave, onCancel, full, focusLine = null }) {
  const [text, setText] = useState(initial);
  const [base] = useState(() => sectionText(sec)); // what this edit replaces; dictation may move on meanwhile
  const keys = (e) => {
    if (e.key === "Escape") onCancel();
    if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) onSave(text, base);
  };
  return (
    <div className={full ? "focus-editor" : "section editing"}>
      <div className="section-head">
        <h3>{full ? `Đang sửa ${sec.title}` : `${sec.title}:`}</h3>
        <div className="acts">
          <button className="btn ghost" onClick={onCancel}>Hủy</button>
          <button className="btn primary" onClick={() => onSave(text, base)}>Lưu</button>
        </div>
      </div>
      <AutoTextarea className={full ? "big" : ""} value={text} onChange={setText} onKeyDown={keys}
        minRows={full ? 18 : 2} autoFocus selectLine={focusLine} />
    </div>
  );
}

export default function ReportPanel({
  report, templates, readonly, onFieldClick, onTemplateChange, onTemplateEdit, onSaveSection, onRestoreSection,
  onSign, editField, children,
}) {
  const [editing, setEditing] = useState(null);
  const [focusLine, setFocusLine] = useState(null); // line to select when an editor opens from a right click
  const [menu, setMenu] = useState(null); // right-click editor on a value: { x, y, field }
  const closeMenu = () => setMenu(null);
  const onContextMenu = (e) => {
    if (readonly || !editField) return; // keep the browser menu (copy, …) when nothing can be edited
    const span = e.target.closest("[data-field]");
    const sec = e.target.closest("[data-key]");
    if (!span && !sec) return;
    e.preventDefault();
    if (span) { setMenu({ x: e.clientX, y: e.clientY, field: span.dataset.field }); return; }
    // short sections are edited right in the popup
    if (QUICK_SECTIONS.includes(sec.dataset.key)) {
      setMenu({ x: e.clientX, y: e.clientY, section: sec.dataset.key });
      return;
    }
    // any other text: open that section's editor on the line clicked
    const line = e.target.closest("[data-line]");
    setMenu(null);
    setFocusLine(line ? Number(line.dataset.line) : 0);
    setEditing(sec.dataset.key);
  };
  const r = report;
  const p = r.patient;
  const sections = Object.fromEntries(r.report.sections.map((s) => [s.key, s]));
  useEffect(() => { if (readonly) setEditing(null); }, [readonly]);

  const save = async (key, text, base) => {
    setEditing(null);
    setFocusLine(null);
    await onSaveSection(key, text, base);
  };
  const initialText = (sec) => (sec.key === "diagnosis" && sec.lines[0]?.spans[0]?.status === "missing"
    ? "" : sectionText(sec));

  if (editing === "description") {
    const sec = sections.description;
    return (
      <section className="left">
        <SectionEditor sec={sec} initial={initialText(sec)} full focusLine={focusLine}
          onSave={(t, base) => save("description", t, base)} onCancel={() => { setEditing(null); setFocusLine(null); }} />
        {children}
      </section>
    );
  }

  const renderSection = (sec) => {
    if (editing === sec.key) {
      return <SectionEditor key={sec.key} sec={sec} initial={initialText(sec)} focusLine={focusLine}
        onSave={(t, base) => save(sec.key, t, base)} onCancel={() => { setEditing(null); setFocusLine(null); }} />;
    }
    return (
      <div className={`section sec-${sec.key}`} data-key={sec.key} key={sec.key}>
        <div className="section-head">
          <h3>{sec.title}:</h3>
          {!readonly && (
            <div className="acts">
              {sec.edited && <button className="link" title="Bỏ bản sửa tay, hiển thị lại nội dung tạo từ các thông tin của ca"
                onClick={() => onRestoreSection(sec)}>Về nội dung tự động</button>}
              <button className="link" onClick={() => { setFocusLine(null); setEditing(sec.key); }}>Sửa</button>
            </div>
          )}
        </div>
        <div className="lines">
          {sec.lines.map((l, i) => (
            <div key={i} className={`line i${l.indent}`} data-line={i}>
              {l.spans.map((sp, j) => <Span key={j} sp={sp} onFieldClick={onFieldClick} />)}
            </div>
          ))}
        </div>
      </div>
    );
  };

  return (
    <section className="left">
      {/* one header row for the report column: title, the template in use, template settings */}
      <div className="toolbar rp-head">
        <h2 className="rp-title">Báo cáo</h2>
        <Dropdown label="Mẫu báo cáo" value={r.template_id} disabled={readonly} onChange={onTemplateChange}
          options={templates.map((t) => ({ value: t.id, label: t.name, tag: t.builtin ? null : "tùy chỉnh" }))} />
        {onTemplateEdit && <button className="link rp-edit" disabled={readonly} onClick={onTemplateEdit}>Tùy chỉnh mẫu</button>}
      </div>
      <div className="report-scroll" onScroll={menu ? closeMenu : undefined}>
        <div className="paper" onContextMenu={onContextMenu}>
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
      {menu && (
        <ContextEditor menu={menu} onClose={closeMenu}>
          {menu.field ? editField(menu.field, closeMenu) : (
            <QuickSectionEdit title={sections[menu.section]?.title} initial={initialText(sections[menu.section])}
              shown={sectionText(sections[menu.section])} onSave={(t, base) => onSaveSection(menu.section, t, base)} onClose={closeMenu} />
          )}
        </ContextEditor>
      )}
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
        <input className="sign" aria-label={label} value={v} placeholder={`Tên ${label.toLowerCase()}`} onChange={(e) => setV(e.target.value)}
          onBlur={() => v !== value && onSave(v)} onKeyDown={(e) => isCommitEnter(e) && e.target.blur()} />
      )}
    </div>
  );
}
