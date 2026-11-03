import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError, request } from "./api";
import type { Command, Config, Snapshot } from "./types";

export function useWorkspace() {
  const [config, setConfig] = useState<Config | null>(null);
  const [state, setState] = useState<Snapshot | null>(null);
  const current = useRef<Snapshot | null>(null);
  const queue = useRef<Promise<unknown>>(Promise.resolve());
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(0);
  const apply = useCallback((next: Snapshot) => {
    current.current = next;
    setState(next);
    sessionStorage.setItem("v2t-session", next.session_id);
  }, []);
  const load = useCallback(async () => {
    setError("");
    try {
      setConfig(await request<Config>("/config"));
      const id = sessionStorage.getItem("v2t-session");
      if (id) {
        try {
          apply(await request<Snapshot>(`/sessions/${id}`));
          return;
        } catch (e) {
          if (!(e instanceof ApiError && e.status === 404)) throw e;
        }
      }
      apply(await request<Snapshot>("/sessions", "POST", {}));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Không kết nối được máy chủ.");
    }
  }, [apply]);
  useEffect(() => {
    void load();
  }, [load]);

  const send = useCallback(
    (command: Command): Promise<Snapshot | null> => {
      const origin = current.current?.session_id;
      const eventSequence = (current.current?.sequence ?? -1) + 1;
      setBusy((n) => n + 1);
      const task = queue.current.then(async () => {
        const before = current.current;
        if (!before || origin !== before.session_id) {
          setBusy((n) => Math.max(0, n - 1));
          return null;
        }
        try {
          const next = await request<Snapshot>(
            `/sessions/${origin}/actions`,
            "POST",
            {
              ...command,
              revision: before.revision,
              ...(command.kind === "event" ? { sequence: eventSequence } : {}),
            },
          );
          if (current.current?.session_id === origin) apply(next);
          setError("");
          return next;
        } catch (e) {
          setError(e instanceof Error ? e.message : "Không thể lưu thay đổi.");
          if (e instanceof ApiError && e.status === 409) {
            try {
              apply(await request<Snapshot>(`/sessions/${origin}`));
            } catch {
              /* Keep local buffers. */
            }
          }
          return null;
        } finally {
          setBusy((n) => Math.max(0, n - 1));
        }
      });
      queue.current = task;
      return task;
    },
    [apply],
  );

  const create = async (scenario: string, benchmark_id: string | null) => {
    await queue.current;
    setBusy((n) => n + 1);
    try {
      apply(
        await request<Snapshot>("/sessions", "POST", {
          scenario,
          benchmark_id,
        }),
      );
      setError("");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Không thể tạo phiên.");
    } finally {
      setBusy((n) => n - 1);
    }
  };
  return { config, state, error, busy: busy > 0, send, create, reload: load };
}
