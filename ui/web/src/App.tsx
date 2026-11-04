import { useState, useEffect } from "react";
import {
  Activity,
  Stethoscope,
  Settings2,
  Plus,
  ClipboardList,
  FolderCheck,
  X,
  ArrowLeft,
  RefreshCw,
  PanelLeftClose,
  PanelLeftOpen,
  Moon,
  Sun,
  Monitor,
} from "lucide-react";
import { useWorkspace } from "./useWorkspace";
import Workspace from "./Workspace";
import Archive from "./Archive";
import Field from "./Field";
import Modal from "./Modal";
import { useEdits } from "./edits";
import { DEFAULT_CLINICAL_IDENTITY } from "./constants";

export default function App() {
  const { config, state, busy, error, send, create, reload } = useWorkspace();
  const edits = useEdits();
  const switchPage = async (target: string) => {
    if (await edits.flush()) {
      setPage(target);
    }
  };
  const [page, setPage] = useState("workspace");
  const [tools, setTools] = useState(false);
  const [sidebarCollapsed, setSidebarCollapsed] = useState(() => {
    try {
      const saved = localStorage.getItem("v2t_sidebar_collapsed");
      if (saved !== null) return saved === "true";
      return window.innerWidth < 1200;
    } catch {
      return false;
    }
  });
  const toggleSidebar = () => {
    setSidebarCollapsed((prev) => {
      const next = !prev;
      try {
        localStorage.setItem("v2t_sidebar_collapsed", String(next));
      } catch {}
      return next;
    });
  };
  const [theme, setTheme] = useState<"light" | "dark">(() => {
    try {
      const saved = localStorage.getItem("v2t_theme");
      if (saved === "dark" || saved === "light") return saved;
      return "light";
    } catch {
      return "light";
    }
  });
  const toggleTheme = () => {
    setTheme((prev) => {
      const next = prev === "dark" ? "light" : "dark";
      try {
        localStorage.setItem("v2t_theme", next);
      } catch {}
      return next;
    });
  };
  const [pacsMode, setPacsMode] = useState<boolean>(() => {
    try {
      return localStorage.getItem("v2t_pacs_mode") === "true";
    } catch {
      return false;
    }
  });
  const togglePacsMode = () => {
    setPacsMode((prev) => {
      const next = !prev;
      try {
        localStorage.setItem("v2t_pacs_mode", String(next));
      } catch {}
      if (next) {
        setSidebarCollapsed(true);
      }
      return next;
    });
  };
  const [scenario, setScenario] = useState("A");
  const [benchmark, setBenchmark] = useState("");
  const [confirmNew, setConfirmNew] = useState(false);
  const [sampleSearch, setSampleSearch] = useState("");
  if (!state || !config)
    return (
      <main className="startup">
        <Activity size={36} />
        <h1>Voice2TI-RADS</h1>
        <p>{error || "Đang mở không gian thăm khám…"}</p>
        {error && (
          <button className="primary" onClick={() => void reload()}>
            <RefreshCw size={18} /> Kết nối lại
          </button>
        )}
      </main>
    );
  const saved = state.saved_revision === state.revision;
  const status = saved
    ? "Đã lưu báo cáo"
    : {
        idle: "Sẵn sàng",
        recording: "Đang ghi nhận",
        paused: "Tạm dừng",
        stopped: "Đang soạn nháp",
        finished: "Đang soạn nháp",
        error: "Cần xử lý lỗi",
      }[state.status];
  return (
    <div className="app-shell" data-theme={theme} data-pacs-mode={pacsMode ? "true" : undefined}>
      <a className="skip-link" href="#main">
        Đến nội dung chính
      </a>
      <header className="topbar">
        <div className="brand">
          <span className="brand-mark">
            <Activity size={20} />
          </span>
          <div>
            <strong>Voice2TI-RADS</strong>
            <span>KHÔNG GIAN SIÊU ÂM</span>
          </div>
        </div>
        <div className="topbar-right">
          <button
            type="button"
            className={`topbar-pacs-btn ${pacsMode ? "active" : ""}`}
            onClick={togglePacsMode}
            title={pacsMode ? "Tắt chế độ màn hình PACS (về giao diện đầy đủ)" : "Bật chế độ màn hình song song PACS (dải dọc 420px)"}
          >
            <Monitor size={17} />
            <span>{pacsMode ? "PACS Sidecar: BẬT" : "Chế độ PACS"}</span>
          </button>
          <button
            type="button"
            className="icon-button theme-toggle-btn"
            onClick={toggleTheme}
            title={theme === "dark" ? "Chuyển sang giao diện Sáng" : "Chế độ Phòng tối Y tế (Dark Mode)"}
            aria-label="Đổi giao diện sáng/tối"
          >
            {theme === "dark" ? <Sun size={20} /> : <Moon size={20} />}
          </button>
          <span className="room">{DEFAULT_CLINICAL_IDENTITY.room}</span>
          <div className="doctor">
            <span className="avatar">
              <Stethoscope size={20} />
            </span>
            <span>{DEFAULT_CLINICAL_IDENTITY.physician}</span>
          </div>
          {sidebarCollapsed && (
            <button
              className="icon-button"
              aria-label="Công cụ trình diễn"
              aria-expanded={tools}
              onClick={() => setTools(!tools)}
              title="Công cụ trình diễn"
            >
              <Settings2 size={21} />
            </button>
          )}
        </div>
      </header>
      <div className="app-body">
        <aside
          className={`app-sidebar ${sidebarCollapsed ? "collapsed" : "expanded"}`}
          aria-label="Thanh điều hướng"
        >
          <div className="sidebar-header">
            {!sidebarCollapsed && <span className="sidebar-title">ĐIỀU HƯỚNG</span>}
            <button
              className="sidebar-toggle-btn"
              onClick={toggleSidebar}
              aria-label={sidebarCollapsed ? "Mở rộng thanh điều hướng" : "Thu gọn thanh điều hướng"}
              title={sidebarCollapsed ? "Mở rộng thanh điều hướng" : "Thu gọn thanh điều hướng"}
            >
              {sidebarCollapsed ? <PanelLeftOpen size={19} /> : <PanelLeftClose size={19} />}
            </button>
          </div>
          <nav className="sidebar-nav">
            <button
              className={`sidebar-nav-item ${page === "workspace" ? "active" : ""}`}
              aria-current={page === "workspace" ? "page" : undefined}
              onClick={() => void switchPage("workspace")}
              title="Đang thăm khám (Siêu âm tuyến giáp)"
            >
              <ClipboardList size={20} />
              {!sidebarCollapsed && <span className="nav-label">Đang thăm khám</span>}
            </button>
            <button
              className={`sidebar-nav-item ${page === "archive" ? "active" : ""}`}
              aria-current={page === "archive" ? "page" : undefined}
              onClick={() => void switchPage("archive")}
              title="Lưu trữ"
            >
              <FolderCheck size={20} />
              {!sidebarCollapsed && <span className="nav-label">Lưu trữ</span>}
            </button>
          </nav>
          <div className="sidebar-footer">
            <button
              className="sidebar-nav-item subtle"
              onClick={() => setTools(true)}
              title="Công cụ trình diễn & kịch bản"
              aria-label="Công cụ trình diễn"
            >
              <Settings2 size={19} />
              {!sidebarCollapsed && <span className="nav-label">Công cụ trình diễn</span>}
            </button>
          </div>
        </aside>
        <main id="main" className="main-shell">
          {error && (
            <div className="alert error global-error" role="alert">
              <span>{error}</span>
              <button onClick={() => void reload()}>
                <RefreshCw size={16} /> Kết nối lại
              </button>
            </div>
          )}
          <div hidden={page !== "workspace"}>
            <div className="page-heading">
              <div>
                <span className="eyebrow">PHIÊN THĂM KHÁM</span>
                <h1>Siêu âm tuyến giáp</h1>
              </div>
              <div className="action-row">
                <button disabled={busy} onClick={() => setConfirmNew(true)}>
                  <Plus size={18} /> Phiên mới
                </button>
              </div>
            </div>
            <section className="patient-strip" aria-label="Thông tin bệnh nhân">
              <div className="patient-main">
                <span className="patient-avatar">TM</span>
                <div>
                  <strong>{DEFAULT_CLINICAL_IDENTITY.patient}</strong>
                  <span>
                    {DEFAULT_CLINICAL_IDENTITY.patientAge} tuổi <i /> {DEFAULT_CLINICAL_IDENTITY.patientGender}
                  </span>
                </div>
              </div>
              <div className="pid-field">
                <Field
                  key={state.session_id}
                  label="Mã bệnh nhân · PID"
                  value={state.pid}
                  placeholder="Nhập mã PID"
                  save={async (value) =>
                    !!(await send({ kind: "identity", value }))
                  }
                />
              </div>
              <div className="case-meta">
                <span>Mã ca thăm khám</span>
                <strong>{state.case_id}</strong>
              </div>
              <div className="session-status">
                <span
                  className={`pill ${saved ? "success-pill" : state.status === "error" ? "error-pill" : "blue-pill"}`}
                >
                  <span className="dot" />
                  {status}
                </span>
              </div>
            </section>
            <Workspace
              key={state.session_id}
              state={state}
              config={config}
              send={send}
              busy={busy}
              pacsMode={pacsMode}
            />
          </div>
          {page === "archive" && (
            <>
              <button
                className="back-button"
                onClick={() => void switchPage("workspace")}
              >
                <ArrowLeft size={17} /> Trở lại thăm khám
              </button>
              <Archive />
            </>
          )}
        </main>
      </div>
      {tools && (
        <Modal label="tools-title" close={() => setTools(false)} drawer>
          <aside className="tools-drawer" onClick={(e) => e.stopPropagation()}>
            <div className="section-heading">
              <h2 id="tools-title">Công cụ trình diễn</h2>
              <button
                className="icon-button"
                aria-label="Đóng công cụ"
                onClick={() => setTools(false)}
              >
                <X size={20} />
              </button>
            </div>
            <label>
              Kịch bản kiểm thử
              <select
                value={scenario}
                onChange={(e) => setScenario(e.target.value)}
              >
                {Object.entries(config.scenarios).map(([id, text]) => (
                  <option key={id} value={id}>
                    {text}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Tìm mẫu benchmark
              <input
                value={sampleSearch}
                onChange={(e) => setSampleSearch(e.target.value)}
                placeholder="Mã mẫu hoặc nhóm…"
              />
            </label>
            <label>
              Mẫu lời đọc
              <select
                value={benchmark}
                onChange={(e) => setBenchmark(e.target.value)}
              >
                <option value="">Mẫu trình diễn N1 / N2</option>
                {config.benchmarks
                  .filter((c) =>
                    `${c.id} ${c.category}`
                      .toLowerCase()
                      .includes(sampleSearch.toLowerCase()),
                  )
                  .map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.id} · {c.category}
                    </option>
                  ))}
              </select>
            </label>
            <p className="muted">
              A: bình thường · B: thiếu dữ kiện · C: lỗi/thử lại · D: kết quả
              đến muộn · E: từng đoạn.
            </p>
            <button
              className="primary"
              disabled={busy}
              onClick={() => {
                setTools(false);
                setConfirmNew(true);
              }}
            >
              <Plus size={18} /> Áp dụng vào phiên mới
            </button>
            <div className="tool-current">
              Đang dùng: {config.scenarios[state.scenario]}
              <br />
              {state.benchmark_id || "Mẫu trình diễn N1 / N2"}
            </div>
          </aside>
        </Modal>
      )}
      {confirmNew && (
        <Modal label="new-title" close={() => setConfirmNew(false)}>
          <section className="dialog panel">
            <h2 id="new-title">Bắt đầu phiên thăm khám mới?</h2>
            <p>
              Bản nháp hiện tại sẽ được thay bằng phiên mới. Báo cáo đã hoàn
              thành vẫn được giữ trong kho.
            </p>
            <div className="action-row">
              <button onClick={() => setConfirmNew(false)}>
                Giữ phiên hiện tại
              </button>
              <button
                className="primary"
                disabled={busy}
                onClick={() => {
                  void create(scenario, benchmark || null).then(() => {
                    setConfirmNew(false);
                    setPage("workspace");
                  });
                }}
              >
                Tạo phiên mới
              </button>
            </div>
          </section>
        </Modal>
      )}
    </div>
  );
}
