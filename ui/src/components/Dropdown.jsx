// Single-choice dropdown that opens fast with a short, smooth motion. Keyboard: Enter/Space/↓ open,
// ↑/↓ move, Enter picks, Esc closes; a click outside closes.
import { useEffect, useId, useRef, useState } from "react";

export default function Dropdown({ value, options, onChange, disabled = false, label, className = "" }) {
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(0);
  const root = useRef(null);
  const list = useRef(null);
  const id = useId();
  const current = options.find((o) => o.value === value);

  useEffect(() => {
    if (!open) return undefined;
    const away = (e) => { if (!root.current?.contains(e.target)) setOpen(false); };
    document.addEventListener("pointerdown", away, true);
    return () => document.removeEventListener("pointerdown", away, true);
  }, [open]);

  useEffect(() => {
    if (open) list.current?.children[active]?.scrollIntoView({ block: "nearest" });
  }, [open, active]);

  const show = () => {
    setActive(Math.max(0, options.findIndex((o) => o.value === value)));
    setOpen(true);
  };
  const pick = (o) => {
    setOpen(false);
    if (o.value !== value) onChange(o.value);
  };
  const onKey = (e) => {
    if (disabled) return;
    if (!open && ["Enter", " ", "ArrowDown", "ArrowUp"].includes(e.key)) { e.preventDefault(); show(); return; }
    if (!open) return;
    if (e.key === "Escape") { e.preventDefault(); setOpen(false); }
    else if (e.key === "ArrowDown") { e.preventDefault(); setActive((a) => Math.min(options.length - 1, a + 1)); }
    else if (e.key === "ArrowUp") { e.preventDefault(); setActive((a) => Math.max(0, a - 1)); }
    else if (e.key === "Enter" || e.key === " ") { e.preventDefault(); pick(options[active]); }
    else if (e.key === "Tab") setOpen(false);
  };

  return (
    <div className={`dd ${open ? "open" : ""} ${className}`} ref={root}>
      <button type="button" className="dd-btn" disabled={disabled} aria-haspopup="listbox" aria-expanded={open}
        aria-controls={id} aria-label={label} onClick={() => (open ? setOpen(false) : show())} onKeyDown={onKey}>
        <span className="dd-value">{current?.label ?? "—"}</span>
        {current?.tag && <span className="dd-tag">{current.tag}</span>}
        <svg className="dd-chev" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor"
          strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M6 9l6 6 6-6" /></svg>
      </button>
      {open && (
        <ul className="dd-list" role="listbox" id={id} ref={list} aria-label={label}>
          {options.map((o, i) => (
            <li key={o.value} role="option" aria-selected={o.value === value}
              className={`${i === active ? "active" : ""} ${o.value === value ? "chosen" : ""}`}
              onPointerEnter={() => setActive(i)} onPointerDown={(e) => e.preventDefault()} onClick={() => pick(o)}>
              <span className="dd-check" aria-hidden="true">{o.value === value ? "✓" : ""}</span>
              <span className="dd-opt">{o.label}</span>
              {o.tag && <span className="dd-tag">{o.tag}</span>}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
