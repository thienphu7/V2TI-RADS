import { useState } from "react";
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
} from "lucide-react";
import Field from "./Field";
import Recorder from "./Recorder";
import ReportA4 from "./ReportA4";
import { triggerPdfDownload } from "./api";
import type { Config, Send, Snapshot } from "./types";
import { useEdits } from "./edits";

export default function Workspace({
  state,
  config,
  send,
  busy,
}: {
  state: Snapshot;
  config: Config;
  send: Send;
  busy: boolean;
}) {
  const [selected, setSelected] = useState("N1");
  const [preview, setPreview] = useState(false);
  const [acknowledgedPending, setAcknowledgedPending] = useState(false);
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

  const nodules = [
    ...new Set(
      Object.keys(state.fields)
        .filter((p) => p.includes("."))
        .map((p) => p.split(".")[0]),
    ),
  ].sort();
  const nodule = nodules.includes(selected) ? selected : nodules[0];

  const field = (path: string, multiline = false) => (
    <Field
      key={path}
      path={path}
      label={config.labels[path.split(".").at(-1)!]}
      value={state.fields[path]?.value ?? ""}
      manual={state.fields[path]?.source === "physician"}
      evidence={state.fields[path]?.evidence}
      multiline={multiline}
      save={async (value) => !!(await send({ kind: "edit", path, value }))}
    />
  );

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

  return (
    <div className="workspace-grid">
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
                <h3>Nhân tuyến giáp</h3>
                <span>{nodules.length} nhân được ghi nhận</span>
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
                <span>Đánh giá hệ thống mô phỏng</span>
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
              </div>
            )}
            <div className="completion-row">
              <span className="muted">
                {state.saved_revision === state.revision
                  ? "Đã lưu phiên bản này vào kho báo cáo"
                  : "Lưu bản nháp theo phiên bản hiện tại"}
              </span>
              <button
                className="primary"
                disabled={
                  busy ||
                  !state.completed.length ||
                  state.saved_revision === state.revision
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
                className="checklist-ack-btn"
                onClick={handleAcknowledge}
                title="Bác sĩ xác nhận thông tin thăm khám đã đủ cho ca này, bỏ qua các nhắc nhở còn lại"
              >
                <Check size={14} /> Đã đủ thông tin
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
          <section className="panel checks">
            <details
              open={Object.keys(state.proposals).length > 0 || undefined}
            >
              <summary>
                Kiểm tra & đề xuất <ChevronDown size={18} />
              </summary>
              <button
                disabled={busy}
                onClick={() => void send({ kind: "validate" })}
              >
                <CheckCheck size={18} /> Kiểm tra lại
              </button>
              {state.extraction_stale && (
                <div className="alert warning">
                  Bản chép lời đã sửa. Dữ kiện trích xuất cần được đối chiếu
                  lại.
                </div>
              )}
              {state.warnings.map((w) => (
                <p className="check-warning" key={w}>
                  {w}
                </p>
              ))}
              {Object.entries(state.proposals).map(([id, p]) => (
                <article className="proposal" key={id}>
                  <strong>{pathLabel(p.path)}</strong>
                  <p>
                    Hiện tại: {state.fields[p.path]?.value || "Chưa ghi nhận"} →
                    Đề xuất: {p.value}
                  </p>
                  <blockquote>{p.evidence}</blockquote>
                  <div className="action-row">
                    <button
                      disabled={busy}
                      onClick={() =>
                        void send({ kind: "resolve", path: id, accept: true })
                      }
                    >
                      Chấp nhận
                    </button>
                    <button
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
              <details>
                <summary>Đối chiếu phân loại</summary>
                {nodules.map((n) => (
                  <p key={n}>
                    <strong>{n}</strong> · Bác sĩ đọc:{" "}
                    {state.fields[`${n}.dictated_classification`]?.value ||
                      "Chưa ghi nhận"}
                    <br />
                    <span className="muted">
                      Hệ thống mô phỏng:{" "}
                      {state.assessments[n] ||
                        "Chưa đủ dữ kiện / không còn áp dụng"}
                    </span>
                  </p>
                ))}
              </details>
            </details>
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
    </div>
  );
}
