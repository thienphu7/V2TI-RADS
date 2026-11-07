// Findings workspace: a rail of sections (gland, each nodule, lymph & other) with what still needs
// attention, the TI-RADS score strip for the selected nodule, and every finding as one-click choices.
// The line under each choice explains where the suggestion came from.
import { useEffect, useRef, useState } from "react";
import { Icon } from "../components/common.jsx";
import { capitalize, fmtClock, fmtNum } from "../util.js";

const NODULE_ROWS = ["lobe", "segment", "detail", "size", "composition", "predominant", "echogenicity",
  "shape", "margin", "definition", "echogenic_foci", "other_description", "kind"];
// A non-mass lesion is read in full (location, size, definition, margin) but never scored.
const NON_MASS_ROWS = ["kind", "lobe", "segment", "detail", "size", "margin", "definition"];
const GLAND_ROWS = ["gland.right_lobe", "gland.left_lobe", "gland.echotexture", "gland.vascularity",
  "gland.isthmus_thickness", "gland.isthmus_thickness_mm"];

export function tabFor(path) {
  if (!path) return null;
  const m = path.match(/^nodules\.(\d+)\./);
  if (m) return `n${m[1]}`;
  if (path.startsWith("gland.")) return "gland";
  if (/^(lymph|comparison|postop|impression)/.test(path)) return "other";
  return null;
}

export function findingTabs(report) {
  return [
    { id: "gland", label: "Tuyến giáp" },
    ...report.nodules.map((n) => ({ id: `n${n.id}`, label: n.non_mass ? `Vùng KTK ${n.index}` : `Nốt ${n.index}`,
      tr: n.assessment.tr_level, provisional: n.assessment.tr_status !== "complete" })),
    { id: "other", label: "Hạch & khác" },
  ];
}

function optionLabel(def, value) {
  if (value === null || value === undefined) return "chưa xác định";
  if (Array.isArray(value)) return value.map((v) => optionLabel(def, v)).join(", ");
  if (typeof value === "object") return `${Object.values(value).filter((v) => v !== null).map(fmtNum).join(" × ")} mm`;
  if (typeof value === "boolean") return value ? "có" : "không";
  return def.options.find((o) => o.value === value)?.label || String(value);
}

function shortQuote(quote, phrase) {
  if (quote.length <= 90) return quote;
  const word = (phrase || "").split(" ").find((w) => w.length > 2 && !/^\d/.test(w)) || "";
  const at = word ? quote.toLowerCase().indexOf(word.toLowerCase()) : -1;
  const start = Math.max(0, (at < 0 ? 0 : at) - 35);
  return `${start ? "…" : ""}${quote.slice(start, start + 90)}…`;
}

function Why({ fs, def, readonly, onRevert }) {
  if (!fs || fs.status === "missing") return null;
  const ev = fs.evidence;
  const parts = [];
  const quote = ev && <><q>{shortQuote(ev.quote, ev.phrase)}</q> · {fmtClock(ev.at)}</>;
  const rule = ev && <>quy tắc {ev.rule_label}{ev.fuzzy && <span className="fz"> (khớp gần đúng, biến thể nhận diện thường gặp)</span>}</>;
  if (fs.status === "unknown") parts.push(<span className="ovr">Bác sĩ đánh dấu chưa xác định</span>);
  if (fs.overridden && fs.status !== "unknown") parts.push(<span className="ovr">Bác sĩ chọn: {optionLabel(def, fs.value)}</span>);
  if (ev && (fs.overridden || fs.status === "unknown")) {
    parts.push(<>hệ thống đề xuất {optionLabel(def, fs.suggestion)} từ {quote}, {rule}</>);
  } else if (ev) {
    parts.push(<>{quote} · {rule}{fs.status === "confirmed" && " · đã xác nhận"}</>);
  } else if (fs.status === "confirmed") {
    parts.push("Bác sĩ nhập trực tiếp");
  }
  const cat = def.acr_category;
  if (cat && def.kind === "choice" && fs.value !== null) {
    const o = def.options.find((x) => x.value === fs.value);
    const s = fs.overridden ? def.options.find((x) => x.value === fs.suggestion) : null;
    if (o?.acr_term) parts.push(<>ACR: {o.acr_term} = {o.points} điểm{s?.acr_term && ` (thay vì ${s.acr_term} = ${s.points} điểm)`}</>);
  }
  if (cat && Array.isArray(fs.value) && fs.value.length) {
    const items = fs.value.map((v) => def.options.find((x) => x.value === v)).filter(Boolean);
    parts.push(<>ACR (cộng dồn): {items.map((o) => `${o.acr_term} = ${o.points}`).join(" + ")}</>);
  }
  if (!parts.length) return null;
  return (
    <div className="why">
      {parts.map((p, i) => <span key={i}>{i > 0 && " · "}{p}</span>)}
      {(fs.overridden || fs.status === "unknown") && ev && !readonly && (
        <> · <button className="link small" onClick={() => onRevert(fs.path)}>↺ theo giọng nói</button></>
      )}
    </div>
  );
}

function DraftInput({ value, onCommit, className = "", ...rest }) {
  const [v, setV] = useState(value);
  useEffect(() => setV(value), [value]);
  return <input className={className} value={v} onChange={(e) => setV(e.target.value)}
    onBlur={() => v !== value && onCommit(v)} onKeyDown={(e) => e.key === "Enter" && e.target.blur()} {...rest} />;
}

function AttrRow({ path, def, fs, points, need, readonly, h }) {
  if (!def) return null;
  fs = fs || { value: null, status: "missing", path };
  const cat = def.acr_category;
  let control;
  if (def.kind === "choice" || def.kind === "multi") {
    const selected = def.kind === "multi" ? fs.value || [] : [fs.value];
    control = (
      <div className="chips">
        {def.options.map((o) => {
          const on = selected.includes(o.value);
          const cls = on ? (fs.status === "suggested" ? "on-suggested" : "on-confirmed") : "";
          return <button key={o.value} className={`chip ${cls}`} disabled={readonly} aria-pressed={on}
            title={o.acr_term ? `${o.acr_term}: ${o.points} điểm` : o.label}
            onClick={() => h.choose(path, def.kind, o.value, fs)}>{o.label}</button>;
        })}
        <button className={`chip none-chip ${fs.status === "unknown" ? "on-unknown" : ""}`} disabled={readonly}
          title="Đánh dấu chưa xác định được" onClick={() => h.unknown(path)}>Chưa xác định</button>
      </div>
    );
  } else if (def.kind === "dims") {
    const v = fs.value || {};
    const cls = fs.status === "suggested" ? "s-suggested" : "";
    const commit = (key) => (text) => {
      const next = { length_mm: v.length_mm ?? null, width_mm: v.width_mm ?? null, ap_mm: v.ap_mm ?? null,
        [key]: text === "" ? null : Number(text) };
      h.setDims(path, next);
    };
    control = (
      <div className="dims">
        {[["length_mm", "D"], ["width_mm", "R"], ["ap_mm", "C"]].map(([k, ph], i) => (
          <span key={k}>{i > 0 && " × "}<DraftInput type="number" step="0.1" min="0" className={cls} placeholder={ph}
            aria-label={ph} disabled={readonly} value={fmtNum(v[k])} onCommit={commit(k)} /></span>
        ))}
        <span className="muted small"> mm</span>
      </div>
    );
  } else if (def.kind === "number") {
    control = <div className="dims"><DraftInput type="number" step="0.1" min="0" disabled={readonly}
      value={fmtNum(fs.value)} onCommit={(t) => h.setValue(path, t === "" ? null : Number(t))} /> <span className="muted small">mm</span></div>;
  } else if (def.kind === "flag") {
    const on = fs.value === true || fs.value === "normal";
    control = <div className="chips"><button className={`chip ${on ? (fs.status === "suggested" ? "on-suggested" : "on-confirmed") : ""}`}
      disabled={readonly} onClick={() => h.flag(path, fs)}>{on ? "Có" : "Không ghi"}</button></div>;
  } else {
    control = <DraftInput className="txt" disabled={readonly} placeholder="Chưa có" value={fs.value || ""}
      onCommit={(t) => h.setValue(path, t.trim() || null)} />;
  }
  return (
    <div className={`attr ${need ? "need" : ""}`} data-attr={path}>
      {/* the gap note sits on the label line, so the choices do not move when it clears */}
      <div className="attr-label">{capitalize(def.label)}
        {need && <span className="need-note" title={need}>{need}</span>}
        {cat && <span className="pts">{points === null || points === undefined ? "—" : `+${points}`}</span>}</div>
      {control}
      <Why fs={fs} def={def} readonly={readonly} onRevert={h.revert} />
    </div>
  );
}

const CATS = [["composition", "Thành phần"], ["echogenicity", "Hồi âm"], ["shape", "Hình dạng"],
  ["margin", "Bờ"], ["echogenic_foci", "Ổ tăng âm"]];
const ACTION = { fna: "Chọc hút tế bào (FNA)", follow_up: "Theo dõi định kỳ", none: "Không cần FNA",
  undetermined: "Chưa đủ dữ liệu để khuyến nghị" };
const trClass = (tr) => (tr ? `lv${tr.replace(/\D/g, "")}` : "lv0");

/** TI-RADS for one nodule, kept at the top of the findings while they scroll. The filled cell on the
 *  TR1–TR5 scale is the level that goes into the report: the one computed from the points, or the one
 *  the physician picked (a click on the scale; a second click removes it). When they differ, the
 *  points-based level stays marked so both are visible. Then the five category points (a missing
 *  one jumps to its row) and the management advice. */
function Scoreboard({ n, defs, readonly, stated, mismatch, onPick, onJump, onRemove }) {
  const a = n.assessment;
  const pick = stated?.status === "missing" || stated?.status === "unknown" ? null : stated?.value ?? null;
  const provisional = a.tr_status !== "complete";
  const byPhysician = a.level_source === "physician";
  const computedLevel = byPhysician ? a.computed_level : a.tr_level;
  const current = defs.tr_levels.findIndex((l) => l.level === a.tr_level);
  const th = defs.thresholds_mm[a.tr_level] || {};
  const thText = !a.tr_level ? "" : th.fna_min
    ? `FNA khi ≥ ${th.fna_min} mm, theo dõi khi ≥ ${th.follow_up_min} mm`
    : "Không cần FNA ở mức này";
  const range = (l) => (l.max_points === null ? `≥ ${l.min_points}` : l.min_points === l.max_points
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
            let note = <span>{range(l)} điểm</span>;
            if (i === current && byPhysician) note = <em>Bác sĩ chọn</em>;
            else if (calc) note = <em className="calc">Theo điểm</em>;
            else if (heard) note = <em className="heard">BS đã đọc</em>;
            const title = i === current && byPhysician ? `${l.level} do bác sĩ chọn, bấm lại để trở về mức theo điểm`
              : `Chọn ${l.level} để in trên báo cáo`;
            return (
              <li key={l.level} className={`${trClass(l.level)} ${state} ${calc ? "calc" : ""}`}>
                <button disabled={readonly} aria-pressed={i === current && byPhysician} onClick={() => onPick(l.level)} title={title}>
                  <b>{l.level}</b>{note}
                </button>
              </li>
            );
          })}
        </ol>
        <div className="score-total">
          <b>{a.points.total ?? "?"}</b>
          <span>{provisional ? "điểm, tạm tính" : "điểm ACR"}</span>
        </div>
      </div>
      <div className="score-cats">
        {CATS.map(([k, label]) => {
          const pts = a.points[k];
          const miss = pts === null || pts === undefined;
          return (
            <button key={k} className={miss ? "miss" : ""} onClick={() => onJump(`nodules.${n.id}.${k}`)}
              title={miss ? `Chưa có ${label.toLowerCase()}, bấm để chọn` : `${label}: ${pts} điểm`}>
              {label} <b>{miss ? "?" : pts}</b>
            </button>
          );
        })}
      </div>
      {mismatch && <div className={`score-mismatch ${mismatch.severity}`} role="status">{mismatch.message}</div>}
      <div className="score-rec">
        <b>{ACTION[a.recommendation.action] || a.recommendation.action}</b>
        <span>{a.recommendation.rationale}{a.max_dimension_mm ? `, lớn nhất ${fmtNum(a.max_dimension_mm)} mm` : ""}.</span>
        {thText && <span className="muted">{a.tr_level}: {thText}.</span>}
        {!readonly && <button className="link danger small" onClick={onRemove}>Xóa nốt</button>}
      </div>
    </div>
  );
}

export default function FindingsPanel({ report, defs, templates, tab, onTab, readonly, h, reminders }) {
  const tabs = findingTabs(report);
  const f = report.fields;
  const body = useRef(null);

  // open checklist items, keyed by field and counted per section, so gaps show where they are fixed
  const need = {};
  const needPerTab = {};
  for (const item of report.checklist) {
    if (item.done || item.severity === "info") continue;
    need[item.field] = item.message.replace(/^(Nốt|Vùng KTK) \d+: /, "");
    const t = tabFor(item.field);
    if (t) needPerTab[t] = (needPerTab[t] || 0) + 1;
  }

  const jump = (path) => {
    const el = body.current?.querySelector(`[data-attr="${path}"]`);
    el?.scrollIntoView({ block: "center", behavior: "smooth" });
    if (el) { el.classList.remove("flash"); void el.offsetWidth; el.classList.add("flash"); }
  };

  const row = (path, def, extra = {}) => (
    <AttrRow key={path} path={path} def={def} fs={f[path]} need={need[path]} readonly={readonly} h={h} {...extra} />
  );

  let content;
  if (tab === "gland") {
    content = <><h2 className="fx-title">Nhu mô tuyến giáp</h2>{GLAND_ROWS.map((p) => row(p, defs.fields[p]))}</>;
  } else if (tab === "other") {
    const kind = templates.find((t) => t.id === report.template_id)?.kind;
    const rows = ["lymph.right.status", "lymph.right.description", "lymph.left.status", "lymph.left.description"];
    if (f["lymph.unsided.description"]?.value) rows.push("lymph.unsided.description");
    if (kind === "follow_up" || f.comparison?.value) rows.push("comparison");
    if (kind === "postop" || f["postop.procedure"]?.value || f["postop.bed"]?.value) rows.push("postop.procedure", "postop.remnant", "postop.bed");
    content = (
      <>
        <h2 className="fx-title">Hạch cổ và nhận xét khác</h2>
        {rows.map((p) => row(p, defs.fields[p]))}
        <div className="attr">
          <div className="attr-label">Lời kết luận bác sĩ đọc</div>
          <div>{f.impression?.value ? <q>{f.impression.value}</q> : <span className="muted">Chưa đọc kết luận</span>}</div>
          <div className="why">KẾT LUẬN trong báo cáo được tạo từ các đặc điểm đã xác nhận; câu bác sĩ đọc về hạch hoặc nhận xét khác được giữ nguyên.</div>
        </div>
      </>
    );
  } else {
    const nid = Number(tab.slice(1));
    const n = report.nodules.find((x) => x.id === nid);
    if (n) {
      const a = n.assessment;
      const comp = f[`nodules.${nid}.composition`]?.value;
      const rows = n.non_mass ? NON_MASS_ROWS : NODULE_ROWS.filter((k) => k !== "predominant" || comp === "mixed_cystic_solid");
      content = (
        <>
          {n.non_mass ? (
            <div className="score lv0 score-nonmass">
              <div className="score-rec"><b>Vùng không tạo khối</b><span>Không chấm TI-RADS cho vùng này.</span>
                {!readonly && <button className="link danger small" onClick={() => h.removeNodule(nid)}>Xóa vùng này</button>}</div>
            </div>
          ) : (
            <Scoreboard n={n} defs={defs} readonly={readonly} onJump={jump} onRemove={() => h.removeNodule(nid)}
              stated={f[`nodules.${nid}.physician_tirads`]}
              mismatch={report.checklist.find((i) => !i.done && i.field === `nodules.${nid}.physician_tirads`)}
              onPick={(level) => {
                const path = `nodules.${nid}.physician_tirads`;
                const fs = f[path] || { value: null, status: "missing", path };
                // a second click on the level the physician set removes it; on a voice suggestion it confirms
                if (fs.value === level && fs.status === "confirmed" && fs.overridden) return h.revert(path);
                return h.choose(path, "choice", level, fs);
              }} />
          )}
          {rows.map((k) => {
            const path = `nodules.${nid}.${k}`;
            const def = defs.fields[`nodule.${k}`];
            return row(path, def, { points: def?.acr_category ? a.points[def.acr_category] : undefined });
          })}
        </>
      );
    }
  }

  return (
    <div className="fx">
      <nav className="fx-rail" aria-label="Phần của báo cáo">
        <div className="fx-tabs" role="tablist">
          {tabs.map((t, i) => (
            <button key={t.id} role="tab" aria-selected={t.id === tab} onClick={() => onTab(t.id)}
              className={t.tr ? trClass(t.tr) : ""} title={i < 9 ? `Alt+${i + 1}` : undefined}>
              <span className="fx-tab-name">{t.label}</span>
              {t.tr && <span className="fx-tr">{t.provisional ? "≥" : ""}{t.tr}</span>}
              {needPerTab[t.id] > 0 && <span className="fx-need" title={`${needPerTab[t.id]} mục cần xem`}>{needPerTab[t.id]}</span>}
              {i < 9 && <kbd className="fx-key" aria-hidden="true">Alt {i + 1}</kbd>}
            </button>
          ))}
          {!readonly && <button className="fx-add" onClick={h.addNodule}>+ Thêm nốt</button>}
        </div>
        {reminders}
      </nav>
      <div className="fx-body" ref={body}>{content}</div>
    </div>
  );
}
