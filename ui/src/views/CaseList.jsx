// Case list: find a case by PID, copy the PID, see order date/name and where each case stands.
import { useEffect, useMemo, useRef, useState } from "react";
import { api } from "../api.js";
import { navigate } from "../App.jsx";
import { Icon, Logo, ThemeToggle, Wordmark } from "../components/common.jsx";
import { enrollmentSkipped, onProfileChange, ownProfileId, skipEnrollment, syncProfile, voiceConsented } from "../audio/voiceProfile.js";
import { AudioSettingsButton, useAudioSettings } from "../components/AudioSettings.jsx";
import Dropdown from "../components/Dropdown.jsx";
import NewCaseDialog from "../components/NewCaseDialog.jsx";
import PatientHistory from "../components/PatientHistory.jsx";
import LoadFailed from "../components/LoadFailed.jsx";
import PidChip from "../components/PidChip.jsx";
import RadsChip from "../components/RadsChip.jsx";
import UserMenu from "../components/UserMenu.jsx";
import { useSession } from "../auth.js";
import {
  ALL_SYSTEMS, listedRows, searchesAllSystems, shownSystem, statusCounts, systemChoices, systemOptions, systemPrefKey,
} from "../caselist.js";
import { readPref, writePref } from "../prefs.js";
import { liveSystems } from "../rads/index.js";
import { recentKey, recentSystems } from "../rads/pick.js";
import { fmtDate, workflowStatus } from "../util.js";

const FILTERS = [["all", "Tất cả"], ["draft", "Đang soạn"], ["ready", "Chờ in"], ["printed", "Đã in"]];
const statusOf = (r) => workflowStatus(r).cls;

export default function CaseList() {
  const [data, setData] = useState(null);
  const [failed, setFailed] = useState(null);
  const [attempt, setAttempt] = useState(0);
  const [query, setQuery] = useState("");
  const [filter, setFilter] = useState("all");
  // the RADS system shown: remembered per account, offered only when the server runs several
  const { user } = useSession();
  const prefKey = systemPrefKey(user?.username);
  // live systems from GET /forms (null until it answers), shared with the new-case dialog
  const [systems, setSystems] = useState(null);
  const choices = useMemo(() => systemChoices(systems), [systems]);
  const systemList = useMemo(() => systemOptions(choices, data?.reports ?? [], recentSystems(readPref(recentKey(user?.username)))),
    [choices, data, user]);
  // the system clicked on this visit; until then the remembered one
  const [picked, setPicked] = useState(null);
  const system = picked ?? shownSystem(readPref(prefKey), systems);
  const allSystems = searchesAllSystems(query);
  const [history, setHistory] = useState(null);
  const [creating, setCreating] = useState(false);
  const searchRef = useRef(null);

  useEffect(() => {
    setFailed(null);
    Promise.all([api.reports(), api.templates()])
      .then(([reports, templates]) => setData({ reports, templates }))
      .catch(setFailed);
  }, [attempt]);

  useEffect(() => {
    api.forms().catch(() => null).then((forms) => setSystems(liveSystems(forms)));
  }, []);

  const chooseSystem = (id) => {
    setPicked(id);
    writePref(prefKey, id === ALL_SYSTEMS ? "" : id);
  };

  // "/" jumps to the search box from anywhere on the page
  useEffect(() => {
    const onKey = (e) => {
      if (e.key === "/" && !/^(INPUT|TEXTAREA|SELECT)$/.test(document.activeElement?.tagName)) {
        e.preventDefault();
        searchRef.current?.focus();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const counts = useMemo(() => statusCounts(data?.reports ?? [], system, statusOf), [data, system]);

  // studies per patient, to offer "Lịch sử" only when there is something to show
  const visits = useMemo(() => {
    const m = {};
    for (const r of data?.reports ?? []) m[r.patient.id] = (m[r.patient.id] ?? 0) + 1;
    return m;
  }, [data]);

  const groups = useMemo(() => {
    if (!data) return [];
    const rows = listedRows(data.reports, { system, status: filter, query }, statusOf)
      .sort((a, b) => String(b.order.ordered_at).localeCompare(String(a.order.ordered_at)));
    const today = new Date().toDateString();
    const isToday = (r) => new Date(r.order.ordered_at).toDateString() === today;
    return [["Hôm nay", rows.filter(isToday)], ["Trước đó", rows.filter((r) => !isToday(r))]]
      .filter(([, list]) => list.length);
  }, [data, query, filter, system]);

  const audioSettings = useAudioSettings();
  // one-time, non-blocking reminder to read the enrollment script; never shown inside a case
  // only for a physician who agreed to voice profiles and has none yet; unknown until the backend answers
  const [remindEnroll, setRemindEnroll] = useState(false);
  useEffect(() => {
    const off = onProfileChange(() => setRemindEnroll(voiceConsented() && !ownProfileId() && !enrollmentSkipped()));
    syncProfile();
    return off;
  }, []);
  const shown = groups.reduce((n, [, list]) => n + list.length, 0);
  const open = (r) => navigate(`#/cases/${r.id}`);
  const onSearchKey = (e) => {
    if (e.key === "Enter" && groups[0]?.[1][0]) open(groups[0][1][0]);
    if (e.key === "Escape") setQuery("");
  };

  return (
    <div className="page cl">
      {audioSettings.dialog}
      <nav className="topnav">
        <a className="brand" href="#/">
          <Logo />
          <Wordmark />
        </a>
        <span className="spacer" />
        <AudioSettingsButton onOpen={audioSettings.open} />
        <ThemeToggle />
        <UserMenu />
        <button className="cl-new" onClick={() => setCreating(true)} disabled={!data}>+ Tạo ca mới</button>
      </nav>

      <div className="cl-head">
        <h1>Danh sách ca</h1>
      </div>

      {remindEnroll && (
        <div className="enr-banner" role="status">
          <span>Đọc mẫu khoảng 60 giây để hệ thống quen giọng của bạn. Không đọc thì hệ thống vẫn chạy như bình thường.</span>
          <button type="button" className="btn sm" onClick={() => audioSettings.open(true)}>Đọc mẫu</button>
          <button type="button" className="btn ghost sm" onClick={skipEnrollment}>Bỏ qua</button>
        </div>
      )}

      <div className={`cl-toolbar${choices.length > 0 ? " with-systems" : ""}`}>
        <label className="cl-search">
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"
            strokeLinecap="round" aria-hidden="true"><circle cx="11" cy="11" r="7" /><path d="m20 20-3.5-3.5" /></svg>
          <input ref={searchRef} type="search" placeholder="Tìm theo PID" aria-label="Tìm theo PID" inputMode="numeric"
            value={query} onChange={(e) => setQuery(e.target.value)} onKeyDown={onSearchKey} />        </label>
        {choices.length > 0 && (
          // a PID search looks in every system, so the box says so and waits
          <div className="cl-systems" title={allSystems ? "Đang tìm PID trên tất cả hệ" : undefined}>
            <Dropdown label="Lọc theo hệ RADS" value={allSystems ? ALL_SYSTEMS : system} options={systemList}
              disabled={allSystems} onChange={chooseSystem} />
          </div>
        )}
        <div className="cl-tabs" role="group" aria-label="Lọc theo trạng thái">
          {FILTERS.map(([v, l]) => (
            <button key={v} aria-pressed={filter === v} onClick={() => setFilter(v)}>
              {l}<span className="cl-count">{counts[v]}</span>
            </button>
          ))}
        </div>
      </div>

      {failed && <LoadFailed error={failed} onRetry={() => setAttempt((n) => n + 1)} />}
      {!data && !failed && <div className="cl-empty" role="status">Đang tải danh sách…</div>}
      {data && !shown && (
        <div className="cl-empty">
          {data.reports.length ? "Không có ca phù hợp." : "Chưa có ca nào. Bấm “Tạo ca mới” để bắt đầu."}
          {(query || filter !== "all") && (
            <button className="link" onClick={() => { setQuery(""); setFilter("all"); }}>Xóa bộ lọc</button>
          )}
          {!query && system !== ALL_SYSTEMS && (
            <button className="link" onClick={() => chooseSystem(ALL_SYSTEMS)}>Xem tất cả hệ</button>
          )}
        </div>
      )}

      {shown > 0 && (
        <div className="cl-cols" aria-hidden="true">
          <span className="cl-cols-main"><span>PID</span><span>Ngày chỉ định</span><span>Hệ · Tên chỉ định</span><span>Trạng thái</span></span>
          <span className="cl-cols-side">Lịch sử khám</span>
        </div>
      )}
      {groups.map(([title, list]) => (
        <section key={title} className="cl-group">
          <h2>{title} <span>{list.length} ca</span></h2>
          <ul className="cl-list">
            {list.map((r) => (
              <CaseRow key={r.id} r={r} visits={visits[r.patient.id] ?? 1}
                onOpen={() => open(r)} onHistory={() => setHistory(r)} />
            ))}
          </ul>
        </section>
      ))}

      {history && <PatientHistory patient={history.patient} currentId={history.id} onClose={() => setHistory(null)} />}
      {creating && (
        <NewCaseDialog templates={data.templates} systems={systems} initialRads={system === ALL_SYSTEMS ? null : system}
          onDone={() => setCreating(false)} />
      )}
    </div>
  );
}

/** One case: PID (copyable), order date, order name, where it stands. */
function CaseRow({ r, visits, onOpen, onHistory }) {
  const p = r.patient;
  const st = workflowStatus(r);
  const others = visits - 1;
  const ordered = new Date(r.order.ordered_at);
  const hm = `${String(ordered.getHours()).padStart(2, "0")}:${String(ordered.getMinutes()).padStart(2, "0")}`;
  return (
    <li className={`cl-row s-${st.cls}`}>
      {/* the open button's ::after covers the whole card, so a click anywhere opens the case;
          the PID chip and history link sit above it and keep their own action */}
      <button className="cl-open" onClick={onOpen}><span className="sr-only">Mở ca PID {p.pid}</span></button>
      <div className="cl-main">
        <span className="cl-who"><PidChip pid={p.pid} label={false} /></span>
        <span className="cl-date"><b>{fmtDate(r.order.ordered_at)}</b> <span>{hm}</span></span>
        <span className="cl-order" title={r.order.order_name}>
          <RadsChip report={r} /><span className="cl-order-name">{r.order.order_name}</span></span>
        <span className="cl-when"><span className={`cl-status ${st.cls}`}>{st.label}</span></span>
      </div>
      <span className="cl-side">
        {others > 0 ? (
          <button className="cl-hist" onClick={onHistory} title="Các lần khám khác của bệnh nhân">
            <Icon name="history" size={15} />{others} lần khác
          </button>
        ) : <span className="cl-hist-none">Chưa có</span>}
      </span>
    </li>
  );
}
