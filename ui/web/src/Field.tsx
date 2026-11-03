import { useEffect, useId, useRef, useState } from "react";
import { Check, PencilLine } from "lucide-react";
import { useEdits } from "./edits";

export default function Field({
  label,
  value,
  save,
  multiline = false,
  manual = false,
  evidence = "",
  placeholder = "Chưa ghi nhận",
}: {
  label: string;
  value: string;
  save: (value: string) => Promise<boolean>;
  multiline?: boolean;
  manual?: boolean;
  evidence?: string;
  placeholder?: string;
}) {
  const id = useId();
  const [draft, setDraft] = useState(value);
  const [dirty, setDirty] = useState(false);
  const [saving, setSaving] = useState(false);
  const [failed, setFailed] = useState(false);
  const edits = useEdits();
  const local = useRef({ draft: value, dirty: false });
  const inFlight = useRef<Promise<boolean> | null>(null);
  const saveRef = useRef(save);
  saveRef.current = save;
  useEffect(() => {
    if (!dirty) setDraft(value);
  }, [value, dirty]);
  useEffect(
    () => () => {
      edits.pending.delete(id);
    },
    [edits, id],
  );
  async function commit(): Promise<boolean> {
    if (inFlight.current) {
      if (!(await inFlight.current)) return false;
    }
    if (!local.current.dirty) return true;
    const submitted = local.current.draft;
    const task = (async () => {
      setSaving(true);
      const ok = await saveRef.current(submitted);
      setSaving(false);
      setFailed(!ok);
      if (ok && local.current.draft === submitted) {
        local.current.dirty = false;
        setDirty(false);
        edits.pending.delete(id);
      }
      return ok;
    })();
    inFlight.current = task;
    const ok = await task;
    inFlight.current = null;
    return ok && !local.current.dirty;
  }
  const props = {
    id,
    value: draft,
    placeholder,
    onChange: (
      e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>,
    ) => {
      local.current = { draft: e.target.value, dirty: true };
      edits.pending.set(id, commit);
      setDraft(e.target.value);
      setDirty(true);
      setFailed(false);
    },
    onBlur: () => void commit(),
    "aria-describedby": `${id}-status`,
  };
  return (
    <div className="field">
      <label htmlFor={id}>
        {label}
        {manual && <PencilLine size={14} aria-label="Bác sĩ sửa" />}
      </label>
      {multiline ? <textarea {...props} rows={3} /> : <input {...props} />}
      <div
        id={`${id}-status`}
        className={`field-status ${failed ? "danger-text" : ""}`}
      >
        {failed ? (
          <button className="text-button" onClick={() => void commit()}>
            Chưa lưu · Thử lại
          </button>
        ) : saving ? (
          "Đang lưu…"
        ) : dirty ? (
          "Chưa lưu"
        ) : manual ? (
          <>
            <Check size={13} /> Bác sĩ sửa · Đã lưu
          </>
        ) : null}
      </div>
      {evidence && (
        <details className="evidence">
          <summary>Bằng chứng lời đọc</summary>
          <p>{evidence}</p>
        </details>
      )}
    </div>
  );
}
