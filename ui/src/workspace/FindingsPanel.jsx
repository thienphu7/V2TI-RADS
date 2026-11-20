// Findings workspace: a rail of sections (gland, each nodule, lymph & other) with what still needs
// attention, the TI-RADS score strip for the selected nodule, and every finding as one-click choices.
// The line under each choice explains where the suggestion came from.
import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { Icon } from "../components/common.jsx";
import { readPref, writePref } from "../prefs.js";
import { capitalize, fmtClock, fmtNum, isCommitEnter } from "../util.js";

const NODULE_ROWS = ["lobe", "segment", "detail", "size", "volume", "composition", "predominant", "echogenicity",
  "shape", "margin", "definition", "echogenic_foci", "other_description", "kind"];
// A non-mass lesion is read in full (location, size, definition, margin) but never scored.
const NON_MASS_ROWS = ["kind", "lobe", "segment", "detail", "size", "margin", "definition"];
const GLAND_ROWS = ["gland.right_lobe", "gland.right_lobe_volume", "gland.left_lobe", "gland.left_lobe_volume",
  "gland.echotexture", "gland.vascularity", "gland.isthmus_thickness_mm"];
// volumes are read from the ultrasound machine in ml; every other number is in mm
const unitOf = (path) => (/volume$/.test(path) ? "ml" : "mm");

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
  const ai = ev?.source === "slm";
  const parts = [];
  const quote = ev && !ai && <><q>{shortQuote(ev.quote, ev.phrase)}</q> · {fmtClock(ev.at)}</>;
  const rule = ev && (ai
    ? <span className="ai">{ev.rule_label}, AI đọc từ toàn bộ lời đọc (bộ quy tắc không nhận ra)</span>
    : <>quy tắc {ev.rule_label}{ev.fuzzy && <span className="fz"> (khớp gần đúng, biến thể nhận diện thường gặp)</span>}</>);
  if (fs.status === "unknown") parts.push(<span className="ovr">Bác sĩ đánh dấu chưa xác định</span>);
  if (fs.overridden && fs.status !== "unknown") parts.push(<span className="ovr">Bác sĩ chọn: {optionLabel(def, fs.value)}</span>);
  if (ev && (fs.overridden || fs.status === "unknown")) {
    parts.push(<>hệ thống đề xuất {optionLabel(def, fs.suggestion)}{quote ? <> từ {quote}, </> : ": "}{rule}</>);
  } else if (ev) {
    parts.push(<>{quote && <>{quote} · </>}{rule}{fs.status === "confirmed" && " · đã xác nhận"}</>);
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

/** Where a value came from, kept out of sight: a small icon at the row's bottom-right corner opens the
 *  quote, time and rule (and "back to the dictation" after a manual change). The colour of the chip
 *  already says whether the system (blue, dashed) or the physician (black, solid) chose it. */
function Evidence({ fs, def, readonly, onRevert }) {
  const [open, setOpen] = useState(false);
  const [pos, setPos] = useState(null);
  const box = useRef(null);
  const pop = useRef(null);
  // opens to the right of the icon (over the gap / report side), never over the row's choices;
  // fixed position so the scrolling column does not clip it
  useLayoutEffect(() => {
    if (!open || !pop.current || !box.current) return;
    const b = box.current.getBoundingClientRect();
    const { width, height } = pop.current.getBoundingClientRect();
    const pad = 10;
    let left = b.right + 8;
    if (left + width > window.innerWidth - pad) left = Math.max(pad, b.left - width - 8);
    const top = Math.max(pad, Math.min(b.bottom - height, window.innerHeight - height - pad));
    setPos({ left, top });
  }, [open]);
  useEffect(() => {
    if (!open) return undefined;
    const away = (e) => { if (!box.current?.contains(e.target)) setOpen(false); };
    const key = (e) => { if (e.key === "Escape") setOpen(false); };
    document.addEventListener("pointerdown", away, true);
    document.addEventListener("keydown", key);
    return () => { document.removeEventListener("pointerdown", away, true); document.removeEventListener("keydown", key); };
  }, [open]);
  if (!fs || fs.status === "missing" || (!fs.evidence && !fs.overridden && fs.status !== "unknown")) return null;
  return (
    <span className="ev" ref={box}>
      <button className={`ev-btn ${open ? "on" : ""}`} onClick={() => { setPos(null); setOpen(!open); }} aria-expanded={open}
        aria-label="Xem bằng chứng" title="Bằng chứng: câu đọc, thời điểm, quy tắc">
        <Icon name="quote" size={14} />
      </button>
      {open && (
        <div className="ev-pop" role="dialog" ref={pop} style={pos || { visibility: "hidden" }}>
          <Why fs={fs} def={def} readonly={readonly} onRevert={onRevert} />
        </div>
      )}
    </span>
  );
}

/** The rules and the AI read this field differently: neither wins silently, the physician picks. */
function Disagreement({ fs, def, readonly, h }) {
  if (fs.status !== "suggested" || fs.alternative === null || fs.alternative === undefined) return null;
  const shownBy = fs.evidence?.source === "slm" ? "AI" : "Bộ quy tắc";
  const otherBy = shownBy === "AI" ? "bộ quy tắc" : "AI";
  return (
    <div className="disagree" role="note">
      <Icon name="alert" size={14} />
      <span>{shownBy} đọc <b>{optionLabel(def, fs.value)}</b>, {otherBy} đọc <b>{optionLabel(def, fs.alternative)}</b>.</span>
      {!readonly && <>
        <button className="link small" onClick={() => h.setValue(fs.path, fs.value)}>Giữ {optionLabel(def, fs.value)}</button>
        <button className="link small" onClick={() => h.setValue(fs.path, fs.alternative)}>Chọn {optionLabel(def, fs.alternative)}</button>
      </>}
    </div>
  );
}

function DraftInput({ value, onCommit, className = "", ...rest }) {
  const [v, setV] = useState(value);
  useEffect(() => setV(value), [value]);
  return <input className={className} value={v} onChange={(e) => setV(e.target.value)}
    onBlur={() => v !== value && onCommit(v)} onKeyDown={(e) => isCommitEnter(e) && e.target.blur()} {...rest} />;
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
      value={fmtNum(fs.value)} onCommit={(t) => h.setValue(path, t === "" ? null : Number(t))} /> <span className="muted small">{unitOf(path)}</span></div>;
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
      <div className="attr-label">{capitalize(def.label)}
        {cat && <span className="pts">{points === null || points === undefined ? "—" : `+${points}`}</span>}</div>
      {control}
      <Evidence fs={fs} def={def} readonly={readonly} onRevert={h.revert} />
      <Disagreement fs={fs} def={def} readonly={readonly} h={h} />
    </div>
  );
}

/** Field definition key for a value path: nodules.3.margin -> nodule.margin; the report's TI-RADS
 *  span (nodules.N.tirads) edits the level the physician reads. */
function defKey(path) {
  return path.replace(/\.tirads$/, ".physician_tirads").replace(/^nodules\.\d+\./, "nodule.");
}

/** One finding edited in place from the report (right click): the same choices as in the findings
 *  column. A single choice closes the editor; sizes and text stay open until Esc or a click outside. */
const HISTORY_LABELS = {
  personal_thyroid_cancer: "Tiền sử bản thân bị ung thư tuyến giáp",
  family_thyroid_cancer: "Tiền sử gia đình bị ung thư tuyến giáp",
  radiation_exposure: "Tiền sử phơi nhiễm phóng xạ",
  thyroid_diseases: "Tiền sử bệnh lý nội khoa tuyến giáp",
};

/** History answered for this examination (Có / Không / chưa ghi nhận; diseases as one per line). */
function HistoryEditor({ k, history, readonly, h, onClose }) {
  const v = history?.[k] ?? null;
  const set = async (value) => { await h.setHistory(k, value); onClose(); };
  const chip = (label, value, on) => (
    <button key={label} className={`chip ${on ? "on-confirmed" : ""}`} disabled={readonly} aria-pressed={on}
      onClick={() => set(value)}>{label}</button>
  );
  if (k !== "thyroid_diseases") {
    return (
      <div className="attr">
        <div className="attr-label">{HISTORY_LABELS[k]}</div>
        <div className="chips">{chip("Có", true, v === true)}{chip("Không", false, v === false)}
          {chip("Chưa ghi nhận", null, v === null)}</div>
      </div>
    );
  }
  const list = Array.isArray(v) ? v : [];
  return (
    <div className="attr">
      <div className="attr-label">{HISTORY_LABELS[k]}</div>
      <div className="chips">{chip("Không", [], Array.isArray(v) && !v.length)}{chip("Chưa ghi nhận", null, v === null)}</div>
      <DraftInput className="txt ctx-list" disabled={readonly} placeholder="Có: gõ tên bệnh, cách nhau bằng dấu phẩy"
        value={list.join(", ")} onCommit={(t) => {
          const items = t.split(",").map((x) => x.trim()).filter(Boolean);
          return set(items.length ? items : v === null ? null : []);
        }} />
    </div>
  );
}

export function FieldEditor({ path, report, defs, readonly, h, onClose, onShow }) {
  if (path.startsWith("history.")) {
    return <HistoryEditor k={path.slice(8)} history={report.patient.history} readonly={readonly} h={h} onClose={onClose} />;
  }
  const p = path.replace(/\.tirads$/, ".physician_tirads");
  const def = defs.fields[defKey(path)];
  if (!def) {
    return (
      <div className="ctx-none">
        Đoạn này được ghép từ nhiều đặc điểm.
        <button className="link small" onClick={() => { onShow(path); onClose(); }}>Mở ở cột chấm điểm</button>
      </div>
    );
  }
  const closing = (fn) => async (...args) => { const out = await fn(...args); onClose(); return out; };
  const hh = {
    ...h,
    choose: def.kind === "choice" ? closing(h.choose) : h.choose,
    unknown: closing(h.unknown),
    flag: closing(h.flag),
  };
  return (
    <div className="ctx-field">
      <AttrRow path={p} def={def} fs={report.fields[p]} readonly={readonly} h={hh} />
      <button className="link small ctx-show" onClick={() => { onShow(p); onClose(); }}>Mở ở cột chấm điểm</button>
    </div>
  );
}

const CATS = [["composition", "Thành phần"], ["echogenicity", "Hồi âm"], ["shape", "Hình dạng"],
  ["margin", "Bờ"], ["echogenic_foci", "Ổ tăng âm"]];
const trClass = (tr) => (tr ? `lv${tr.replace(/\D/g, "")}` : "lv0");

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
        {CATS.map(([k, label]) => {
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

export default function FindingsPanel({ report, defs, templates, tab, onTab, readonly, h, reminders }) {
  const tabs = findingTabs(report);
  const f = report.fields;
  const body = useRef(null);
  // the sections rail can be folded to a narrow strip; the choice is remembered on this computer
  const [railOpen, setRailOpen] = useState(() => readPref("v2t-rail") !== "closed");
  const toggleRail = () => {
    setRailOpen((open) => {
      writePref("v2t-rail", open ? "closed" : "open");
      return !open;
    });
  };
  const short = (t) => (t.id === "gland" ? "TG" : t.id === "other" ? "H" : `${t.label.startsWith("Nốt") ? "N" : "K"}${t.label.replace(/\D/g, "")}`);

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
      const name = n.non_mass ? `Vùng không tạo khối ${n.index}` : `Nốt ${n.index}`;
      content = (
        <>
          {/* a nodule the system heard but the physician did not mean is deleted from here */}
          <div className="fx-nhead">
            <h2 className="fx-title">{name}</h2>
            {!readonly && (
              <button type="button" className="fx-del" onClick={() => h.removeNodule(nid)}
                title={`Xóa ${name.toLowerCase()} khỏi báo cáo (lời đọc giữ nguyên)`}>
                <Icon name="trash" size={16} />{n.non_mass ? "Xóa vùng" : "Xóa nốt"}
              </button>
            )}
          </div>
          {n.non_mass ? (
            <div className="score lv0 score-nonmass">
              <div className="score-rec"><b>Vùng không tạo khối</b><span>Không chấm TI-RADS cho vùng này.</span></div>
            </div>
          ) : (
            <Scoreboard n={n} defs={defs} readonly={readonly} onJump={jump}
              f={f} stated={f[`nodules.${nid}.physician_tirads`]}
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
    <div className={`fx ${railOpen ? "" : "rail-closed"}`}>
      <nav className="fx-rail" aria-label="Phần của báo cáo">
        <div className="fx-tabs" role="tablist">
          <button className="fx-toggle" onClick={toggleRail} aria-expanded={railOpen}
            title={railOpen ? "Thu gọn cột" : "Mở rộng cột"} aria-label={railOpen ? "Thu gọn cột" : "Mở rộng cột"}>
            <Icon name="sidebar" size={18} />
          </button>
          {tabs.map((t) => (
            <button key={t.id} role="tab" aria-selected={t.id === tab} onClick={() => onTab(t.id)}
              className={t.tr ? trClass(t.tr) : ""}>
              <span className="fx-tab-short" aria-hidden="true">{short(t)}</span>
              <span className="fx-tab-name">{t.label}</span>
              {t.tr && <span className="fx-tr">{t.provisional ? "≥" : ""}{t.tr}</span>}
              {needPerTab[t.id] > 0 && <span className="fx-need" title={`${needPerTab[t.id]} mục cần xem`}>{needPerTab[t.id]}</span>}
            </button>
          ))}
          {!readonly && <button className="fx-add" onClick={h.addNodule} title="Thêm nốt">+<span> Thêm nốt</span></button>}
        </div>
        {reminders}
      </nav>
      <div className="fx-body" ref={body}>{content}</div>
    </div>
  );
}
