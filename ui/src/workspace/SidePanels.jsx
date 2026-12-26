// Workspace side piece: the completeness reminders under the scoring column.
import { Icon } from "../components/common.jsx";

const SEVERITY_ORDER = { error: 0, warning: 1, info: 2 };

// open items first (errors, warnings, notes), then the satisfied ones struck through
export function RemindersPanel({ checklist, readonly, onConfirm, onFocus }) {
  const pending = checklist.filter((i) => !i.done)
    .sort((a, b) => SEVERITY_ORDER[a.severity] - SEVERITY_ORDER[b.severity]);
  const done = checklist.filter((i) => i.done);
  return (
    <div className="panel p-reminders">
      <div className="panel-head"><Icon name="check" size={17} />Đề xuất bổ sung
        <span className="aside">{pending.length ? `${pending.length} mục` : "Đủ thông tin"}</span>
      </div>
      {pending.length > 0 && (
        <div className="rem-legend">
          <span className="error"><i />Bắt buộc</span>
          <span className="warning"><i />Nên bổ sung</span>
          <span className="info"><i />Lưu ý</span>
        </div>
      )}
      <div className="reminders">
        {pending.map((i, k) => (
          <div key={`p${k}`} className={`rem ${i.severity}`}><i />
            <span>
              <button type="button" className="go" onClick={() => onFocus(i.field)}>{i.message}</button>
              {!readonly && i.code === "DEFAULTS_UNCONFIRMED" && <> <button className="link small" onClick={() => onConfirm("defaults")}>Xác nhận mặc định</button></>}
              {!readonly && i.code === "SUGGESTIONS_UNCONFIRMED" && <> <button className="link small" onClick={() => onConfirm("suggestions")}>Xác nhận tất cả</button></>}
            </span>
          </div>
        ))}
        {!pending.length && <div className="muted small">Không còn mục nào cần bổ sung. Bác sĩ có thể hoàn tất báo cáo.</div>}
        {done.map((i, k) => (
          <button type="button" key={`d${k}`} className="rem done" onClick={() => onFocus(i.field)}>
            <Icon name="tick" size={14} strokeWidth={2.6} /><s>{i.message}</s>
          </button>
        ))}
      </div>
    </div>
  );
}
