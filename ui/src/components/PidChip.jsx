// PID with one-click copy, used wherever the PID identifies a case.
import { useState } from "react";
import { toast } from "../util.js";
import { Icon } from "./common.jsx";

/** PID with a one-click copy, for pasting into other hospital systems. */
export default function PidChip({ pid, label = true }) {
  const [done, setDone] = useState(false);
  async function copy() {
    try {
      await navigator.clipboard.writeText(String(pid));
      setDone(true);
      setTimeout(() => setDone(false), 1500);
    } catch {
      toast("Trình duyệt không cho phép sao chép");
    }
  }
  return (
    <button className={`cl-pid ${done ? "done" : ""}`} onClick={copy} title="Bấm để sao chép PID">
      <span className="cl-pid-num">{label ? `PID ${pid}` : pid}</span>
      <span className="cl-pid-act" aria-hidden="true">
        <Icon name={done ? "tick" : "copy"} size={13} strokeWidth={2.2} />
      </span>
      <span className="cl-pid-label" aria-hidden="true">Đã chép PID</span>
      <span className="sr-only" aria-live="polite">{done ? "Đã sao chép PID" : ""}</span>
    </button>
  );
}
