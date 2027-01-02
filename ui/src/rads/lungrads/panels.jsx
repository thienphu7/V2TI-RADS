// The Lung-RADS part of the findings column: the bar of the whole exam and the category of a nodule.
import { Icon } from "../../components/common.jsx";
import { fmtNum } from "../../util.js";
import { categoryClick } from "../exam.js";
import { levelTone } from "../index.js";
import { lungBar, sClick } from "./bar.js";
import system from "./system.js";

const toneClass = (category) => `lv${levelTone(category, system)}`;

/** Lung-RADS for the whole exam, kept at the top of the findings: one cell per category (0–4X). The filled
 *  cell is the category printed on the report; a click sets the physician's category, a second click on it
 *  goes back to the computed one (shown with a dashed frame when it differs). S is a separate switch. */
function LungBar({ bar, readonly, h }) {
  if (!bar.applicable) {
    return (
      <div className="score lung-bar lv0" title={bar.rulesVersion}>
        <div className="lung-na" role="note"><Icon name="alert" size={16} /><span>{bar.banner}</span></div>
      </div>
    );
  }
  const pick = (code) => {
    const r = categoryClick(bar, code);
    return r.clear ? h.revert(bar.categoryPath) : h.setValue(bar.categoryPath, r.set);
  };
  const sTitle = bar.s.on ? "S: có phát hiện có ý nghĩa ngoài ung thư phổi. Bấm để bỏ S"
    : bar.s.hint ? `Gợi ý thêm S${bar.s.reasons.length ? `: ${bar.s.reasons.join("; ")}` : ""}. Bấm để thêm S`
      : "Bấm để thêm S (phát hiện có ý nghĩa ngoài ung thư phổi)";
  return (
    <div className={`score lung-bar ${toneClass(bar.printed?.code)}`} title={bar.rulesVersion}>
      <div className="score-row">
        <ol className="score-scale lung-scale" data-attr={bar.categoryPath}
          aria-label={`Mức in trên báo cáo ${bar.printed?.code ?? "chưa có"}${bar.source === "physician" ? ", do bác sĩ chọn" : ""}; bấm một mức để chọn Lung-RADS`}>
          {bar.cells.map((c) => {
            const title = c.physician ? `${c.code}: bác sĩ chọn. Bấm lại để trở về mức tính được (${bar.computedCode ?? "chưa tính"})`
              : c.computed ? `${c.code}: mức tính theo bảng Lung-RADS`
                : c.heard ? `${c.code}: nghe được trong lời đọc, bấm để chọn`
                  : `${c.code} – ${c.label}. ${c.management ? `${c.management} ` : ""}Bấm để in mức này trên báo cáo`;
            return (
              <li key={c.code} className={`${toneClass(c.code)} ${c.printed ? "now" : ""} ${c.computed ? "calc" : ""} ${c.heard ? "heard" : ""}`}>
                <button disabled={readonly} aria-pressed={c.physician} onClick={() => pick(c.code)} title={title} aria-label={title}>
                  {c.physician && <Icon name="user" size={13} strokeWidth={2.4} className="who-doc" />}
                  <b>{c.code}</b>
                </button>
              </li>
            );
          })}
        </ol>
        <button className={`lung-s ${bar.s.on ? "on" : ""} ${bar.s.hint ? "hint" : ""}`} data-attr={bar.s.path}
          disabled={readonly} aria-pressed={bar.s.on} title={sTitle} aria-label={sTitle}
          onClick={() => h.setValue(bar.s.path, sClick(bar))}>S</button>
      </div>
      <div className="lung-rec">
        <b>{bar.title}</b>
        {bar.printed && <span>{bar.printed.label}</span>}
        {bar.awaitingReview && <span className="lung-review">chờ bác sĩ duyệt</span>}
        {bar.recommendation && <span className="lung-rec-text">{bar.recommendation}</span>}
        {bar.followUp && <span className="lung-fu">{bar.followUp}</span>}
        {bar.examKind && <span className="lung-fu">Lần chụp này: {bar.examKind}</span>}
      </div>
    </div>
  );
}

/** Lung-RADS reminders under the bar: suggestions (0, S) the physician may take, fields the table still needs. */
function LungNotes({ notes, onFocus }) {
  if (!notes.length) return null;
  return (
    <div className="lung-notes">
      {notes.map((n, i) => (
        <div key={i} className={`rem ${n.kind === "notice" || n.kind === "review" ? "info" : "warning"}`}><i />
          {n.field ? <button type="button" className="go" onClick={() => onFocus(n.field)}>{n.text}</button> : <span>{n.text}</span>}
        </div>
      ))}
    </div>
  );
}

/** The bar and its reminders; nothing without the form's categories. */
export function ExamHead({ report, defs, readonly, h, onFocus }) {
  const bar = lungBar(report, defs);
  if (!bar) return null;
  return (
    <>
      <LungBar bar={bar} readonly={readonly} h={h} />
      <LungNotes notes={bar.notes} onFocus={onFocus} />
    </>
  );
}

/** The category of one nodule and the diameter it was read from. */
export function LesionScore({ n }) {
  if (!n.lungrads) return null;
  const { category, mean_diameter_mm: mm } = n.lungrads;
  return (
    <div className={`lung-nod ${toneClass(category)}`}>
      <b>Lung-RADS của nốt: {category ?? "chưa đủ dữ liệu"}</b>
      {mm !== null && mm !== undefined && <span>Đường kính trung bình {fmtNum(mm)} mm</span>}
    </div>
  );
}
