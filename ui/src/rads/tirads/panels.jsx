// The TI-RADS part of the findings column: the score of the selected nodule.
import { Icon } from "../../components/common.jsx";
import { optionLabel } from "../../workspace/optionLabel.js";
import { levelTone } from "../index.js";

const trClass = (tr) => `lv${levelTone(tr)}`;

/** TI-RADS for one nodule, kept at the top of the findings while they scroll: a compact TR1–TR5 scale
 *  (the filled cell is the level printed on the report; a click picks the physician's level, a second
 *  click goes back to the points) and the five ACR categories with the value chosen and its points
 *  (a missing one jumps to its row). */
function Scoreboard({ n, f, defs, readonly, stated, onPick, onJump }) {
  const a = n.assessment;
  const pick = stated?.status === "missing" || stated?.status === "unknown" ? null : stated?.value ?? null;
  const provisional = a.tr_status !== "complete";
  const byPhysician = a.level_source === "physician";
  const computedLevel = byPhysician ? a.computed_level : a.tr_level;
  const current = defs.tr_levels.findIndex((l) => l.level === a.tr_level);
  const range = (l) => (l.max_points === null ? `≥${l.min_points}` : l.min_points === l.max_points
    ? `${l.min_points}` : `${l.min_points}–${l.max_points}`);
  return (
    <div className={`score ${trClass(a.tr_level)}`} title={defs.acr_reference}>
      <div className="score-row">
        <ol className="score-scale" data-attr={`nodules.${n.id}.physician_tirads`}
          aria-label={`Mức in trên báo cáo ${a.tr_level || "chưa có"}${byPhysician ? ", do bác sĩ chọn" : ""}; bấm một mức để chọn TI-RADS`}>
          {defs.tr_levels.map((l, i) => {
            const state = i === current ? "now" : provisional && current >= 0 && i > current ? "maybe" : "";
            const heard = pick === l.level && stated?.status === "suggested";
            const calc = byPhysician && computedLevel === l.level;
            const doctor = i === current && byPhysician;
            const title = doctor ? `${l.level}: bác sĩ chọn. Bấm lại để trở về mức theo điểm (${computedLevel || "chưa tính"})`
              : calc ? `${l.level}: mức tính theo điểm ACR`
                : heard ? `${l.level}: nghe được trong lời đọc, bấm để chọn`
                  : `${l.level} (${range(l)} điểm), bấm để in mức này trên báo cáo`;
            return (
              <li key={l.level} className={`${trClass(l.level)} ${state} ${calc ? "calc" : ""} ${heard ? "heard" : ""}`}>
                <button disabled={readonly} aria-pressed={doctor} onClick={() => onPick(l.level)} title={title}
                  aria-label={title}>
                  {doctor && <Icon name="user" size={13} strokeWidth={2.4} className="who-doc" />}
                  <b>{l.level}</b>
                </button>
              </li>
            );
          })}
        </ol>
        <div className="score-total" title={provisional ? "Tạm tính, còn thiếu đặc điểm" : "Tổng điểm ACR"}>
          <b>{a.points.total ?? "?"}</b><span>{provisional ? "điểm*" : "điểm"}</span>
        </div>
      </div>
      <div className="score-cats">
        {defs.layout.score_categories.map(({ key: k, label }) => {
          const pts = a.points[k];
          const scored = pts !== null && pts !== undefined;
          const fs = f[`nodules.${n.id}.${k}`];
          const def = defs.fields[`nodule.${k}`];
          const chosen = fs && def && fs.status !== "missing" && fs.value !== null && fs.value !== undefined
            && !(Array.isArray(fs.value) && !fs.value.length);
          const exempt = !scored && a.tr_status === "complete"; // e.g. cystic / spongiform: TR1 whatever else
          const miss = !chosen && !exempt;
          const value = chosen ? optionLabel(def, fs.value) : null;
          const title = miss ? `Chưa có ${label.toLowerCase()}, bấm để chọn`
            : scored ? `${label}: ${value ?? "—"} (${pts} điểm)`
              : `${label}: ${value ?? "không cần"} (không tính điểm vì thành phần nang / bọt biển)`;
          return (
            <button key={k} className={`${miss ? "miss" : ""} ${!scored && !miss ? "noscore" : ""} ${fs?.status === "suggested" ? "sug" : ""}`}
              onClick={() => onJump(`nodules.${n.id}.${k}`)} title={title}>
              {miss ? <><span className="cat-label">{label}</span><b className="cat-pts">?</b></>
                : <><span className="cat-value">{value ?? label}</span><b className="cat-pts">{scored ? pts : "–"}</b></>}
            </button>
          );
        })}
      </div>
    </div>
  );
}

/** The score of one lesion: the scoreboard, or a note for a non-mass lesion, which is not scored. */
export function LesionScore({ n, labels, report, defs, readonly, h, onJump }) {
  if (n.non_mass) {
    return (
      <div className="score lv0 score-nonmass">
        <div className="score-rec"><b>{labels.title ?? labels.tab}</b><span>{labels.score_note}</span></div>
      </div>
    );
  }
  const f = report.fields;
  const path = `nodules.${n.id}.physician_tirads`;
  return (
    <Scoreboard n={n} defs={defs} readonly={readonly} onJump={onJump} f={f} stated={f[path]}
      onPick={(level) => {
        const fs = f[path] || { value: null, status: "missing", path };
        // a second click on the level the physician set removes it; on a voice suggestion it confirms
        if (fs.value === level && fs.status === "confirmed" && fs.overridden) return h.revert(path);
        return h.choose(path, "choice", level, fs);
      }} />
  );
}

/** The ACR points shown on a row of a nodule; undefined where the field gives none. */
export const pointsOf = (n, def) => (def?.acr_category ? n.assessment?.points?.[def.acr_category] : undefined);
