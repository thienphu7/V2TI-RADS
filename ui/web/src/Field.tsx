import { useEffect, useId, useRef, useState } from "react";
import { Check, PencilLine } from "lucide-react";
import { useEdits } from "./edits";

export interface FieldOption {
  label: string;
  value: string;
  points?: string;
}

export default function Field({
  label,
  value,
  save,
  multiline = false,
  manual = false,
  evidence = "",
  placeholder = "Chưa ghi nhận",
  path,
  options,
  isEditMode = false,
}: {
  label: string;
  value: string;
  save: (value: string) => Promise<boolean>;
  multiline?: boolean;
  manual?: boolean;
  evidence?: string;
  placeholder?: string;
  path?: string;
  options?: (FieldOption | string)[];
  isEditMode?: boolean;
}) {
  const id = useId();
  const [draft, setDraft] = useState(value);
  const [dirty, setDirty] = useState(false);
  const [saving, setSaving] = useState(false);
  const [failed, setFailed] = useState(false);
  const [showCustomInput, setShowCustomInput] = useState(false);
  const [isLocallyEditing, setIsLocallyEditing] = useState(false);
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

  const normOptions: FieldOption[] = options
    ? options.map((opt) =>
        typeof opt === "string" ? { label: opt, value: opt } : opt,
      )
    : [];

  const handleSelectOption = async (optVal: string) => {
    local.current = { draft: optVal, dirty: true };
    setDraft(optVal);
    setDirty(true);
    setFailed(false);
    setSaving(true);
    const ok = await saveRef.current(optVal);
    setSaving(false);
    setFailed(!ok);
    if (ok) {
      local.current.dirty = false;
      setDirty(false);
      edits.pending.delete(id);
      if (!isEditMode) {
        setIsLocallyEditing(false);
      }
    }
  };

  const isMatchedOption = (optVal: string) => {
    if (!draft) return false;
    const d = draft.trim().toLowerCase();
    const v = optVal.trim().toLowerCase();
    if (d === v) return true;
    if (v === "không có ổ tăng âm" && (d.includes("không có") || d === "không")) return true;
    if (v === "vi vôi hóa" && d.includes("vi vôi hóa")) return true;
    if (v.includes("vôi hóa to") && d.includes("vôi hóa to")) return true;
    if (v === "vôi hóa viền" && d.includes("vôi hóa viền")) return true;
    if (v.includes("bờ gai") && (d.includes("bờ gai") || d.includes("thùy múi"))) return true;
    if (v === "nhẵn" && (d === "đều" || d === "nhẵn")) return true;
    return false;
  };

  const isExpanded = Boolean(isEditMode || isLocallyEditing);
  const matchedOption = normOptions.find((opt) => isMatchedOption(opt.value));
  const hasOptionSelected = normOptions.some((opt) => isMatchedOption(opt.value));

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
    <div className={`field ${normOptions.length > 0 ? "field-with-chips" : ""}`} data-field-path={path}>
      <div className="field-header">
        <label htmlFor={id}>
          {label}
          {manual && <PencilLine size={14} aria-label="Bác sĩ sửa" />}
        </label>
        {normOptions.length > 0 && isExpanded && (
          <div className="field-header-actions">
            {isLocallyEditing && !isEditMode && (
              <button
                type="button"
                className="field-toggle-custom"
                onClick={() => setIsLocallyEditing(false)}
                title="Thu gọn bảng chọn"
              >
                Thu gọn
              </button>
            )}
            <button
              type="button"
              className="field-toggle-custom"
              onClick={() => setShowCustomInput(!showCustomInput)}
              title="Nhập văn bản tùy ý ngoài danh mục ACR"
            >
              {showCustomInput ? "Ẩn ô nhập tay" : "Tự nhập"}
            </button>
          </div>
        )}
      </div>

      {normOptions.length > 0 && !isExpanded ? (
        <div className="acr-compact-view">
          {matchedOption ? (
            <button
              type="button"
              className="acr-chip-summary selected"
              onClick={() => setIsLocallyEditing(true)}
              title="Nhấp để sửa giá trị này (hoặc bấm F2 để sửa tất cả)"
            >
              <span className="summary-value">{matchedOption.label}</span>
              {matchedOption.points && (
                <span className="chip-badge">{matchedOption.points}</span>
              )}
              <span className="summary-edit-hint">
                <PencilLine size={12} /> Sửa
              </span>
            </button>
          ) : draft.trim() ? (
            <button
              type="button"
              className="acr-chip-summary custom"
              onClick={() => setIsLocallyEditing(true)}
              title="Giá trị tùy chỉnh · Nhấp để sửa"
            >
              <span className="summary-value">{draft}</span>
              <span className="summary-edit-hint">
                <PencilLine size={12} /> Sửa
              </span>
            </button>
          ) : (
            <button
              type="button"
              className="acr-chip-summary empty"
              onClick={() => setIsLocallyEditing(true)}
              title="Chưa ghi nhận · Nhấp để chọn nhanh"
            >
              <span className="summary-placeholder">[Chưa ghi nhận]</span>
              <span className="summary-edit-hint">+ Chọn</span>
            </button>
          )}
        </div>
      ) : (
        <>
          {normOptions.length > 0 && (
            <div className="acr-chips" role="radiogroup" aria-label={label}>
              {normOptions.map((opt) => {
                const selected = isMatchedOption(opt.value);
                return (
                  <button
                    key={opt.value}
                    type="button"
                    role="radio"
                    aria-checked={selected}
                    className={`acr-chip ${selected ? "selected" : ""}`}
                    onClick={() => void handleSelectOption(opt.value)}
                  >
                    <span className="chip-label">{opt.label}</span>
                    {opt.points && <span className="chip-badge">{opt.points}</span>}
                  </button>
                );
              })}
            </div>
          )}

          {(normOptions.length === 0 ||
            showCustomInput ||
            (!hasOptionSelected && Boolean(draft))) && (
            <div className={normOptions.length > 0 ? "custom-input-wrapper" : ""}>
              {multiline ? <textarea {...props} rows={3} /> : <input {...props} />}
            </div>
          )}
        </>
      )}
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
    </div>
  );
}
