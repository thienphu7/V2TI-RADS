import { useEffect, useId, useRef, useState } from "react";
import { Check, PencilLine, X } from "lucide-react";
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
  placeholder = "Chưa ghi nhận",
  path,
  options,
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
}) {
  const id = useId();
  const [draft, setDraft] = useState(value);
  const [dirty, setDirty] = useState(false);
  const [saving, setSaving] = useState(false);
  const [failed, setFailed] = useState(false);
  const [saved, setSaved] = useState(false);
  const [showCustomInput, setShowCustomInput] = useState(false);
  const [expanded, setExpanded] = useState(false);
  const [position, setPosition] = useState({
    left: 0,
    top: 0,
    width: 320,
    maxHeight: 320,
  });
  const root = useRef<HTMLDivElement>(null);
  const chooser = useRef<HTMLDivElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const edits = useEdits();
  const local = useRef({ draft: value, dirty: false });
  const inFlight = useRef<Promise<boolean> | null>(null);
  const saveRef = useRef(save);
  saveRef.current = save;
  useEffect(() => {
    if (!dirty) {
      setDraft(value);
      local.current.draft = value;
    }
  }, [value, dirty]);
  useEffect(
    () => () => {
      edits.pending.delete(id);
    },
    [edits, id],
  );

  useEffect(() => {
    const otherOpened = (event: Event) => {
      if ((event as CustomEvent<string>).detail !== id) setExpanded(false);
    };
    document.addEventListener("v2t-field-open", otherOpened);
    return () => document.removeEventListener("v2t-field-open", otherOpened);
  }, [id]);

  useEffect(() => {
    if (!expanded) return;
    const place = () => {
      const rect = trigger.current?.getBoundingClientRect();
      if (!rect) return;
      const width = Math.min(380, window.innerWidth - 24);
      const toolbarTop =
        document.querySelector(".workflow-toolbar")?.getBoundingClientRect()
          .top ?? window.innerHeight;
      const headerBottom =
        document.querySelector(".topbar")?.getBoundingClientRect().bottom ?? 0;
      const minTop = Math.max(12, Math.min(headerBottom + 8, 100));
      const bottom = Math.min(window.innerHeight - 12, toolbarTop - 8);
      const below = bottom - rect.bottom - 4;
      const above = rect.top - minTop - 4;
      const height = Math.min(
        chooser.current?.scrollHeight || 360,
        360,
        bottom - minTop,
      );
      const top =
        below >= height
          ? rect.bottom + 4
          : above >= height
            ? rect.top - height - 4
            : Math.max(minTop, Math.min(rect.bottom + 4, bottom - height));
      setPosition({
        left: Math.max(12, Math.min(rect.left, window.innerWidth - width - 12)),
        top,
        width,
        maxHeight: Math.max(80, height),
      });
    };
    const outside = (event: PointerEvent) => {
      if (!root.current?.contains(event.target as Node)) setExpanded(false);
    };
    const key = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        event.preventDefault();
        setExpanded(false);
        trigger.current?.focus();
      }
    };
    place();
    chooser.current
      ?.querySelector<HTMLButtonElement>(
        '[aria-checked="true"], [role="radio"]',
      )
      ?.focus();
    document.addEventListener("pointerdown", outside);
    document.addEventListener("keydown", key);
    window.addEventListener("resize", place);
    window.addEventListener("scroll", place, true);
    return () => {
      document.removeEventListener("pointerdown", outside);
      document.removeEventListener("keydown", key);
      window.removeEventListener("resize", place);
      window.removeEventListener("scroll", place, true);
    };
  }, [expanded]);

  async function commit(): Promise<boolean> {
    if (inFlight.current) {
      if (!(await inFlight.current)) return false;
      return commit();
    }
    if (!local.current.dirty) return true;
    const submitted = local.current.draft;
    const task = (async () => {
      setSaving(true);
      let ok = false;
      try {
        ok = await saveRef.current(submitted);
      } catch {
        ok = false;
      }
      setSaving(false);
      setFailed(!ok);
      if (ok && local.current.draft === submitted) {
        local.current.dirty = false;
        setDirty(false);
        setSaved(true);
        edits.pending.delete(id);
      }
      return ok;
    })();
    inFlight.current = task;
    const ok = await task;
    if (inFlight.current === task) inFlight.current = null;
    return ok && !local.current.dirty;
  }

  function change(next: string) {
    local.current = { draft: next, dirty: true };
    edits.pending.set(id, commit);
    setDraft(next);
    setDirty(true);
    setFailed(false);
    setSaved(false);
  }
  const normOptions: FieldOption[] = (options || []).map((opt) =>
    typeof opt === "string" ? { label: opt, value: opt } : opt,
  );
  const isMatchedOption = (optVal: string) => {
    if (!draft) return false;
    const d = draft.trim().toLowerCase();
    const v = optVal.trim().toLowerCase();
    if (d === v) return true;
    if (v === "không có ổ tăng âm" && (d.includes("không có") || d === "không"))
      return true;
    if (v === "vi vôi hóa" && d.includes("vi vôi hóa")) return true;
    if (v.includes("vôi hóa to") && d.includes("vôi hóa to")) return true;
    if (v === "vôi hóa viền" && d.includes("vôi hóa viền")) return true;
    if (
      v.includes("bờ gai") &&
      (d.includes("bờ gai") || d.includes("thùy múi"))
    )
      return true;
    if (v === "nhẵn" && (d === "đều" || d === "nhẵn")) return true;
    return false;
  };

  const matchedOption = normOptions.find((opt) => isMatchedOption(opt.value));
  const hasOptions = normOptions.length > 0;
  const hasInput =
    !hasOptions || showCustomInput || (!matchedOption && Boolean(draft));
  const inputProps = {
    id: `${id}-input`,
    value: draft,
    placeholder,
    onChange: (
      event: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>,
    ) => change(event.target.value),
    onBlur: () => void commit(),
    "aria-describedby": `${id}-status`,
    "aria-invalid": failed,
  };
  return (
    <div
      ref={root}
      className={`field ${hasOptions ? "field-with-chips" : ""}`}
      data-field-path={path}
    >
      <div className="field-header">
        <label htmlFor={hasOptions ? id : `${id}-input`}>
          {label}
          {manual && <PencilLine size={14} aria-label="Bác sĩ sửa" />}
        </label>
      </div>
      {hasOptions ? (
        <>
          <button
            ref={trigger}
            id={id}
            type="button"
            className={`acr-chip-summary ${matchedOption ? "selected" : draft.trim() ? "custom" : "empty"}`}
            aria-expanded={expanded}
            aria-controls={`${id}-chooser`}
            aria-describedby={`${id}-status`}
            aria-label={`${label}: ${matchedOption?.label || draft || placeholder} · Sửa`}
            title="Bấm để sửa trường này"
            onClick={() => {
              if (!expanded)
                document.dispatchEvent(
                  new CustomEvent("v2t-field-open", { detail: id }),
                );
              setExpanded(!expanded);
            }}
          >
            <span className="summary-value">
              {matchedOption?.label || draft || placeholder}
            </span>
            {matchedOption?.points && (
              <span className="chip-badge">{matchedOption.points}</span>
            )}
            <span className="summary-edit-hint">
              <PencilLine size={14} /> Sửa
            </span>
          </button>
          {expanded && (
            <div
              ref={chooser}
              id={`${id}-chooser`}
              className="field-chooser"
              style={position}
            >
              <div className="field-chooser-heading">
                <strong>{label}</strong>
                <button
                  type="button"
                  className="icon-button"
                  aria-label={`Đóng lựa chọn ${label}`}
                  onClick={() => {
                    setExpanded(false);
                    trigger.current?.focus();
                  }}
                >
                  <X size={18} />
                </button>
              </div>
              <div
                className="acr-chips"
                role="radiogroup"
                aria-label={label}
                onKeyDown={(event) => {
                  if (
                    ![
                      "ArrowDown",
                      "ArrowUp",
                      "ArrowLeft",
                      "ArrowRight",
                      "Home",
                      "End",
                    ].includes(event.key)
                  )
                    return;
                  event.preventDefault();
                  const buttons = Array.from(
                    event.currentTarget.querySelectorAll<HTMLButtonElement>(
                      '[role="radio"]',
                    ),
                  );
                  const current = buttons.indexOf(
                    document.activeElement as HTMLButtonElement,
                  );
                  const index =
                    event.key === "Home"
                      ? 0
                      : event.key === "End"
                        ? buttons.length - 1
                        : (current +
                            (event.key === "ArrowUp" ||
                            event.key === "ArrowLeft"
                              ? -1
                              : 1) +
                            buttons.length) %
                          buttons.length;
                  buttons[index]?.focus();
                }}
              >
                {normOptions.map((opt) => (
                  <button
                    key={opt.value}
                    type="button"
                    role="radio"
                    aria-checked={isMatchedOption(opt.value)}
                    className={`acr-chip ${isMatchedOption(opt.value) ? "selected" : ""}`}
                    onClick={async () => {
                      change(opt.value);
                      if (await commit()) {
                        const ownsFocus = chooser.current?.contains(
                          document.activeElement,
                        );
                        setExpanded(false);
                        if (ownsFocus) trigger.current?.focus();
                      }
                    }}
                  >
                    <span className="chip-label">{opt.label}</span>
                    {opt.points && (
                      <span className="chip-badge">{opt.points}</span>
                    )}
                  </button>
                ))}
              </div>
              <button
                type="button"
                className="field-toggle-custom"
                aria-expanded={showCustomInput}
                onClick={() => setShowCustomInput(!showCustomInput)}
              >
                {showCustomInput ? "Ẩn ô nhập tay" : "Tự nhập"}
              </button>
              {hasInput && (
                <label className="custom-input-wrapper">
                  {label} · Tự nhập
                  {multiline ? (
                    <textarea {...inputProps} rows={3} />
                  ) : (
                    <input {...inputProps} />
                  )}
                </label>
              )}
            </div>
          )}
        </>
      ) : multiline ? (
        <textarea {...inputProps} rows={3} />
      ) : (
        <input {...inputProps} />
      )}
      <div
        id={`${id}-status`}
        className={`field-status ${failed ? "danger-text" : ""}`}
        role="status"
      >
        {failed ? (
          <button
            type="button"
            className="text-button"
            onClick={() => void commit()}
          >
            Chưa lưu · Thử lại
          </button>
        ) : saving ? (
          "Đang lưu…"
        ) : dirty ? (
          "Chưa lưu"
        ) : manual || saved ? (
          <>
            <Check size={13} />
            {manual ? "Bác sĩ sửa · " : ""}Đã lưu
          </>
        ) : null}
      </div>
    </div>
  );
}
