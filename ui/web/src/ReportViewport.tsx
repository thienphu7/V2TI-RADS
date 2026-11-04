import { useEffect, useRef, useState } from "react";
import type { ReactNode } from "react";

/** Fit the paper preview without changing its A4 print geometry. */
export default function ReportViewport({ children }: { children: ReactNode }) {
  const container = useRef<HTMLDivElement>(null);
  const [fit, setFit] = useState(true);
  useEffect(() => {
    const element = container.current;
    if (!element || typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(() => {
      const style = getComputedStyle(element);
      const available =
        element.clientWidth -
        parseFloat(style.paddingLeft) -
        parseFloat(style.paddingRight);
      element.style.setProperty(
        "--report-scale",
        String(Math.min(1, Math.max(0.1, available / ((210 * 96) / 25.4)))),
      );
    });
    observer.observe(element);
    return () => observer.disconnect();
  }, []);
  return (
    <div className="report-viewport">
      <div
        className="report-zoom-controls"
        role="group"
        aria-label="Thu phóng bản xem trước"
      >
        <button type="button" aria-pressed={fit} onClick={() => setFit(true)}>
          Vừa chiều rộng
        </button>
        <button type="button" aria-pressed={!fit} onClick={() => setFit(false)}>
          100%
        </button>
      </div>
      <div
        ref={container}
        className="a4-container"
        data-fit={fit ? "true" : undefined}
      >
        {children}
      </div>
    </div>
  );
}
