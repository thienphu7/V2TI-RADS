import { useEffect, useRef } from "react";
import type { ReactNode } from "react";

export default function Modal({
  children,
  label,
  close,
  drawer = false,
}: {
  children: ReactNode;
  label: string;
  close: () => void;
  drawer?: boolean;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    dialog.current?.showModal();
  }, []);
  return (
    <dialog
      ref={dialog}
      className={drawer ? "native-dialog drawer-dialog" : "native-dialog"}
      aria-labelledby={label}
      onCancel={close}
      onClick={(e) => {
        if (e.target === dialog.current) close();
      }}
    >
      {children}
    </dialog>
  );
}
