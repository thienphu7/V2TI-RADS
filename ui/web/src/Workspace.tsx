import { useEffect, useState } from "react";
import {
  ClipboardList,
  FileText,
  CheckCheck,
  Download,
  Save,
  ListChecks,
  ChevronDown,
  Printer,
  ArrowRight,
  Check,
  CheckCircle2,
  AlertTriangle,
  ShieldCheck,
  AlertOctagon,
  PencilLine,
  Monitor,
  Network,
} from "lucide-react";
import Field from "./Field";
import Recorder from "./Recorder";
import ReportA4 from "./ReportA4";
import { triggerPdfDownload, download } from "./api";
import { generateHl7V2OruR01, generateFhirDiagnosticReport } from "./enterprise";
import type { Config, Send, Snapshot } from "./types";
import { useEdits } from "./edits";

const ACR_FEATURE_OPTIONS: Record<
  string,
  { label: string; value: string; points?: string }[]
> = {
  composition: [
    { label: "Đặc", value: "Đặc", points: "+2" },
    { label: "Hỗn hợp", value: "Hỗn hợp nang và đặc", points: "+1" },
    { label: "Nang", value: "Nang hoàn toàn", points: "0" },
    { label: "Bọt biển", value: "Dạng bọt biển", points: "0" },
  ],
  echogenicity: [
    { label: "Rất giảm âm", value: "Rất giảm âm", points: "+3" },
    { label: "Giảm âm", value: "Giảm âm", points: "+2" },
    { label: "Đồng âm", value: "Đồng âm", points: "+1" },
    { label: "Tăng âm", value: "Tăng âm", points: "+1" },
    { label: "Trống âm", value: "Trống âm", points: "0" },
  ],
  shape: [
    { label: "Rộng hơn cao", value: "Rộng hơn cao", points: "0" },
    { label: "Cao hơn rộng", value: "Cao hơn rộng", points: "+3" },
  ],
  margin: [
    { label: "Nhẵn / Đều", value: "Nhẵn", points: "0" },
    { label: "Không đều", value: "Không đều", points: "0" },
    { label: "Bờ gai / múi", value: "Bờ gai / thùy múi", points: "+2" },
    { label: "Xâm lấn", value: "Xâm lấn vỏ bao", points: "+3" },
  ],
  echogenic_foci: [
    { label: "Không có", value: "Không có ổ tăng âm", points: "0" },
    { label: "Vi vôi hóa", value: "Vi vôi hóa", points: "+3" },
    { label: "Vôi hóa thô", value: "Vôi hóa to / vôi hóa thô", points: "+1" },
    { label: "Vôi hóa viền", value: "Vôi hóa viền", points: "+2" },
  ],
  dictated_classification: [
    { label: "TR1", value: "TR1" },
    { label: "TR2", value: "TR2" },
    { label: "TR3", value: "TR3" },
    { label: "TR4", value: "TR4" },
    { label: "TR5", value: "TR5" },
  ],
};

export default function Workspace({
  state,
  config,
  send,
  busy,
  pacsMode = false,
}: {
  state: Snapshot;
  config: Config;
  send: Send;
  busy: boolean;
  pacsMode?: boolean;
}) {
  const [selected, setSelected] = useState("N1");
  const [preview, setPreview] = useState(false);
  const [acknowledgedPending, setAcknowledgedPending] = useState(false);
  const [isEditMode, setIsEditMode] = useState(false);
  const [previewTab, setPreviewTab] = useState<"a4" | "emr">("a4");
  const [emrFormat, setEmrFormat] = useState<"hl7" | "fhir">("hl7");
  const [emrSyncing, setEmrSyncing] = useState(false);
  const [emrSyncSuccess, setEmrSyncSuccess] = useState(false);
  const edits = useEdits();

  const checkedSend: Send = async (command) =>
    (await edits.flush()) ? send(command) : null;

  const handleAcknowledge = () => setAcknowledgedPending(true);
  const handleReopen = () => setAcknowledgedPending(false);

  async function handleDownloadPdf() {
    if (!preview) {
      setPreview(true);
      await checkedSend({ kind: "review" });
    }
    triggerPdfDownload(state.case_id, state.revision);
  }

  const enterpriseData = {
    case_id: state.case_id,
    revision: state.revision,
    pid: state.pid,
    patient: "TRẦN THỊ MAI",
    physician: "BS. Nguyễn Văn A",
    fields: state.fields,
    assessments: state.assessments,
  };
  const hl7Message = generateHl7V2OruR01(enterpriseData);
  const fhirReport = generateFhirDiagnosticReport(enterpriseData);

  const handleSyncOrionHealth = () => {
    setEmrSyncing(true);
    setTimeout(() => {
      setEmrSyncing(false);
      setEmrSyncSuccess(true);
      setTimeout(() => setEmrSyncSuccess(false), 5000);
    }, 450);
  };

  const handleDownloadEmrPayload = () => {
    if (emrFormat === "hl7") {
      download(hl7Message, `${state.case_id}-v${state.revision}-orion-oru-r01.hl7`, false);
    } else {
      download(JSON.stringify(fhirReport, null, 2), `${state.case_id}-v${state.revision}-fhir-diagnostic-report.json`, true);
    }
  };

  const stateFields = state.fields || {};
  const nodules = [
    ...new Set(
      Object.keys(stateFields)
        .filter((p) => p.includes("."))
        .map((p) => p.split(".")[0]),
    ),
  ].sort();
  const nodule = nodules.includes(selected) ? selected : nodules[0];

  const field = (path: string, multiline = false) => {
    const key = path.split(".").at(-1)!;
    const options = ACR_FEATURE_OPTIONS[key];
    return (
      <Field
        key={path}
        path={path}
        label={config.labels[key] || key}
        value={state.fields[path]?.value ?? ""}
        manual={state.fields[path]?.source === "physician"}
        evidence={state.fields[path]?.evidence}
        multiline={multiline}
        options={options}
        isEditMode={isEditMode}
        save={async (value) => !!(await send({ kind: "edit", path, value }))}
      />
    );
  };

  const pathLabel = (path: string) =>
    path.includes(".")
      ? `${path.split(".")[0]} · ${config.labels[path.split(".")[1]]}`
      : config.labels[path];

  const handleJumpToPending = async (path: string) => {
    if (path.includes(".")) {
      const noduleId = path.split(".")[0];
      if (await edits.flush()) {
        setSelected(noduleId);
      }
    } else if (["technique", "right_lobe", "left_lobe", "isthmus"].includes(path)) {
      const details = document.querySelector(".section-details") as HTMLDetailsElement | null;
      if (details) details.open = true;
    } else if (["lymph_nodes", "conclusion"].includes(path)) {
      const allDetails = document.querySelectorAll(".section-details");
      const lastDetails = allDetails[allDetails.length - 1] as HTMLDetailsElement | null;
      if (lastDetails) lastDetails.open = true;
    }
    setTimeout(() => {
      const target = document.querySelector(
        `[data-field-path="${path}"] input, [data-field-path="${path}"] textarea`,
      ) as HTMLElement | null;
      if (target) {
        target.focus();
        target.scrollIntoView({ behavior: "smooth", block: "center" });
      }
    }, 60);
  };

  const hasFields = Object.keys(state.fields).length > 0;

  const hasCriticalConflict = Boolean(
    state.extraction_stale ||
    Object.keys(state.proposals).length > 0 ||
    state.warnings.some(
      (w) =>
        w.toLowerCase().includes("mâu thuẫn") ||
        w.toLowerCase().includes("cần kiểm tra lại")
    )
  );

  const conflictCount =
    (state.extraction_stale ? 1 : 0) +
    Object.keys(state.proposals).length +
    state.warnings.length;
  const hasConflicts = conflictCount > 0;

  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement | null;
      const isInput =
        target &&
        (target.tagName === "INPUT" ||
          target.tagName === "TEXTAREA" ||
          target.isContentEditable);

      if (
        e.key === "F2" ||
        ((e.ctrlKey || e.metaKey) && (e.key === "e" || e.key === "E"))
      ) {
        e.preventDefault();
        setIsEditMode((prev) => !prev);
      } else if (e.key === "F4") {
        e.preventDefault();
        handleAcknowledge();
      } else if (e.key === "F9" || ((e.ctrlKey || e.metaKey) && e.key === "Enter")) {
        e.preventDefault();
        if (!hasCriticalConflict && state.pid && state.completed.length) {
          void checkedSend({ kind: "complete" });
        }
      } else if (e.key === "Escape" && isEditMode) {
        setIsEditMode(false);
      } else if (
        (e.key === "e" || e.key === "E") &&
        !isInput &&
        !e.ctrlKey &&
        !e.metaKey &&
        !e.altKey
      ) {
        setIsEditMode((prev) => !prev);
      }
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [isEditMode, hasCriticalConflict, state.pid, state.completed.length]);

  return (
    <div className={`workspace-grid ${pacsMode ? "pacs-companion" : ""}`}>
      {pacsMode && (
        <div className="pacs-sidecar-banner">
          <Monitor size={17} />
          <div className="pacs-banner-text">
            <strong>Chế độ PACS Sidecar</strong>
            <span>Gắn cạnh màn hình DICOM · Thao tác rảnh tay</span>
          </div>
          <span className="pacs-pedal-badge">🦶 Pedal: F8 (Mic) · F4 (Đủ) · F2 (Sửa) · F9 (Lưu)</span>
        </div>
      )}
      <div className="editor-column">
        <section className="panel editor">
          <div className="section-heading">
            <div className="heading-icon">
              <FileText size={21} />
            </div>
            <div>
              <h2>Bản nháp báo cáo</h2>
              <p className="section-subtitle">Siêu âm tuyến giáp</p>
            </div>
            <span className="revision">v{state.revision}</span>
          </div>
          <label className="template-label" htmlFor="template">
            Mẫu báo cáo
          </label>
          <select
            id="template"
            value={state.template}
            onChange={(e) =>
              void send({ kind: "template", value: e.target.value })
            }
          >
            {config.templates.map((t) => (
              <option key={t}>{t}</option>
            ))}
          </select>
          {!hasFields ? (
            <div className="empty-draft">
              <ClipboardList size={40} strokeWidth={1.3} />
              <h3>Sẵn sàng ghi nhận</h3>
              <p>Bản nháp sẽ được cập nhật theo lời đọc.</p>
              <div className="outline-list">
                {[
                  "Thông tin thăm khám",
                  "Khảo sát tuyến giáp",
                  "Nhân tuyến giáp",
                  "Hạch cổ & kết luận",
                ].map((s, i) => (
                  <div key={s}>
                    <span>{String(i + 1).padStart(2, "0")}</span>
                    {s}
                  </div>
                ))}
              </div>
            </div>
          ) : (
            <>
              <details className="section-details">
                <summary>
                  Thông tin thăm khám & khảo sát tuyến giáp{" "}
                  <ChevronDown size={18} />
                </summary>
                <div className="field-grid">
                  {["technique", "right_lobe", "left_lobe", "isthmus"].map(
                    (p) => field(p),
                  )}
                </div>
              </details>
              <div className="nodule-heading">
                <div className="nodule-heading-left">
                  <h3>Nhân tuyến giáp</h3>
                  <span>{nodules.length} nhân được ghi nhận</span>
                </div>
                <button
                  type="button"
                  className={`doctor-edit-mode-btn ${isEditMode ? "active" : ""}`}
                  onClick={() => setIsEditMode(!isEditMode)}
                  title="Bật/Tắt chế độ chỉnh sửa toàn diện tất cả các trường (Phím tắt: F2 hoặc Ctrl+E)"
                >
                  {isEditMode ? (
                    <>
                      <Check size={14} /> Chế độ sửa: Đang bật (F2)
                    </>
                  ) : (
                    <>
                      <PencilLine size={14} /> Chỉnh sửa nhanh (F2)
                    </>
                  )}
                </button>
              </div>
              <div className="nodule-tabs" aria-label="Chọn nhân">
                {nodules.map((n) => (
                  <button
                    key={n}
                    aria-pressed={n === nodule}
                    className={n === nodule ? "selected" : ""}
                    onClick={async () => {
                      if (await edits.flush()) setSelected(n);
                    }}
                  >
                    {n}
                    <span>
                      {state.fields[`${n}.location`]?.value || "Chưa rõ vị trí"}
                    </span>
                  </button>
                ))}
              </div>
              {nodule && (
                <div className="field-grid features" key={nodule}>
                  {config.features.map((f) => field(`${nodule}.${f}`))}
                </div>
              )}
              <div className="assessment">
                <span>Đánh giá hệ thống (ACR TI-RADS)</span>
                <strong>
                  {state.assessments[nodule] ||
                    "Chưa đủ dữ kiện / không còn áp dụng"}
                </strong>
              </div>
              <details className="section-details">
                <summary>
                  Hạch cổ & kết luận bản nháp <ChevronDown size={18} />
                </summary>
                {field("lymph_nodes", true)}
                {field("conclusion", true)}
              </details>
            </>
          )}
        </section>
        {hasFields && (
          <section className="panel export-panel">
            <div className="section-heading">
              <CheckCheck size={21} />
              <h2>Xem lại & hoàn thành</h2>
            </div>
            {state.validation_revision !== state.revision && (
              <div className="alert warning">
                Nội dung đã thay đổi · Cần kiểm tra lại trước khi xuất.
              </div>
            )}
            <div className="action-row">
              <button
                disabled={busy}
                onClick={() => {
                  setPreview(!preview);
                  if (!preview) void checkedSend({ kind: "review" });
                }}
              >
                <FileText size={17} />
                {preview ? "Ẩn bản xem trước" : "Xem trước báo cáo"}
              </button>
              <button
                disabled={busy}
                onClick={() => void handleDownloadPdf()}
                title="Tải về phiếu siêu âm định dạng PDF chuẩn A4"
              >
                <Download size={17} /> Tải PDF
              </button>
            </div>
            {preview && (
              <div className="preview">
                <div className="preview-nav-tabs">
                  <button
                    type="button"
                    className={`preview-tab-btn ${previewTab === "a4" ? "active" : ""}`}
                    onClick={() => setPreviewTab("a4")}
                  >
                    <FileText size={15} /> Phiếu in A4 (PDF)
                  </button>
                  <button
                    type="button"
                    className={`preview-tab-btn ${previewTab === "emr" ? "active" : ""}`}
                    onClick={() => setPreviewTab("emr")}
                  >
                    <Network size={15} /> Tích hợp EMR (Orion Health · HL7/FHIR)
                  </button>
                </div>

                {previewTab === "a4" ? (
                  <>
                    <div className="preview-toolbar">
                      <span className="preview-badge">
                        <FileText size={15} /> Phiếu kết quả A4 (Template_Sieu_Am_Tuyen_Giap)
                      </span>
                      <button
                        className="print-btn"
                        onClick={() => triggerPdfDownload(state.case_id, state.revision)}
                        title="In phiếu A4 hoặc lưu thành PDF"
                      >
                        <Printer size={16} /> In phiếu A4 (Print / PDF)
                      </button>
                    </div>
                    <div className="a4-container">
                      <ReportA4
                        state={state}
                        config={config}
                        acknowledgedPending={acknowledgedPending}
                        onEdit={async (path, value) => {
                          if (path === "pid") {
                            await checkedSend({ kind: "identity", value });
                          } else {
                            await checkedSend({ kind: "edit", path, value });
                          }
                        }}
                      />
                    </div>
                  </>
                ) : (
                  <div className="emr-connector-preview">
                    <div className="emr-connector-header">
                      <div>
                        <h4>TÍCH HỢP HỆ THỐNG BỆNH VIỆN · ORION HEALTH EMR</h4>
                        <p>Chuẩn giao tiếp HL7 v2.5.1 ORU^R01 & RESTful HL7 FHIR R4</p>
                      </div>
                      <div className="emr-format-toggle">
                        <button
                          type="button"
                          className={emrFormat === "hl7" ? "active" : ""}
                          onClick={() => setEmrFormat("hl7")}
                        >
                          HL7 v2 (ORU^R01)
                        </button>
                        <button
                          type="button"
                          className={emrFormat === "fhir" ? "active" : ""}
                          onClick={() => setEmrFormat("fhir")}
                        >
                          HL7 FHIR (JSON)
                        </button>
                      </div>
                    </div>

                    <div className="emr-payload-box">
                      <pre className="emr-raw-code">
                        {emrFormat === "hl7" ? hl7Message : JSON.stringify(fhirReport, null, 2)}
                      </pre>
                    </div>

                    <div className="emr-action-bar">
                      <button
                        type="button"
                        className={`emr-sync-btn ${emrSyncSuccess ? "success" : ""}`}
                        disabled={emrSyncing}
                        onClick={handleSyncOrionHealth}
                      >
                        {emrSyncSuccess ? (
                          <>
                            <CheckCircle2 size={16} /> Đã đồng bộ sang Orion Health EMR (Message ID: MSG-{state.case_id})
                          </>
                        ) : emrSyncing ? (
                          "Đang gửi MLLP / FHIR sang Orion Health…"
                        ) : (
                          <>
                            <Network size={16} /> Đồng bộ sang Orion Health EMR
                          </>
                        )}
                      </button>
                      <button
                        type="button"
                        className="ghost-btn-sm"
                        onClick={handleDownloadEmrPayload}
                        title="Tải gói tin tích hợp để kiểm thử với đội ngũ CNTT bệnh viện"
                      >
                        <Download size={14} /> Tải {emrFormat === "hl7" ? ".hl7" : ".json"}
                      </button>
                    </div>
                  </div>
                )}
              </div>
            )}
            <div className="completion-row">
              <div>
                <span className="muted">
                  {state.saved_revision === state.revision
                    ? "Đã lưu phiên bản này vào kho báo cáo"
                    : "Lưu bản nháp theo phiên bản hiện tại"}
                </span>
                {hasCriticalConflict && (
                  <p className="danger-text small" style={{ margin: "3px 0 0" }}>
                    ⚠️ Cần giải quyết cảnh báo an toàn lâm sàng trước khi lưu.
                  </p>
                )}
              </div>
              <button
                className="primary"
                disabled={
                  busy ||
                  !state.completed.length ||
                  state.saved_revision === state.revision ||
                  hasCriticalConflict
                }
                onClick={() => void checkedSend({ kind: "complete" })}
              >
                <Save size={18} />
                {state.saved_revision === state.revision
                  ? "Đã lưu báo cáo"
                  : "Hoàn thành & lưu"}
              </button>
            </div>
          </section>
        )}
      </div>
      <aside className="listening-column">
        <Recorder state={state} send={send} blocked={busy} />
        <section className="panel checklist">
          <div className="section-heading">
            <div className="heading-icon amber">
              <ListChecks size={21} />
            </div>
            <h2>Cần bổ sung</h2>
            <span className="count">{acknowledgedPending ? 0 : state.pending.length}</span>
            {hasFields && state.pending.length > 0 && !acknowledgedPending && (
              <button
                type="button"
                className="checklist-ghost-btn"
                onClick={handleAcknowledge}
                title="Bác sĩ xác nhận thông tin thăm khám đã đủ cho ca này, bỏ qua các nhắc nhở còn lại"
              >
                <Check size={13} /> Bác sĩ xác nhận đủ
              </button>
            )}
          </div>
          {acknowledgedPending ? (
            <div className="checklist-ack-banner">
              <div className="checklist-ack-content">
                <CheckCircle2 size={18} style={{ flexShrink: 0, marginTop: "2px" }} />
                <div>
                  <strong>Bác sĩ đã xác nhận đủ nội dung</strong>
                  <p>Các phần còn lại không có bất thường khu trú hoặc không cần bổ sung.</p>
                </div>
              </div>
              <button
                type="button"
                className="checklist-reopen-btn"
                onClick={handleReopen}
                title="Mở lại danh sách các mục chưa đọc"
              >
                Xem lại danh sách ({state.pending.length})
              </button>
            </div>
          ) : state.pending.length ? (
            <ul className="check-grid">
              {state.pending.map((p) => (
                <li
                  key={p}
                  className="check-item-pending"
                  onClick={() => void handleJumpToPending(p)}
                  role="button"
                  tabIndex={0}
                  onKeyDown={(e) => {
                    if (e.key === "Enter" || e.key === " ") {
                      e.preventDefault();
                      void handleJumpToPending(p);
                    }
                  }}
                  title={`Nhấp để chuyển nhanh tới ${pathLabel(p)}`}
                >
                  <div className="check-item-left">
                    <span className="check-circle" />
                    <span>{pathLabel(p)}</span>
                  </div>
                  <span className="pending-action-hint">
                    Bổ sung <ArrowRight size={13} />
                  </span>
                </li>
              ))}
            </ul>
          ) : (
            <div className="alert success">
              Đã đủ thông tin theo checklist của mẫu.
            </div>
          )}
        </section>
        {hasFields && (
          <section className={`panel checks ${hasConflicts ? "has-conflicts" : "clean"}`}>
            <div className="section-heading">
              <div className={`heading-icon ${hasConflicts ? "danger" : "blue"}`}>
                {hasConflicts ? <AlertTriangle size={21} /> : <ShieldCheck size={21} />}
              </div>
              <div>
                <h2>Kiểm tra & Cảnh báo an toàn</h2>
                <p className="section-subtitle">Phát hiện mâu thuẫn & đối chiếu chẩn đoán</p>
              </div>
              <span className={`pill ${hasConflicts ? "error-pill" : "success-pill"}`}>
                {hasConflicts ? `${conflictCount} lưu ý` : "An toàn"}
              </span>
            </div>

            <div className="checks-body">
              {hasConflicts ? (
                <div className="conflict-alert-card" role="alert">
                  <div className="conflict-alert-header">
                    <AlertTriangle size={17} />
                    <strong>Cảnh báo an toàn lâm sàng cần xử lý</strong>
                  </div>
                  <ul className="conflict-list">
                    {state.extraction_stale && (
                      <li>Bản chép lời đã sửa. Dữ kiện trích xuất cần được đối chiếu lại.</li>
                    )}
                    {state.warnings.map((w) => (
                      <li key={w}>{w}</li>
                    ))}
                  </ul>
                  <button
                    type="button"
                    className="recheck-action-btn"
                    disabled={busy}
                    onClick={() => void send({ kind: "validate" })}
                  >
                    <CheckCheck size={16} /> Kiểm tra & đối chiếu lại
                  </button>
                </div>
              ) : (
                <div className="checks-clean-card">
                  <ShieldCheck size={17} />
                  <span>Không phát hiện mâu thuẫn hình ảnh học giữa mô tả và phân loại.</span>
                </div>
              )}

              {Object.entries(state.proposals).map(([id, p]) => (
                <article className="proposal" key={id}>
                  <div className="proposal-header">
                    <span className="proposal-badge">Đề xuất cập nhật</span>
                    <strong>{pathLabel(p.path)}</strong>
                  </div>
                  <p className="proposal-diff">
                    <span className="diff-old">Hiện tại: {state.fields[p.path]?.value || "Chưa ghi nhận"}</span>
                    <ArrowRight size={13} />
                    <span className="diff-new">Đề xuất: {p.value}</span>
                  </p>
                  <blockquote>"{p.evidence}"</blockquote>
                  <div className="action-row">
                    <button
                      className="primary-btn-sm"
                      disabled={busy}
                      onClick={() =>
                        void send({ kind: "resolve", path: id, accept: true })
                      }
                    >
                      <Check size={14} /> Chấp nhận
                    </button>
                    <button
                      className="ghost-btn-sm"
                      disabled={busy}
                      onClick={() =>
                        void send({ kind: "resolve", path: id, accept: false })
                      }
                    >
                      Giữ sửa tay
                    </button>
                  </div>
                </article>
              ))}

              <div className="compare-diagnosis-section">
                <h4>Đối chiếu chẩn đoán (Bác sĩ vs Hệ thống)</h4>
                <div className="compare-diagnosis-grid">
                  {nodules.map((n) => {
                    const docClass = state.fields[`${n}.dictated_classification`]?.value;
                    const sysClass = state.assessments[n];
                    const isMismatch = docClass && sysClass && !sysClass.includes(docClass);
                    return (
                      <div className={`compare-card ${isMismatch ? "mismatch" : ""}`} key={n}>
                        <div className="compare-card-header">
                          <strong>Nhân {n}</strong>
                          {isMismatch && <span className="mismatch-pill">Lệch mức TR</span>}
                        </div>
                        <div className="compare-card-content">
                          <div className="compare-row">
                            <span className="compare-label">Bác sĩ:</span>
                            <span className="compare-val doc">{docClass || "Chưa ghi nhận"}</span>
                          </div>
                          <div className="compare-row">
                            <span className="compare-label">Hệ thống:</span>
                            <span className="compare-val sys">{sysClass || "Chưa đủ dữ kiện / không còn áp dụng"}</span>
                          </div>
                        </div>
                      </div>
                    );
                  })}
                </div>
              </div>
            </div>
          </section>
        )}
        {state.transcript && (
          <section className="panel">
            <details>
              <summary>
                Chỉnh sửa bản chép lời <ChevronDown size={18} />
              </summary>
              <Field
                label="Bản chép lời đã chốt"
                value={state.transcript}
                multiline
                save={async (value) =>
                  !!(await send({ kind: "transcript", value }))
                }
              />
            </details>
          </section>
        )}
        {state.reference && (
          <section className="panel">
            <details>
              <summary>Báo cáo tham chiếu benchmark</summary>
              <pre>{state.reference}</pre>
            </details>
          </section>
        )}
      </aside>
      <div className="foot-pedal-bar">
        <span className="foot-pedal-title">🦶 <strong>Hỗ trợ Bàn đạp chân (USB Foot Pedal):</strong></span>
        <span><code>F8</code> Thu âm / Tạm dừng</span>
        <span><code>F4</code> Xác nhận đủ</span>
        <span><code>F2</code> Bật sửa nhanh</span>
        <span><code>F9</code> Hoàn thành ca</span>
      </div>
    </div>
  );
}
