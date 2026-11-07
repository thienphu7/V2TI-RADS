// Dictation workspace: report (left 60%); findings, reminders and transcript (right 40%).
import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { api } from "../api.js";
import { navigate } from "../App.jsx";
import { Dictation } from "../audio/dictation.js";
import { Icon, ThemeToggle } from "../components/common.jsx";
import PatientHistory from "../components/PatientHistory.jsx";
import SplitStack from "../components/SplitStack.jsx";
import TypeChat from "../workspace/TypeChat.jsx";
import { printStatus, sameValue, toast } from "../util.js";
import DictationControl from "../workspace/DictationControl.jsx";
import { BlockedDialog, FinalizeDialog, TemplateEditor } from "../workspace/Dialogs.jsx";
import FindingsPanel, { findingTabs, tabFor } from "../workspace/FindingsPanel.jsx";
import ReportPanel from "../workspace/ReportPanel.jsx";
import { RemindersPanel, TranscriptPanel } from "../workspace/SidePanels.jsx";

const AUTO_FOLLOW_MS = 15000;

export default function Workspace({ id }) {
  const [report, setReport] = useState(null);
  const [ref, setRef] = useState(null); // defs + templates
  const [engines, setEngines] = useState(null);
  const [dictState, setDictState] = useState("off");
  const [level, setLevel] = useState(0);
  const [partial, setPartial] = useState("");
  const [micError, setMicError] = useState("");
  const [elapsed, setElapsed] = useState(0);
  const [loadingFor, setLoadingFor] = useState(0);
  const [tab, setTab] = useState("gland");
  const [dialog, setDialog] = useState(null);
  const [pane, setPane] = useState("report"); // which pane shows on tablets / phones
  const [leftPct, setLeftPct] = useState(() => {
    try { return Number(localStorage.getItem("v2t-left-pct-2")) || 40; } catch { return 40; }
  });
  const mainRef = useRef(null);
  const saveLeft = (v) => {
    setLeftPct(v);
    try { localStorage.setItem("v2t-left-pct-2", String(v)); } catch { /* session only */ }
  };

  // drag the divider between the report and the assist panes
  const startColumnDrag = (e) => {
    e.preventDefault();
    const el = e.currentTarget;
    try { el.setPointerCapture(e.pointerId); } catch { /* synthetic or lost pointer */ }
    el.classList.add("dragging");
    const box = mainRef.current.getBoundingClientRect();
    const pct = (x) => Math.min(72, Math.max(32, ((x - box.left) / box.width) * 100));
    const onMove = (ev) => setLeftPct(pct(ev.clientX));
    const onUp = (ev) => {
      el.removeEventListener("pointermove", onMove);
      el.removeEventListener("pointerup", onUp);
      el.classList.remove("dragging");
      saveLeft(pct(ev.clientX));
    };
    el.addEventListener("pointermove", onMove);
    el.addEventListener("pointerup", onUp);
  };
  const nudgeColumns = (e) => {
    if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
    e.preventDefault();
    saveLeft(Math.min(72, Math.max(32, leftPct + (e.key === "ArrowLeft" ? -2 : 2))));
  };
  const [flash, setFlash] = useState({ paths: [], n: 0 });
  const root = useRef(null);
  const dictation = useRef(null);
  const reportRef = useRef(null);
  const lastTabClick = useRef(0);
  const resumeAfterLoad = useRef(false);
  reportRef.current = report;
  const readonly = report?.status === "finalized";

  /** Apply a new case view and highlight the fields whose value changed. */
  const applyReport = useCallback((next, fromVoice = false) => {
    const prev = reportRef.current;
    if (prev) {
      const changed = Object.keys(next.fields).filter((p) => !sameValue(prev.fields[p]?.value, next.fields[p].value)
        || prev.fields[p]?.status !== next.fields[p].status);
      if (fromVoice && changed.length && Date.now() - lastTabClick.current > AUTO_FOLLOW_MS) {
        const target = tabFor(changed.find((p) => p.startsWith("nodules.")) || changed[0]);
        if (target) setTab(target);
      }
      setFlash((f) => ({ paths: changed, n: f.n + 1 }));
    }
    setReport(next);
  }, []);

  const act = useCallback(async (fn) => {
    try {
      const next = await fn();
      if (next?.fields) applyReport(next);
      return next;
    } catch (err) {
      if (err.code === "FINALIZATION_BLOCKED") setDialog({ kind: "blocked", errors: err.details.issues || [] });
      else toast(err.message);
      return null;
    }
  }, [applyReport]);

  // initial load
  useEffect(() => {
    Promise.all([api.report(id), api.fieldDefinitions(), api.templates(), api.engines()])
      .then(([r, defs, templates, eng]) => {
        setReport(r);
        setRef({ defs, templates });
        setEngines(eng);
        if (r.nodules.length) setTab(`n${r.nodules[0].id}`);
      })
      .catch((err) => setReport({ error: err.message }));
  }, [id]);

  // microphone + websocket
  useEffect(() => {
    const d = new Dictation(id, {
      onState: (s) => setDictState(s),
      onPartial: (t) => setPartial(t),
      onFinal: () => setPartial(""),
      onReport: (r) => applyReport(r, true),
      // device problems stay in the control; recognition problems get a short notice
      onError: (msg, code) => (code ? toast("Nhận diện tạm gián đoạn, vui lòng đọc lại câu vừa rồi.") : setMicError(msg)),
      onLevel: (lv) => setLevel(lv),
    });
    dictation.current = d;
    return () => { d.stop(); };
  }, [id, applyReport]);

  // engine status polling; restart the microphone after a mode switch finishes loading
  useEffect(() => {
    const t = setInterval(async () => {
      try {
        const next = await api.engines();
        setEngines((prev) => {
          const wasReady = prev?.engines.find((e) => e.mode === next.active)?.state === "ready";
          const nowReady = next.engines.find((e) => e.mode === next.active)?.state === "ready";
          if (resumeAfterLoad.current && nowReady && !wasReady) {
            resumeAfterLoad.current = false;
            dictation.current?.start();
          }
          return next;
        });
      } catch { /* backend restarting */ }
    }, 1000);
    return () => clearInterval(t);
  }, []);

  // the SLM reads the transcript in the background; follow it until its answer is merged
  const slmState = report?.slm?.state;
  useEffect(() => {
    if (slmState !== "queued" && slmState !== "running") return undefined;
    const t = setInterval(async () => {
      try {
        const next = await api.report(id);
        if (next?.fields) applyReport(next);
      } catch { /* keep the current view; the next tick retries */ }
    }, 1500);
    return () => clearInterval(t);
  }, [id, slmState, applyReport]);

  // listening time and loading time counters
  useEffect(() => {
    if (dictState !== "listening") return undefined;
    const t = setInterval(() => setElapsed((s) => s + 1), 1000);
    return () => clearInterval(t);
  }, [dictState]);
  const activeState = engines?.engines.find((e) => e.mode === engines.active)?.state;
  useEffect(() => {
    if (activeState !== "loading") { setLoadingFor(0); return undefined; }
    const t = setInterval(() => setLoadingFor((s) => s + 1), 1000);
    return () => clearInterval(t);
  }, [activeState]);

  const toggleMic = useCallback(async () => {
    const d = dictation.current;
    if (!d || reportRef.current?.status === "finalized") return;
    setMicError("");
    if (d.state === "off") await d.start();
    else if (d.state === "listening") d.pause();
    else if (d.state === "paused") d.resume();
  }, []);

  useEffect(() => {
    const onKey = (e) => {
      if (e.key === "F9") { e.preventDefault(); toggleMic(); }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [toggleMic]);

  // flash changed fields (report spans and findings rows)
  useLayoutEffect(() => {
    if (!root.current || !flash.paths.length) return;
    for (const p of flash.paths) {
      root.current.querySelectorAll(`[data-field="${p}"], [data-attr="${p}"]`).forEach((el) => {
        el.classList.remove("flash");
        void el.offsetWidth; // restart the animation
        el.classList.add("flash");
      });
    }
  }, [flash]);

  if (!report || !ref) return <div className="page muted">Đang mở hồ sơ…</div>;
  if (report.error) return <div className="page">Không mở được hồ sơ: {report.error}. <a href="#/cases">Về danh sách</a></div>;

  async function switchMode(mode) {
    if (mode === engines.active) return;
    setMicError("");
    const target = engines.engines.find((e) => e.mode === mode);
    // a loaded engine takes over from the next sentence without stopping the microphone
    if (target?.state !== "ready" && dictation.current.state !== "off") {
      resumeAfterLoad.current = true;
      await dictation.current.stop();
    }
    setEngines(await api.setEngine(mode));
  }

  function focusField(field) {
    if (!field) return;
    const flashEl = (el) => { if (el) { el.classList.remove("flash"); void el.offsetWidth; el.classList.add("flash"); } };
    if (field.startsWith("section.")) {
      const el = root.current.querySelector(`[data-key="${field.slice(8)}"]`);
      el?.scrollIntoView({ block: "center", behavior: "smooth" });
      return flashEl(el);
    }
    if (field === "defaults" || field === "suggestions") {
      root.current.querySelectorAll(field === "defaults" ? "[data-default]" : ".s-suggested").forEach(flashEl);
      return undefined;
    }
    const path = field.replace(/\.tirads$/, ".physician_tirads");
    const t = tabFor(path);
    if (t) { setTab(t); lastTabClick.current = Date.now(); }
    setTimeout(() => {
      const row = root.current?.querySelector(`[data-attr="${path}"]`);
      row?.scrollIntoView({ block: "nearest", behavior: "smooth" });
      flashEl(row);
    }, 30);
    return undefined;
  }

  const h = {
    choose: (path, kind, value, fs) => {
      lastTabClick.current = Date.now();
      if (kind === "multi") {
        let cur = Array.isArray(fs.value) ? [...fs.value] : [];
        if (fs.status === "suggested" && cur.includes(value) && cur.length === 1) return act(() => api.setOverride(id, path, cur));
        if (value === "none") cur = cur.includes("none") ? [] : ["none"];
        else cur = cur.includes(value) ? cur.filter((v) => v !== value) : [...cur.filter((v) => v !== "none"), value];
        return act(() => (cur.length ? api.setOverride(id, path, cur) : api.clearOverride(id, path)));
      }
      if (fs.value === value && fs.status === "confirmed") return null;
      return act(() => api.setOverride(id, path, value));
    },
    unknown: (path) => act(() => api.setOverride(id, path, null, true)),
    flag: (path, fs) => {
      const on = fs.value === true || fs.value === "normal";
      if (on && fs.status === "suggested") return act(() => api.setOverride(id, path, fs.value));
      return act(() => api.setOverride(id, path, !on));
    },
    setDims: (path, dims) => act(() => (Object.values(dims).every((v) => v === null)
      ? api.clearOverride(id, path) : api.setOverride(id, path, dims))),
    setValue: (path, v) => act(() => (v === null ? api.clearOverride(id, path) : api.setOverride(id, path, v))),
    revert: (path) => act(() => api.clearOverride(id, path)),
    addNodule: () => {
      const next = Math.max(0, ...report.nodules.map((n) => n.id)) + 1;
      setTab(`n${next}`);
      lastTabClick.current = Date.now();
      return act(() => api.setOverride(id, `nodules.${next}._added`, true));
    },
    removeNodule: (nid) => {
      if (!window.confirm("Xóa nốt này khỏi báo cáo? (Lời đọc không thay đổi)")) return null;
      return act(() => api.setOverride(id, `nodules.${nid}._removed`, true));
    },
  };

  async function startFinalize() {
    if (dictation.current.state !== "off") await dictation.current.stop();
    const errors = report.issues.filter((i) => i.severity === "error");
    setDialog(errors.length ? { kind: "blocked", errors } : { kind: "finalize" });
  }

  async function closeTemplateEditor(choice, body) {
    setDialog(null);
    const tpl = ref.templates.find((t) => t.id === report.template_id);
    try {
      if (choice === "delete") {
        if (!window.confirm(`Xóa mẫu “${tpl.name}”?`)) return;
        await api.updateReport(id, { template_id: "nodule" });
        await api.deleteTemplate(tpl.id);
      } else if (choice === "new" || choice === "update") {
        const saved = choice === "new" ? await api.createTemplate(body) : await api.updateTemplate(tpl.id, body);
        await api.updateReport(id, { template_id: saved.id });
        toast(`Đã lưu mẫu “${saved.name}”`);
      } else return;
      setRef({ ...ref, templates: await api.templates() });
      applyReport(await api.report(id));
    } catch (err) {
      toast(err.message);
    }
  }

  const tabs = findingTabs(report);
  const currentTab = tabs.some((t) => t.id === tab) ? tab : "gland";
  const template = ref.templates.find((t) => t.id === report.template_id);
  const status = printStatus(report);

  return (
    <div className="ws" ref={root}>
      <header className="ws-head">
        <div className="head-left">
          <button className="btn ghost" onClick={() => navigate("#/cases")} title="Danh sách hồ sơ"><Icon name="back" />Hồ sơ</button>
          <span className={`badge ${status.cls}`}>{status.label}</span>
        </div>
        <DictationControl dictState={dictState} level={level} engines={engines} readonly={readonly} elapsed={elapsed}
          error={micError} switching={resumeAfterLoad.current} loadingFor={loadingFor} onToggle={toggleMic} onMode={switchMode} />
        <div className="head-actions">
          <ThemeToggle />
          <button className="btn ghost" onClick={() => setDialog({ kind: "history" })} title="Các lần siêu âm trước của bệnh nhân">
            <Icon name="history" />Lịch sử khám</button>
          <button className="btn primary" onClick={() => (readonly ? navigate(`#/cases/${id}/preview`) : startFinalize())}>
            {readonly ? "Xem bản in" : "Hoàn tất"}</button>
        </div>
      </header>
      {readonly ? (
        <div className="banner">Báo cáo đã hoàn tất{report.printed_at ? " và đã in" : ""}. Nội dung chỉ xem.
          <button className="link" onClick={() => act(() => api.reopen(id))}>Mở lại để chỉnh sửa</button></div>
      ) : <div />}
      <div className="pane-switch" role="group" aria-label="Chọn khung hiển thị">
        <button aria-pressed={pane === "report"} onClick={() => setPane("report")}>Báo cáo</button>
        <button aria-pressed={pane === "assist"} onClick={() => setPane("assist")}>
          Trích xuất & lời đọc{report.issues.length ? ` (${report.issues.length})` : ""}</button>
      </div>
      <div className={`ws-main show-${pane}`} ref={mainRef} style={{ "--left": `${leftPct}%` }}>
        <ReportPanel report={report} templates={ref.templates} readonly={readonly} onFieldClick={focusField}
          onTemplateChange={(tid) => act(() => api.updateReport(id, { template_id: tid }))}
          onTemplateEdit={() => setDialog({ kind: "template" })}
          onSaveSection={(key, text) => act(() => api.editSection(id, key, text))}
          onSign={(k, v) => act(() => api.updateReport(id, { [k]: v }))}>
          {!readonly && <TypeChat transcript={report.transcript} onSend={(text) => act(() => api.addSegment(id, text))} />}
        </ReportPanel>
        <div className="col-splitter" role="separator" aria-orientation="vertical" tabIndex={0}
          aria-label="Kéo để đổi độ rộng" title="Kéo để đổi độ rộng · bấm đúp để đặt lại"
          onPointerDown={startColumnDrag} onKeyDown={nudgeColumns} onDoubleClick={() => saveLeft(54)} />
        <SplitStack className="right" storageKey="v2t-right-panels-2" defaults={[60, 18, 22]}>
          <FindingsPanel report={report} defs={ref.defs} templates={ref.templates} tab={currentTab} readonly={readonly} h={h}
            onTab={(t) => { setTab(t); lastTabClick.current = Date.now(); }} />
          <RemindersPanel checklist={report.checklist} readonly={readonly} onFocus={focusField}
            onConfirm={(kind) => act(() => api.confirm(id, kind))} />
          <TranscriptPanel transcript={report.transcript} partial={partial} readonly={readonly}
            onEdit={(segId, text) => act(() => api.editSegment(id, segId, text))}
            onDelete={(segId) => act(() => api.deleteSegment(id, segId))} />
        </SplitStack>
      </div>
      {dialog?.kind === "finalize" && (
        <FinalizeDialog report={report} onClose={async (v) => {
          setDialog(null);
          if (v === "ok" && await act(() => api.finalize(id))) navigate(`#/cases/${id}/preview`);
        }} />
      )}
      {dialog?.kind === "blocked" && (
        <BlockedDialog errors={dialog.errors} onClose={() => { setDialog(null); focusField(dialog.errors[0]?.field); }} />
      )}
      {dialog?.kind === "template" && (
        <TemplateEditor template={template} defaultPhrases={ref.defs.default_phrases} onClose={closeTemplateEditor} />
      )}
      {dialog?.kind === "history" && <PatientHistory patient={report.patient} currentId={report.id} onClose={() => setDialog(null)} />}
    </div>
  );
}
