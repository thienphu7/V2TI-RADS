// Single-choice dropdown that opens fast with a short, smooth motion. Keyboard: Enter/Space/↓ open,
// ↑/↓ move, Enter picks, Esc closes; a click outside closes. An option is { value, label } and may carry
// `tag`, `detail` (a second line), `count` and `group` (a heading over neighbours that share it). A long list opens
// with a search box that holds the focus. Inside a dialog the list is placed over the page, so the dialog's scrolling
// body does not cut it.
import { Fragment, useEffect, useId, useLayoutEffect, useRef, useState } from "react";
import { SEARCH_FROM, searchOptions } from "./optionSearch.js";

export default function Dropdown({ value, options, onChange, disabled = false, label, className = "" }) {
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(0);
  const [query, setQuery] = useState("");
  const root = useRef(null);
  const button = useRef(null);
  const list = useRef(null);
  const [place, setPlace] = useState(null); // in a dialog: where the list goes, fixed to the window
  const id = useId();
  const current = options.find((o) => o.value === value);
  const searchable = options.length >= SEARCH_FROM;
  const shown = searchable ? searchOptions(options, query) : options;
  const activeId = open && shown[active] ? `${id}-${active}` : undefined;

  useEffect(() => {
    if (!open) return undefined;
    const away = (e) => { if (!root.current?.contains(e.target)) setOpen(false); };
    document.addEventListener("pointerdown", away, true);
    return () => document.removeEventListener("pointerdown", away, true);
  }, [open]);

  useEffect(() => {
    if (open) document.getElementById(`${id}-${active}`)?.scrollIntoView({ block: "nearest" });
  }, [open, active, id]);

  useLayoutEffect(() => {
    if (!open || !root.current.closest("dialog")) return undefined;
    const fit = () => {
      const b = button.current.getBoundingClientRect();
      const below = window.innerHeight - b.bottom - 14;
      const above = b.top - 14;
      const up = below < 240 && above > below;
      setPlace({ position: "fixed", left: b.left, width: b.width, minWidth: 0, maxWidth: "none", "--dd-room": `${up ? above : below}px`,
        ...(up ? { top: "auto", bottom: window.innerHeight - b.top + 6 } : { top: b.bottom + 6 }) });
    };
    fit();
    window.addEventListener("resize", fit);
    document.addEventListener("scroll", fit, true);
    return () => {
      window.removeEventListener("resize", fit);
      document.removeEventListener("scroll", fit, true);
      setPlace(null);
    };
  }, [open]);

  useEffect(() => { if (disabled) setOpen(false); }, [disabled]);

  const show = () => {
    setQuery("");
    setActive(Math.max(0, options.findIndex((o) => o.value === value)));
    setOpen(true);
  };
  // the search box goes away with the list, so the focus returns to the button
  const close = () => {
    setOpen(false);
    if (searchable) button.current?.focus();
  };
  const pick = (o) => {
    if (!o) return;
    close();
    if (o.value !== value) onChange(o.value);
  };
  const onKey = (e) => {
    if (disabled) return;
    if (!open && ["Enter", " ", "ArrowDown", "ArrowUp"].includes(e.key)) { e.preventDefault(); show(); return; }
    if (!open) return;
    const typing = e.target.tagName === "INPUT";
    if (typing && e.nativeEvent.isComposing) return; // a Vietnamese input method is still building the word
    if (e.key === "Escape") { e.preventDefault(); close(); }
    else if (e.key === "ArrowDown") { e.preventDefault(); setActive((a) => Math.min(shown.length - 1, a + 1)); }
    else if (e.key === "ArrowUp") { e.preventDefault(); setActive((a) => Math.max(0, a - 1)); }
    else if (e.key === "Enter" || (e.key === " " && !typing)) { e.preventDefault(); pick(shown[active]); }
    else if (e.key === "Tab") setOpen(false);
  };

  return (
    <div className={`dd ${open ? "open" : ""} ${className}`} ref={root} onKeyDown={onKey}>
      <button type="button" className="dd-btn" ref={button} disabled={disabled} aria-haspopup="listbox" aria-expanded={open}
        aria-controls={id} aria-label={current ? `${label}: ${current.label}` : label}
        aria-activedescendant={searchable ? undefined : activeId} onClick={() => (open ? close() : show())}>
        <span className="dd-value">{current?.label ?? "—"}{current?.detail && <small>{current.detail}</small>}</span>
        {current?.tag && <span className="dd-tag">{current.tag}</span>}
        {current?.count !== undefined && <span className="dd-count">{current.count}</span>}
        <svg className="dd-chev" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor"
          strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M6 9l6 6 6-6" /></svg>
      </button>
      {open && (
        <div className="dd-pop" style={place ?? undefined}>
          {searchable && (
            <input className="dd-search" type="text" autoFocus autoComplete="off" placeholder="Tìm nhanh…" value={query}
              role="combobox" aria-expanded="true" aria-controls={id} aria-label={`${label}: tìm`} aria-activedescendant={activeId}
              onChange={(e) => { setQuery(e.target.value); setActive(0); }} />
          )}
          <ul className="dd-list" role="listbox" id={id} ref={list} aria-label={label}>
            {shown.map((o, i) => (
              <Fragment key={o.value}>
              {o.group && o.group !== shown[i - 1]?.group && <li className="dd-group" role="presentation">{o.group}</li>}
              <li id={`${id}-${i}`} role="option" aria-selected={o.value === value}
                className={`${i === active ? "active" : ""} ${o.value === value ? "chosen" : ""}`}
                onPointerEnter={() => setActive(i)} onPointerDown={(e) => e.preventDefault()} onClick={() => pick(o)}>
                <span className="dd-check" aria-hidden="true">{o.value === value ? "✓" : ""}</span>
                <span className="dd-opt">{o.label}{o.detail && <small>{o.detail}</small>}</span>
                {o.tag && <span className="dd-tag">{o.tag}</span>}
                {o.count !== undefined && <span className="dd-count">{o.count}</span>}
              </li>
              </Fragment>
            ))}
          </ul>
          {!shown.length && <p className="dd-none" role="status">Không tìm thấy.</p>}
        </div>
      )}
    </div>
  );
}
