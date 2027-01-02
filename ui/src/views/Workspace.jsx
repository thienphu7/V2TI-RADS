// Case workspace: dictation bar on top; scoring (sections rail, the TI-RADS score strip or the Lung-RADS
// exam bar, findings) on the left; the report as it will print, or the transcript, on the right.
import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { api } from "../api.js";
import { navigate } from "../App.jsx";
import { playCue } from "../audio/cue.js";
import { Dictation } from "../audio/dictation.js";
import { getMic } from "../audio/micPrefs.js";
import { syncProfile } from "../audio/voiceProfile.js";
import { AudioSettingsButton, useAudioSettings } from "../components/AudioSettings.jsx";
import { Icon, Spinner, ThemeToggle } from "../components/common.jsx";
import PatientHistory from "../components/PatientHistory.jsx";
import LoadFailed from "../components/LoadFailed.jsx";
import PidChip from "../components/PidChip.jsx";
import RadsChip from "../components/RadsChip.jsx";
import { loadError } from "../loadError.js";
import { readPref, writePref } from "../prefs.js";
import { lesionLevel, lesionNoun, radsOf, templatesEditable, versionOf } from "../rads/index.js";
import { plainLines, sameContent, sectionContent, sectionText, withMarkers } from "../report/lines.js";
import { capitalize, fmtNum, sameValue, toast } from "../util.js";
import DictationControl from "../workspace/DictationControl.jsx";
import { BlockedDialog, DeleteNoduleDialog, FinalizeDialog, RestoreSectionDialog, SectionConflictDialog, WaitSlmDialog } from "../workspace/Dialogs.jsx";
import TemplateEditor from "../workspace/TemplateEditor.jsx";
import FindingsPanel, { FieldEditor, findingTabs, tabFor } from "../workspace/FindingsPanel.jsx";
import { stepNoduleTab } from "../workspace/noduleStep.js";
import ReportPanel from "../workspace/ReportPanel.jsx";
import { rests, saveOnSeen } from "../workspace/saveGuard.js";
import { slmBadge } from "../workspace/slmBadge.js";
import { RemindersPanel } from "../workspace/SidePanels.jsx";
import "../workspace/workspace.css";

const AUTO_FOLLOW_MS = 15000;

/** What tells one nodule from another on screen: its name, location, size and level. */
function noduleFacts(n, report, defs) {
  const noun = lesionNoun(report);
  const name = n.non_mass ? `vùng không tạo khối ${n.index}` : `${capitalize(noun)} ${n.index}`;
  const value = (k) => report.fields[`nodules.${n.id}.${k}`]?.value;
  const lobe = value("lobe");
  const lobeLabel = lobe ? defs?.fields["nodule.lobe"]?.options.find((o) => o.value === lobe)?.label : null;
  const size = value("size");
  const dims = size && typeof size === "object" ? Object.values(size).filter((v) => v !== null) : [];
  const sizeLabel = dims.length ? `${dims.map(fmtNum).join(" × ")} mm` : null;
  const tr = n.non_mass ? null : lesionLevel(n, report).label;
  const meta = [lobeLabel, sizeLabel].filter(Boolean).join(" · ");
  // "Nốt 2 (thùy trái, 6 × 5 × 4 mm, TR3)" for the toast after the delete
  const parts = [lobeLabel?.toLowerCase(), sizeLabel, tr].filter(Boolean);
  return { name, noun, meta, tr, nonMass: n.non_mass, summary: parts.length ? `${name} (${parts.join(", ")})` : name };
}

export default function Workspace({ id }) {
  const [report, setReport] = useState(null);
  const [failed, setFailed] = useState(null);
  const [attempt, setAttempt] = useState(0);
  const [ref, setRef] = useState(null); // defs + templates
  const [engines, setEngines] = useState(null);
  const [dictState, setDictState] = useState("off");
  const [asrPhase, setAsrPhase] = useState(null); // "transcribing" | "fallback" while a cloud pass is decoded
  const [offline, setOffline] = useState(false); // the server is away; the reading is kept and sent later
  const [level, setLevel] = useState(0);
  const [partial, setPartial] = useState("");
  const [micError, setMicError] = useState("");
  const [elapsed, setElapsed] = useState(0);
  const [loadingFor, setLoadingFor] = useState(0);
  const [tab, setTab] = useState(null); // null: the first section of the layout
  const [dialog, setDialog] = useState(null);
  const [switchNote, setSwitchNote] = useState(null); // automatic move to the nodule template
  const [pane, setPane] = useState("assist"); // which pane shows on tablets / phones
  const [leftPct, setLeftPct] = useState(() => {
    return Number(readPref("v2r-assist-pct")) || 60;
  });
  const mainRef = useRef(null);
  const saveLeft = (v) => {
    setLeftPct(v);
    writePref("v2r-assist-pct", String(v));
  };

  // drag the divider between the report and the assist panes
  const startColumnDrag = (e) => {
    e.preventDefault();
    const el = e.currentTarget;
    try { el.setPointerCapture(e.pointerId); } catch { /* synthetic or lost pointer */ }
    el.classList.add("dragging");
    const box = mainRef.current.getBoundingClientRect();
    const pct = (x) => Math.min(70, Math.max(38, ((x - box.left) / box.width) * 100));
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
    saveLeft(Math.min(70, Math.max(38, leftPct + (e.key === "ArrowLeft" ? -2 : 2))));
  };
  const keyActions = useRef(null); // shortcuts that need the loaded case; set on every render
  const voice = useRef(null); // carries out a voice command; set on every render
  const [commands, setCommands] = useState("off"); // voice commands in this session: on | shadow | off
  // the wake word of this session as the physician says it ("Trợ lý ơi"), from the backend
  const [wake, setWake] = useState("");
  // what the assistant is doing, drawn as a frame around the screen: { kind: "waiting" | "done", ms, n }
  const [frame, setFrame] = useState(null);
  const [flash, setFlash] = useState({ paths: [], rows: false, n: 0 });
  const [focusTarget, setFocusTarget] = useState(null);
  const root = useRef(null);
  const dictation = useRef(null);
  const saving = useRef(null); // the last change of this page still on its way to the backend
  const reportRef = useRef(null);
  const defsRef = useRef(null); // the findings layout, for callbacks made before a re-render
  const lastTabClick = useRef(0);
  const resumeAfterLoad = useRef(false);
  reportRef.current = report;
  defsRef.current = ref?.defs ?? null;
  const readonly = report?.status === "finalized";

  /** Apply a new case view and highlight the fields whose value changed. */
  const applyReport = useCallback((next, fromVoice = false) => {
    const prev = reportRef.current;
    if (prev?.id === next.id && next.version < prev.version) return; // an answer overtaken by a newer one
    if (prev) {
      const changed = Object.keys(next.fields).filter((p) => !sameValue(prev.fields[p]?.value, next.fields[p].value)
        || prev.fields[p]?.status !== next.fields[p].status);
      if (fromVoice && changed.length && Date.now() - lastTabClick.current > AUTO_FOLLOW_MS) {
        const target = tabFor(changed.find((p) => p.startsWith("nodules.")) || changed[0], defsRef.current);
        if (target) setTab(target);
      }
      setFlash((f) => ({ paths: changed, rows: fromVoice, n: f.n + 1 }));
      if (!prev.template_switch && next.template_switch) setSwitchNote(next.template_switch);
    }
    if (!next.template_switch) setSwitchNote(null);
    reportRef.current = next; // a voice command can arrive before the next render
    setReport(next);
  }, []);

  const act = useCallback(async (fn) => {
    try {
      const next = await fn();
      if (next?.fields) applyReport(next);
      return next;
    } catch (err) {
      if (err.code === "FINALIZATION_BLOCKED") setDialog({ kind: "blocked", errors: err.details.issues || [] });
      else if (err.code === "STALE_EDIT") {
        applyReport(err.latest);
        toast("Nội dung này vừa thay đổi (lời đọc, AI hoặc màn hình khác) nên thao tác chưa được lưu. Hãy xem lại.", { ms: 6000 });
      } else if (err.code === "NODULE_MOVED") {
        // the nodules were renumbered since this screen was drawn: show the current ones
        toast("Danh sách nốt vừa thay đổi theo lời đọc. Hãy kiểm tra lại và chọn lại trên đúng nốt.");
        api.report(id).then(applyReport).catch(() => {});
      } else toast(err.message);
      return null;
    }
  }, [applyReport, id]);

  /**
   * Make a change that rests on `read` of the case as it is on the screen, or as it was in `seen`.
   * Changes of this page go one after the other; one that waited for another (a double click)
   * rests on what that one left.
   */
  const change = (read, send, seen = null) => {
    const before = saving.current;
    const shown = read(seen ?? report);
    const mine = (before ?? Promise.resolve()).then(() => act(() => saveOnSeen({
      current: () => reportRef.current, reload: () => api.report(id), read,
      was: before && !seen ? read(reportRef.current) : shown, send,
    })));
    saving.current = mine;
    mine.finally(() => { if (saving.current === mine) saving.current = null; });
    return mine;
  };

  // anchor of the nodule shown under a nodules.<id>.* path, sent with each edit on it
  const anchorOf = (path) => {
    const m = /^nodules\.(\d+)\./.exec(path);
    return m ? report?.nodules.find((n) => n.id === Number(m[1]))?.anchor ?? null : null;
  };
  const setOv = (path, value, unknown = false) => change(rests.field(path),
    (v) => api.setOverride(id, path, value, unknown, anchorOf(path), v));
  const clearOv = (path) => change(rests.field(path), (v) => api.clearOverride(id, path, anchorOf(path), v));

  // initial load
  useEffect(() => {
    // dictation opens with this account's voice profile, or none when there is no consent for it
    // the findings layout and the templates are those of the report's form (RADS system)
    setFailed(null);
    const loading = api.report(id);
    const ofForm = (load) => loading.then((r) => load(r.form_id));
    Promise.all([loading, ofForm(api.fieldDefinitions), ofForm(api.templates), api.engines(), syncProfile()])
      .then(([r, defs, templates, eng]) => {
        setReport(r);
        setRef({ defs, templates });
        setEngines(eng);
        if (r.nodules.length) setTab(`n${r.nodules[0].id}`);
      })
      .catch(setFailed);
  }, [id, attempt]);

  // microphone + websocket
  useEffect(() => {
    const d = new Dictation(id, {
      onState: (s) => setDictState(s),
      onPhase: (p) => setAsrPhase(p),
      onLink: (up) => setOffline(!up),
      onPartial: (t) => setPartial(t),
      onFinal: () => { setPartial(""); setFrame(null); },
      onCommands: (mode, word) => { setCommands(mode); setWake(capitalize(word)); },
      onReport: (r) => applyReport(r, true),
      onCommand: (c) => { setPartial(""); voice.current?.(c); },
      // device problems stay in the control; recognition problems get a short notice
      onError: (msg, code) => (code === "ASR_CLOUD_FAILED" ? toast(msg)
        : code ? toast("Nhận diện tạm gián đoạn, vui lòng đọc lại câu vừa rồi.") : setMicError(msg)),
      onLevel: (lv) => setLevel(lv),
    });
    dictation.current = d;
    const online = () => d.retry();
    // what was read while the server was away exists only in this page
    const leaving = (e) => { if (d.pending > 0) e.preventDefault(); };
    window.addEventListener("online", online);
    window.addEventListener("beforeunload", leaving);
    return () => {
      // another screen of the app may open meanwhile: the reading is still delivered
      d.stop().then(() => {
        window.removeEventListener("online", online);
        window.removeEventListener("beforeunload", leaving);
      });
    };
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

  // back on this tab: show what another tab or person changed meanwhile
  useEffect(() => {
    const refresh = () => {
      if (document.visibilityState !== "visible" || !reportRef.current) return;
      api.report(id).then((next) => { if (next.version > reportRef.current.version) applyReport(next); }).catch(() => {});
    };
    window.addEventListener("focus", refresh);
    document.addEventListener("visibilitychange", refresh);
    return () => {
      window.removeEventListener("focus", refresh);
      document.removeEventListener("visibilitychange", refresh);
    };
  }, [id, applyReport]);

  // the AI answered (or failed) while "Hoàn tất" waited for it: go on to the finalize step
  useEffect(() => {
    if (dialog?.kind !== "waitSlm" || slmState === "queued" || slmState === "running") return;
    if (reportRef.current) openFinalize(reportRef.current);
  }, [dialog, slmState]); // eslint-disable-line react-hooks/exhaustive-deps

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
    if (d.state === "off") await d.start(); // nothing while the last reading is still being delivered
    else if (d.state === "listening") d.pause();
    else if (d.state === "muted") d.resume();
    else if (d.state === "paused") {
      // a microphone chosen during the pause: close this session the usual way, open one on the new device
      if (d.usesMic(getMic())) d.resume();
      else { await d.stop(); await d.start(); }
    }
  }, []);

  useEffect(() => {
    // F9 microphone; Alt+1…9 open a section (gland, nodules, lymph)
    const onKey = (e) => {
      if (e.key === "F9") { e.preventDefault(); toggleMic(); return; }
      if (!e.altKey || e.ctrlKey || e.metaKey || !keyActions.current) return;
      const k = e.code;
      if (/^Digit[1-9]$/.test(k)) { e.preventDefault(); keyActions.current.section(Number(k.slice(5)) - 1); }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [toggleMic]);

  // the frame leaves when the wait for a command is over, or shortly after a command was done
  useEffect(() => {
    if (!frame) return undefined;
    const t = setTimeout(() => setFrame(null), frame.ms);
    return () => clearTimeout(t);
  }, [frame]);

  // flash what changed: report spans always; findings rows only when the change came from the voice,
  // since a row the physician just clicked already shows the new choice under the pointer
  useLayoutEffect(() => {
    if (!root.current || !flash.paths.length) return;
    for (const p of flash.paths) {
      const sel = flash.rows ? `[data-field="${p}"], [data-attr="${p}"]` : `[data-field="${p}"]`;
      root.current.querySelectorAll(sel).forEach((el) => {
        el.classList.remove("flash");
        void el.offsetWidth; // restart the animation
        el.classList.add("flash");
      });
    }
  }, [flash]);

  // The requested pane and tab must be visible before scrolling to a reminder's target.
  useLayoutEffect(() => {
    if (!focusTarget || !root.current) return;
    const { selector, block } = focusTarget;
    const elements = root.current.querySelectorAll(selector);
    elements[0]?.scrollIntoView({ block, behavior: "smooth" });
    for (const el of elements) {
      el.classList.remove("flash");
      void el.offsetWidth;
      el.classList.add("flash");
    }
  }, [focusTarget]);

  const audioSettings = useAudioSettings(dictState !== "off");

  if (failed) {
    return (
      <LoadFailed error={failed} onRetry={() => setAttempt((n) => n + 1)}>
        <button className="btn" onClick={() => navigate("#/cases")}>Danh sách ca</button>
      </LoadFailed>
    );
  }
  if (!report || !ref) return <div className="page muted" role="status">Đang mở ca…</div>;

  async function switchMode(mode) {
    if (mode === engines.active) return;
    try {
      await loadMode(mode);
    } catch (err) {
      resumeAfterLoad.current = false; // a microphone stopped for the change stays off, as its button shows
      toast(`Chưa đổi được chế độ nhận diện. ${loadError(err)}`);
    }
  }

  async function loadMode(mode) {
    setMicError("");
    const target = engines.engines.find((e) => e.mode === mode);
    // an "accurate" session sends its pass whole at the end (ADR 0011): close it, then reopen in the new mode
    if ((mode === "accurate" || engines.active === "accurate") && dictation.current.state !== "off") {
      await dictation.current.stop();
      const next = await api.setEngine(mode);
      setEngines(next);
      if (next.engines.find((e) => e.mode === mode)?.state === "ready") await dictation.current.start();
      else resumeAfterLoad.current = true;
      return;
    }
    // a loaded engine takes over from the next sentence without stopping the microphone
    if (target?.state !== "ready" && dictation.current.state !== "off") {
      resumeAfterLoad.current = true;
      await dictation.current.stop();
    }
    setEngines(await api.setEngine(mode));
  }

  function focusField(field) {
    if (!field) return;
    const section = field.startsWith("section.");
    if (section || field === "defaults" || field === "suggestions") {
      const selector = section ? `[data-key="${field.slice(8)}"]`
        : field === "defaults" ? "[data-default]" : ".s-suggested";
      const inReport = field !== "suggestions" || root.current.querySelector(`.wx-doc ${selector}`);
      setPane(inReport ? "report" : "assist");
      setFocusTarget({ selector: `${inReport ? ".wx-doc" : ".wx-assist"} ${selector}`, block: "center" });
      return;
    }
    setPane("assist");
    const path = field.replace(/\.tirads$/, ".physician_tirads");
    const t = tabFor(path, ref.defs);
    if (t) { setTab(t); lastTabClick.current = Date.now(); }
    setFocusTarget({ selector: `[data-attr="${path}"]`, block: "nearest" });
  }

  const h = {
    choose: (path, kind, value, fs) => {
      lastTabClick.current = Date.now();
      if (kind === "multi") {
        let cur = Array.isArray(fs.value) ? [...fs.value] : [];
        if (fs.status === "suggested" && cur.includes(value) && cur.length === 1) return setOv(path, cur);
        if (value === "none") cur = cur.includes("none") ? [] : ["none"];
        else cur = cur.includes(value) ? cur.filter((v) => v !== value) : [...cur.filter((v) => v !== "none"), value];
        return cur.length ? setOv(path, cur) : clearOv(path);
      }
      if (fs.value === value && fs.status === "confirmed") return null;
      return setOv(path, value);
    },
    unknown: (path) => setOv(path, null, true),
    flag: (path, fs) => {
      const on = fs.value === true || fs.value === "normal";
      if (on && fs.status === "suggested") return setOv(path, fs.value);
      return setOv(path, !on);
    },
    setDims: (path, dims) => (Object.values(dims).every((v) => v === null)
      ? clearOv(path) : setOv(path, dims)),
    setValue: (path, v) => (v === null ? clearOv(path) : setOv(path, v)),
    revert: (path) => clearOv(path),
    setHistory: (key, value) => change(rests.history,
      (v) => api.updateReport(id, { history: { ...report.patient.history, [key]: value } }, v)),
    addNodule: async () => {
      // the server picks the id (never reused); open the tab of the nodule it created
      const before = new Set(report.nodules.map((n) => n.id));
      const next = await act(() => api.addNodule(id));
      const added = next?.nodules.find((n) => !before.has(n.id));
      if (added) {
        setTab(`n${added.id}`);
        lastTabClick.current = Date.now();
      }
      return next;
    },
    // the warning dialog names the nodule; the delete itself runs in deleteNodule
    removeNodule: (nid) => {
      const n = report.nodules.find((x) => x.id === nid);
      if (n) setDialog({ kind: "removeNodule", seen: report, nid, anchor: n.anchor, facts: noduleFacts(n, report, ref?.defs) });
      return null;
    },
  };

  // after the delete a toast offers an undo that brings the same nodule back (the anchor taken
  // when the dialog opened is sent, so neither step can land on a renumbered nodule)
  async function deleteNodule({ nid, anchor, facts, seen }) {
    const path = `nodules.${nid}._removed`;
    const next = await change(rests.nodule(nid), (v) => api.setOverride(id, path, true, false, anchor, v), seen);
    if (!next) return null;
    toast(`Đã xóa ${facts.summary}. Lời đọc không thay đổi.`, {
      ms: 10000,
      slot: "nodule",
      action: {
        label: "Hoàn tác",
        run: async () => {
          const back = await act(() => api.clearOverride(id, path, anchor));
          if (back?.nodules.some((x) => x.id === nid)) {
            setTab(`n${nid}`);
            lastTabClick.current = Date.now();
          }
        },
      },
    });
    return next;
  }

  // "Kết thúc đọc": close the session; the server then has the AI read the whole dictation once
  async function endDictation() {
    await dictation.current?.stop();
    try {
      const next = await api.report(id);
      if (next?.fields) applyReport(next);
    } catch { /* the polling picks it up */ }
  }

  function openFinalize(r) {
    const errors = r.issues.filter((i) => i.severity === "error");
    setDialog(errors.length ? { kind: "blocked", errors } : { kind: "finalize", seen: r });
  }

  // a report is never signed before the AI has read the dictation: wait for it, or sign without it
  async function startFinalize() {
    if (!dictation.current.idle) await endDictation(); // the whole reading is in the report first
    await saving.current; // a name typed just before the click is part of what is signed
    const current = reportRef.current || report;
    const s = current.slm?.state;
    if (s === "queued" || s === "running") setDialog({ kind: "waitSlm" });
    else openFinalize(current);
  }

  // `base` is the section as it was when its editor opened; what was typed on an older one is not lost.
  // The server makes the text from formatted lines; the text sent with them is for one that cannot.
  const saveSection = (key, { text, lines }, base) => {
    const mineLines = lines ? withMarkers(lines) : plainLines(text);
    const mine = act(async () => {
      try {
        return await saveOnSeen({
          current: () => reportRef.current, reload: () => api.report(id),
          read: rests.section(key), was: ["draft", base], send: (v) => api.editSection(id, key, lines ? { text: sectionText({ lines: mineLines }), lines } : { text }, v),
        });
      } catch (err) {
        if (err.code !== "STALE_EDIT" || err.latest.status !== "draft") throw err;
        const sec = err.latest.report.sections.find((s) => s.key === key);
        const theirs = sectionContent(sec);
        if (!sameContent(theirs, sectionContent({ lines: mineLines }))) {
          setDialog({ kind: "sectionConflict", key, title: sec.title, edit: { text, lines }, theirs, mineLines, theirLines: sec.lines });
        }
        return err.latest;
      }
    });
    saving.current = mine;
    mine.finally(() => { if (saving.current === mine) saving.current = null; });
    return mine;
  };

  async function closeTemplateEditor(choice, body) {
    setDialog(null);
    const tpl = ref.templates.find((t) => t.id === report.template_id);
    try {
      if (choice === "delete") {
        if (!window.confirm(`Xóa mẫu “${tpl.name}”?`)) return;
        // the report moves to another template of its own form: the system's default, else a built-in one of its kind
        const builtin = ref.templates.filter((t) => t.builtin);
        const fallback = radsOf(report).defaultTemplate ?? (builtin.find((t) => t.kind === tpl.kind) ?? builtin[0])?.id;
        await api.updateReport(id, { template_id: fallback });
        await api.deleteTemplate(tpl.id);
      } else if (choice === "new" || choice === "update") {
        const saved = choice === "new" ? await api.createTemplate(body) : await api.updateTemplate(tpl.id, body);
        await api.updateReport(id, { template_id: saved.id });
        toast(`Đã lưu mẫu “${saved.name}”`);
      } else return;
      setRef({ ...ref, templates: await api.templates(report.form_id) });
      applyReport(await api.report(id));
    } catch (err) {
      toast(err.message);
    }
  }

  const tabs = findingTabs(report, ref.defs);
  keyActions.current = {
    section: (i) => { if (tabs[i]) { setTab(tabs[i].id); setPane("assist"); lastTabClick.current = Date.now(); } },
  };
  const currentTab = tabs.some((t) => t.id === tab) ? tab : tabs[0]?.id;
  const assistant = wake.replace(/\s+ơi$/i, ""); // who answers: "Trợ lý"
  const stepNodule = (step) => {
    const target = stepNoduleTab(tabs, currentTab, step);
    if (!target) return step > 0 ? "Không còn nốt tiếp theo" : "Không còn nốt trước";
    setTab(target.id);
    setPane("assist");
    lastTabClick.current = Date.now();
    return `Đã chuyển sang ${target.label}`;
  };
  // Nothing said after the wake word is lost: a note says what was done (with a tone, since the
  // physician is watching the ultrasound) and offers to put the words in the report instead.
  voice.current = ({ name, heard, waiting, waiting_s: waitingS }) => {
    if (readonly) return;
    setFrame((v) => (waiting ? { kind: "waiting", ms: waitingS * 1000, n: (v?.n || 0) + 1 }
      : name ? { kind: "done", ms: 900, n: (v?.n || 0) + 1 } : null));
    const note = (text, action, cue = "ok") => { playCue(cue); toast(text, { ms: 8000, action, slot: "voice" }); };
    const keep = { label: "Đưa vào báo cáo", run: () => act(() => api.addSegment(id, heard)) };
    if (waiting) playCue("waiting"); // the frame says the rest
    else if (!name) note(`Không hiểu lệnh: “${heard}”`, keep, "unknown");
    else if (name === "next_nodule") note(stepNodule(1), keep);
    else if (name === "previous_nodule") note(stepNodule(-1), keep);
    else if (name === "pause_recording") note(`Đã dừng ghi. Nói “${wake}, tiếp tục ghi” để đọc tiếp.`);
    else if (name === "resume_recording") note("Đang ghi tiếp");
    else if (name === "undo") {
      const seg = reportRef.current.transcript.at(-1);
      if (!seg) { note("Chưa có câu nào để bỏ", null, "unknown"); return; }
      change(rests.segment(seg.id), (v) => api.deleteSegment(id, seg.id, v), reportRef.current);
      note(`Đã bỏ câu: “${seg.text}”`, { label: "Khôi phục", run: () => act(() => api.addSegment(id, seg.text)) });
    } else if (name === "preview") {
      // this screen and its microphone close: the note comes back here with the words kept
      const back = () => api.addSegment(id, heard).then(() => navigate(`#/cases/${id}`)).catch((err) => toast(err.message));
      note("Đã mở bản xem trước theo lệnh", { label: "Không phải lệnh", run: back });
      navigate(`#/cases/${id}/preview`);
    } else if (name === "finish") {
      note("Đã mở hộp thoại hoàn tất theo lệnh", keep);
      startFinalize(); // the dialog asks before anything is finalized
    }
  };
  const template = ref.templates.find((t) => t.id === report.template_id);
  const p = report.patient;
  const openItems = report.checklist.filter((i) => !i.done).length; // same count as the reminders list
  const lastSeg = report.transcript[report.transcript.length - 1];
  // whether the AI's reading is in, next to "Hoàn tất" (none once the report is final)
  const aiBadge = readonly ? null : slmBadge(report.slm);
  const caption = partial || lastSeg?.text || "";
  const rads = radsOf(report); // by form_id; reports made before forms existed are TI-RADS

  return (
    <div className="ws wsx" ref={root}>
      {audioSettings.dialog}
      <header className="wx-bar">
        <div className="wx-id">
          <button className="wx-back" onClick={() => navigate("#/cases")} aria-label="Về danh sách ca" title="Danh sách ca">
            <Icon name="back" size={20} />
          </button>
          <div className="wx-who">
            <PidChip pid={p.pid} label={false} />
            <RadsChip report={report} withVersion />
          </div>
        </div>
        <DictationControl dictState={dictState} level={level} engines={engines} readonly={readonly} elapsed={elapsed}
          error={micError} switching={resumeAfterLoad.current} loadingFor={loadingFor} onToggle={toggleMic} onMode={switchMode}
          caption={caption} live={Boolean(partial)} commands={commands} wake={wake}
          onEnd={endDictation} slm={slmState} phase={asrPhase} offline={offline} />
        <div className="wx-actions">
          <AudioSettingsButton onOpen={audioSettings.open} />
          <ThemeToggle />
          <button className="btn ghost wx-history" aria-label="Lịch sử khám" onClick={() => setDialog({ kind: "history" })} title="Các lần khám trước của bệnh nhân">
            <Icon name="history" /><span className="wx-label">Lịch sử</span></button>
          {aiBadge && (
            <span className={`wx-ai ${aiBadge.tone}`} title={aiBadge.title} role="status" aria-live="polite">
              {aiBadge.busy ? <Spinner size={12} /> : <span className="wx-ai-dot" aria-hidden="true" />}{aiBadge.label}
            </span>
          )}
          <button className={`wx-finish ${readonly ? "view" : ""}`} onClick={() => (readonly ? navigate(`#/cases/${id}/preview`) : startFinalize())}>
            {readonly ? "Xem bản in" : "Hoàn tất"}
            {!readonly && openItems > 0 && <span className="wx-finish-n" title="Mục còn thiếu hoặc cần xác nhận">{openItems}</span>}
          </button>
        </div>
      </header>
      {readonly ? (
        <div className="banner">Báo cáo đã hoàn tất{report.printed_at ? " và đã in" : ""}. Nội dung chỉ xem.
          <button className="link" onClick={() => change(rests.all, (v) => api.reopen(id, v))}>Mở lại để chỉnh sửa</button></div>
      ) : <div />}
      <div className="pane-switch" role="group" aria-label="Chọn khung hiển thị">
        <button aria-pressed={pane === "assist"} onClick={() => setPane("assist")}>
          Chấm {rads.name}</button>
        {/* phones only: elsewhere the list is always in view under the sections */}
        <button className="pane-todo" aria-pressed={pane === "todo"} onClick={() => setPane("todo")}>
          Còn thiếu{openItems ? ` (${openItems})` : ""}</button>
        <button aria-pressed={pane === "report"} onClick={() => setPane("report")}>Báo cáo</button>
      </div>
      <div className={`wx-main show-${pane}`} ref={mainRef} style={{ "--left": `${leftPct}%` }}>
        <section className="wx-assist" aria-label={`Chấm ${rads.name}`}>
          <FindingsPanel report={report} defs={ref.defs} templates={ref.templates} tab={currentTab} readonly={readonly} h={h}
            onTab={(t) => { setTab(t); lastTabClick.current = Date.now(); }} onFocus={focusField}
            reminders={<RemindersPanel checklist={report.checklist} readonly={readonly} onFocus={focusField}
              onConfirm={(kind) => change(rests[kind], (v) => api.confirm(id, kind, v))} />} />
        </section>
        <div className="col-splitter" role="separator" aria-orientation="vertical" tabIndex={0}
          aria-valuenow={Math.round(leftPct)} aria-valuemin={38} aria-valuemax={70}
          aria-label="Kéo để đổi độ rộng" title="Kéo để đổi độ rộng, bấm đúp để đặt lại"
          onPointerDown={startColumnDrag} onKeyDown={nudgeColumns} onDoubleClick={() => saveLeft(60)} />
        <section className="wx-doc" aria-label="Báo cáo">
          <ReportPanel report={report} templates={ref.templates} readonly={readonly} onFieldClick={focusField}
              onTemplateChange={(tid) => change(rests.template, (v) => api.updateReport(id, { template_id: tid }, v))}
              onTemplateEdit={templatesEditable(report) ? () => setDialog({ kind: "template" }) : null}
              onSaveSection={saveSection}
              onRestoreSection={(sec) => setDialog({ kind: "restoreSection", seen: report, key: sec.key, title: sec.title })}
              onSign={(k, name) => change(rests.signatory(k), (v) => api.updateReport(id, { [k]: name }, v))}
              editField={(path, close) => (
                <FieldEditor path={path} report={report} defs={ref.defs} readonly={readonly} h={h}
                  onClose={close} onShow={focusField} />
              )} />
        </section>
      </div>
      {dialog?.kind === "finalize" && (
        <FinalizeDialog report={report} onClose={async (v) => {
          setDialog(null);
          // signs the version that was on the screen when this dialog opened, or nothing
          if (v === "ok" && await change(rests.all, (ver) => api.finalize(id, ver), dialog.seen)) navigate(`#/cases/${id}/preview`);
        }} />
      )}
      {dialog?.kind === "sectionConflict" && (
        <SectionConflictDialog title={dialog.title} mine={dialog.mineLines} theirs={dialog.theirLines} onClose={(v) => {
          setDialog(null);
          if (v === "ok") saveSection(dialog.key, dialog.edit, dialog.theirs);
        }} />
      )}
      {dialog?.kind === "restoreSection" && (
        <RestoreSectionDialog title={dialog.title} onClose={(v) => {
          setDialog(null);
          // drops the edit that was on the screen when the dialog opened, never a later one
          if (v === "ok") change(rests.section(dialog.key), (ver) => api.restoreSection(id, dialog.key, ver), dialog.seen);
        }} />
      )}
      {dialog?.kind === "waitSlm" && (
        <WaitSlmDialog report={report} onClose={(v) => {
          if (v === "skip") openFinalize(reportRef.current || report);
          else setDialog(null);
        }} />
      )}
      {dialog?.kind === "removeNodule" && (
        <DeleteNoduleDialog facts={dialog.facts} onClose={(v) => {
          setDialog(null);
          if (v === "ok") deleteNodule(dialog);
        }} />
      )}
      {dialog?.kind === "blocked" && (
        <BlockedDialog errors={dialog.errors} onClose={() => { setDialog(null); focusField(dialog.errors[0]?.field); }} />
      )}
      {dialog?.kind === "template" && (
        <TemplateEditor template={template} defs={ref.defs} onClose={closeTemplateEditor} />
      )}
      {dialog?.kind === "history" && <PatientHistory patient={report.patient} currentId={report.id} onClose={() => setDialog(null)} />}
      {(frame || dictState === "muted") && (
        <div key={frame ? `${frame.kind}${frame.n}` : "muted"} className={`wake-frame ${frame?.kind || "muted"}`} role="status"
          style={frame?.kind === "waiting" ? { "--wait": `${frame.ms}ms` } : undefined}>
          <span className="wake-tag">{frame?.kind === "waiting" ? `${assistant} đang nghe lệnh…` : frame ? `${assistant} đã nhận lệnh`
            : `Đã dừng ghi · nói “${wake}, tiếp tục ghi”`}</span>
        </div>
      )}
      {switchNote && (
        <div className="toast toast-action" role="status">
          <span>Đã tự đổi sang mẫu “{ref.templates.find((t) => t.id === switchNote.to_template_id)?.name}” vì phát hiện nhân.</span>
          <button className="toast-btn" onClick={() => act(() => api.updateReport(id, { template_id: switchNote.from_template_id }))}>Hoàn tác</button>
          <button className="toast-x" aria-label="Đóng" onClick={() => setSwitchNote(null)}><Icon name="close" size={14} /></button>
        </div>
      )}
    </div>
  );
}
