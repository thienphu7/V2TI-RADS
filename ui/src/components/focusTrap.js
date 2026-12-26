// Keyboard behaviour of a panel drawn over the page (the native <dialog> has its own): the focus moves in when it
// opens, Tab stays inside, and closing gives it back to what opened it.
import { useEffect, useRef } from "react";

const FOCUSABLE = "a[href], button:not(:disabled), input:not(:disabled), select:not(:disabled), textarea:not(:disabled), [tabindex]:not([tabindex='-1'])";

/** Put the returned ref on the panel; the panel itself needs tabIndex={-1}. */
export function useFocusTrap() {
  const ref = useRef(null);
  useEffect(() => {
    const box = ref.current;
    const back = document.activeElement;
    box.focus();
    const onKey = (e) => {
      if (e.key !== "Tab") return;
      e.stopPropagation(); // a panel opened from another one keeps the key to itself
      const items = [...box.querySelectorAll(FOCUSABLE)].filter((el) => el.offsetParent !== null);
      const first = items[0];
      const last = items.at(-1);
      const at = document.activeElement;
      if (!first) e.preventDefault();
      else if (e.shiftKey && (at === first || at === box)) { e.preventDefault(); last.focus(); }
      else if (!e.shiftKey && at === last) { e.preventDefault(); first.focus(); }
    };
    box.addEventListener("keydown", onKey);
    return () => {
      box.removeEventListener("keydown", onKey);
      if (back?.isConnected) back.focus?.();
    };
  }, []);
  return ref;
}
