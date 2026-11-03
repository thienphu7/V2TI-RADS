import { createContext, useContext, useEffect, useRef } from "react";
import type { ReactNode } from "react";

type Edits = {
  pending: Map<string, () => Promise<boolean>>;
  flush: () => Promise<boolean>;
};
const EditContext = createContext<Edits>({
  pending: new Map(),
  flush: async () => true,
});
export function EditProvider({ children }: { children: ReactNode }) {
  const edits = useRef<Edits>({
    pending: new Map(),
    flush: async (): Promise<boolean> => {
      for (const save of [...edits.current.pending.values()])
        if (!(await save())) return false;
      return edits.current.pending.size === 0;
    },
  });
  useEffect(() => {
    const beforeUnload = (event: BeforeUnloadEvent) => {
      if (edits.current.pending.size) {
        event.preventDefault();
        event.returnValue = "";
      }
    };
    window.addEventListener("beforeunload", beforeUnload);
    return () => window.removeEventListener("beforeunload", beforeUnload);
  }, []);
  return <EditContext value={edits.current}>{children}</EditContext>;
}
export const useEdits = () => useContext(EditContext);
