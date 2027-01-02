// The findings column of a system made from its form pack: the bar of the exam and the category of a lesion.
// The looks are those of Lung-RADS (`.lung-*` in workspace.css).
import { Icon } from "../../components/common.jsx";
import { categoryClick } from "../exam.js";
import { levelTone, radsOf } from "../index.js";
import { packBar, packLesion } from "./bar.js";

/** One cell per category: a click sets the physician's, a second click on it goes back to the computed one. */
function Scale({ bar, tone, readonly, h }) {
  const pick = (code) => {
    const r = categoryClick(bar, code);
    return r.clear ? h.revert(bar.categoryPath) : h.setValue(bar.categoryPath, r.set);
  };
  return (
    <div className="score-row">
      <ol className="score-scale lung-scale" data-attr={bar.categoryPath} style={{ gridTemplateColumns: `repeat(${bar.cells.length}, minmax(0, 1fr))` }}
        aria-label={`Mức in trên báo cáo ${bar.printed?.code ?? "chưa có"}${bar.source === "physician" ? ", do bác sĩ chọn" : ""}; bấm một mức để chọn ${bar.name}`}>
        {bar.cells.map((c) => {
          const title = c.physician ? `${c.code}: bác sĩ chọn. Bấm lại để trở về mức tính được (${bar.computedCode ?? "chưa tính"})`
            : c.computed ? `${c.code}: mức tính theo bảng ${bar.name}`
              : c.heard ? `${c.code}: nghe được trong lời đọc, bấm để chọn`
                : `${c.code} – ${c.label}. Bấm để in mức này trên báo cáo`;
          return (
            <li key={c.code} className={`${tone(c.code)} ${c.printed ? "now" : ""} ${c.computed ? "calc" : ""} ${c.heard ? "heard" : ""}`}>
              <button disabled={readonly} aria-pressed={c.physician} onClick={() => pick(c.code)} title={title} aria-label={title}>
                {c.physician && <Icon name="user" size={13} strokeWidth={2.4} className="who-doc" />}
                <b>{c.code}</b>
              </button>
            </li>
          );
        })}
      </ol>
    </div>
  );
}

/** The bar and its reminders; nothing without the form's categories. */
export function ExamHead({ report, defs, readonly, h, onFocus }) {
  const bar = packBar(report, defs);
  if (!bar) return null;
  const tone = (code) => `lv${levelTone(code, radsOf(report))}`;
  return (
    <>
      {!bar.applicable && (
        <div className="score lung-bar lv0" title={bar.rulesVersion}>
          <div className="lung-na" role="note"><Icon name="alert" size={16} /><span>{bar.banner}</span></div>
        </div>
      )}
      {bar.title && (
        <div className={`score lung-bar ${tone(bar.printed?.code)}`} title={bar.rulesVersion}>
          <Scale bar={bar} tone={tone} readonly={readonly} h={h} />
          <div className="lung-rec">
            <b>{bar.title}</b>
            {bar.printed && <span>{bar.printed.label}</span>}
            {bar.awaitingReview && <span className="lung-review">chờ bác sĩ duyệt</span>}
            {bar.management && <span className="lung-rec-text">{bar.management}</span>}
          </div>
        </div>
      )}
      {bar.notes.length > 0 && (
        <div className="lung-notes">
          {bar.notes.map((n, i) => (
            <div key={i} className={`rem ${n.kind === "missing" ? "warning" : "info"}`}><i />
              {n.field ? <button type="button" className="go" onClick={() => onFocus(n.field)}>{n.text}</button> : <span>{n.text}</span>}
            </div>
          ))}
        </div>
      )}
    </>
  );
}

/** The category of one lesion. */
export function LesionScore({ n, report, defs }) {
  const own = packLesion(n, report, defs);
  if (!own) return null;
  return (
    <div className={`lung-nod lv${levelTone(own.code, radsOf(report))}`}>
      <b>{own.title}</b>
      {[own.label, own.physician && "bác sĩ chọn", own.computed, own.management, ...own.notes].filter(Boolean)
        .map((text) => <span key={text}>{text}</span>)}
    </div>
  );
}
