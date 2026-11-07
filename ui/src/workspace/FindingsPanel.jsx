// Right panel, top: extracted findings as choices. One click confirms or corrects a value;
// the line under each choice explains where the suggestion came from.
import { useEffect, useState } from "react";
import { Icon } from "../components/common.jsx";
import { capitalize, fmtClock, fmtNum } from "../util.js";

const NODULE_ROWS = ["lobe", "segment", "detail", "size", "composition", "predominant", "echogenicity",
  "shape", "margin", "definition", "echogenic_foci", "physician_tirads", "other_description", "kind"];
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

const SLM_TEXT = {
  idle: "AI chờ lời đọc",
  queued: "AI chờ bác sĩ ngừng đọc…",
  running: "AI đang đọc lời bác sĩ…",
};
const SLM_ERRORS = {
  LLM_UNAVAILABLE: "AI chưa chạy (Ollama chưa bật)",
  LLM_MODEL_MISSING: "AI chưa có model, cần ollama pull",
  LLM_TIMEOUT: "AI trả lời quá thời gian",
  LLM_INVALID_OUTPUT: "AI trả lời không đúng mẫu",
};

/** SLM state next to the panel title; the SLM only fills findings the rules left empty. */
function SlmBadge({ slm }) {
  if (!slm || slm.state === "off") return null;
  let text = SLM_TEXT[slm.state];
  if (slm.state === "ready") text = slm.filled ? `AI điền thêm ${slm.filled} mục` : "AI không thấy mục nào cần điền thêm";
  if (slm.state === "error") text = SLM_ERRORS[slm.error_code] || "AI gặp lỗi";
  const title = [slm.model, slm.request_version, slm.duration_s && `${slm.duration_s} s`].filter(Boolean).join(" · ");
  return <span className={`aside slm slm-${slm.state}`} title={title}>{text}</span>;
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

function DraftInput({ value, onCommit, className = "", ...rest }) {
  const [v, setV] = useState(value);
  useEffect(() => setV(value), [value]);
  return <input className={className} value={v} onChange={(e) => setV(e.target.value)}
    onBlur={() => v !== value && onCommit(v)} onKeyDown={(e) => e.key === "Enter" && e.target.blur()} {...rest} />;
}

function AttrRow({ path, def, fs, points, readonly, h }) {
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
    <div className="attr" data-attr={path}>
      <div className="attr-label">{capitalize(def.label)}
        {cat && <span className="pts">{points === null || points === undefined ? "—" : `+${points}`}</span>}</div>
      {control}
      <Why fs={fs} def={def} readonly={readonly} onRevert={h.revert} />
    </div>
  );
}

export default function FindingsPanel({ report, defs, templates, tab, onTab, readonly, h }) {
  const tabs = findingTabs(report);
  const f = report.fields;
  let body;
  if (tab === "gland") {
    body = GLAND_ROWS.map((p) => <AttrRow key={p} path={p} def={defs.fields[p]} fs={f[p]} readonly={readonly} h={h} />);
  } else if (tab === "other") {
    const kind = templates.find((t) => t.id === report.template_id)?.kind;
    const rows = ["lymph.right.status", "lymph.right.description", "lymph.left.status", "lymph.left.description"];
    if (f["lymph.unsided.description"]?.value) rows.push("lymph.unsided.description");
    if (kind === "follow_up" || f.comparison?.value) rows.push("comparison");
    if (kind === "postop" || f["postop.procedure"]?.value || f["postop.bed"]?.value) rows.push("postop.procedure", "postop.remnant", "postop.bed");
    body = (
      <>
        {rows.map((p) => <AttrRow key={p} path={p} def={defs.fields[p]} fs={f[p]} readonly={readonly} h={h} />)}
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
      const th = defs.thresholds_mm[a.tr_level] || {};
      const thText = a.tr_level ? (th.fna_min ? `Ngưỡng ACR ${a.tr_level}: FNA ≥ ${th.fna_min} mm, theo dõi ≥ ${th.follow_up_min} mm`
        : `Ngưỡng ACR ${a.tr_level}: không cần FNA`) : "";
      const statusText = { complete: "", provisional: " · tạm tính, còn thiếu đặc điểm", insufficient: " · chưa đủ dữ liệu",
        not_scored: "" }[a.tr_status];
      const comp = f[`nodules.${nid}.composition`]?.value;
      const rows = n.non_mass ? NON_MASS_ROWS : NODULE_ROWS.filter((k) => k !== "predominant" || comp === "mixed_cystic_solid");
      const title = n.non_mass ? "Vùng không tạo khối · không chấm TI-RADS"
        : a.tr_level ? `${a.tr_status === "complete" ? "" : "≥ "}${a.tr_level}` : "Chưa tính được TI-RADS";
      body = (
        <>
          <div className="nsum" title={`${defs.acr_reference} · ${report.rules_version}`}>
            <b>{title}</b>
            {a.points.total !== null && ` · ${a.points.total} điểm`}{statusText}
            {a.max_dimension_mm && ` · lớn nhất ${fmtNum(a.max_dimension_mm)} mm`}
            {!n.non_mass && <div>{a.recommendation.rationale}</div>}
            <div className="muted small">{!n.non_mass && thText}
              {!readonly && <>{!n.non_mass && " · "}<button className="link danger small" onClick={() => h.removeNodule(nid)}>
                {n.non_mass ? "Xóa vùng này" : "Xóa nốt này"}</button></>}</div>
          </div>
          {rows.map((k) => {
            const path = `nodules.${nid}.${k}`;
            const def = defs.fields[`nodule.${k}`];
            return <AttrRow key={path} path={path} def={def} fs={f[path]} readonly={readonly} h={h}
              points={def?.acr_category ? a.points[def.acr_category] : undefined} />;
          })}
        </>
      );
    }
  }
  return (
    <div className="panel p-findings">
      <div className="panel-head"><Icon name="list" size={17} />Thông tin trích xuất<SlmBadge slm={report.slm} /></div>
      <div className="tabs" role="tablist">
        {tabs.map((t) => (
          <button key={t.id} role="tab" aria-selected={t.id === tab} onClick={() => onTab(t.id)}>
            {t.label}{t.tr && <span className="tr-pill">{t.provisional ? "≥" : ""}{t.tr}</span>}
          </button>
        ))}
        {!readonly && <button onClick={h.addNodule} title="Thêm nốt thủ công">+ Nốt</button>}
      </div>
      <div className="findings-body">
        {body}
      </div>
    </div>
  );
}
