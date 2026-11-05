// Vertical stack of panels separated by draggable dividers. Sizes are remembered per browser.
import { Children, useRef, useState } from "react";

const MIN_PX = 72;

function load(key, count, defaults) {
  try {
    const saved = JSON.parse(localStorage.getItem(key) || "null");
    if (Array.isArray(saved) && saved.length === count) return saved;
  } catch {
    /* storage unavailable: use defaults */
  }
  return defaults;
}

export default function SplitStack({ storageKey, defaults, className = "", children }) {
  const items = Children.toArray(children);
  const [sizes, setSizes] = useState(() => load(storageKey, items.length, defaults));
  const box = useRef(null);

  const save = (next) => {
    setSizes(next);
    try {
      localStorage.setItem(storageKey, JSON.stringify(next));
    } catch {
      /* keep for this session only */
    }
  };

  // move the divider after panel i by dy pixels
  const move = (i, dy, current) => {
    const total = box.current.getBoundingClientRect().height;
    const sum = current[i] + current[i + 1];
    const minPct = (MIN_PX / total) * 100;
    const a = Math.min(Math.max(current[i] + (dy / total) * 100, minPct), sum - minPct);
    const next = [...current];
    next[i] = a;
    next[i + 1] = sum - a;
    return next;
  };

  const startDrag = (i) => (e) => {
    e.preventDefault();
    const el = e.currentTarget;
    try { el.setPointerCapture(e.pointerId); } catch { /* synthetic or lost pointer */ }
    const startY = e.clientY;
    const startSizes = sizes;
    el.classList.add("dragging");
    const onMove = (ev) => setSizes(move(i, ev.clientY - startY, startSizes));
    const onUp = (ev) => {
      el.removeEventListener("pointermove", onMove);
      el.removeEventListener("pointerup", onUp);
      el.classList.remove("dragging");
      save(move(i, ev.clientY - startY, startSizes));
    };
    el.addEventListener("pointermove", onMove);
    el.addEventListener("pointerup", onUp);
  };

  const onKey = (i) => (e) => {
    if (e.key === "ArrowUp" || e.key === "ArrowDown") {
      e.preventDefault();
      save(move(i, e.key === "ArrowUp" ? -24 : 24, sizes));
    }
  };

  return (
    <div className={`split-stack ${className}`} ref={box}>
      {items.map((child, i) => (
        <div key={i} className="split-item-wrap" style={{ display: "contents" }}>
          <div className="split-item" style={{ flexGrow: sizes[i], flexBasis: 0 }}>{child}</div>
          {i < items.length - 1 && (
            <div className="splitter" role="separator" aria-orientation="horizontal" tabIndex={0}
              aria-label="Kéo để đổi chiều cao" title="Kéo để đổi chiều cao · bấm đúp để đặt lại"
              onPointerDown={startDrag(i)} onKeyDown={onKey(i)} onDoubleClick={() => save(defaults)} />
          )}
        </div>
      ))}
    </div>
  );
}
