import { useState, useEffect, useRef } from "react";
import type { Snapshot, Config, Archived } from "./types";

export interface ReportData {
  case_id: string;
  revision?: number | string;
  pid?: string;
  patient?: string;
  physician?: string;
  dateStr?: string;
  fields?: Record<
    string,
    { value: string | null; source?: string; evidence?: string } | undefined
  >;
  assessments?: Record<string, string | null | undefined>;
  text?: string;
}

export const COMPOSITION_OPTIONS = [
  "Đặc",
  "Hỗn hợp nang và đặc",
  "Nang hoàn toàn",
  "Dạng bọt biển",
];
export const ECHOGENICITY_OPTIONS = [
  "Giảm âm",
  "Đồng âm",
  "Tăng âm",
  "Rất giảm âm",
  "Trống âm",
];
export const SHAPE_OPTIONS = ["Rộng hơn cao", "Cao hơn rộng"];
export const MARGIN_OPTIONS = [
  "Nhẵn",
  "Đều",
  "Không đều",
  "Bờ gai / thùy múi",
  "Xâm lấn vỏ bao",
];
export const FOCI_OPTIONS = [
  "Không có",
  "Vi vôi hóa",
  "Vôi hóa to / vôi hóa thô",
  "Vôi hóa viền",
];
export const TIRADS_OPTIONS = ["TR1", "TR2", "TR3", "TR4", "TR5"];

export function parseArchivedReport(item: Archived): ReportData {
  let fields: Record<string, { value: string | null; source?: string }> = {};
  let assessments: Record<string, string | null> = {};
  let pid = item.pid;
  try {
    if (item.json) {
      const parsed = JSON.parse(item.json);
      if (parsed && typeof parsed === "object") {
        if (parsed.fields && typeof parsed.fields === "object") {
          fields = parsed.fields;
        }
        if (
          parsed.simulated_assessments &&
          typeof parsed.simulated_assessments === "object"
        ) {
          assessments = parsed.simulated_assessments;
        } else if (
          parsed.assessments &&
          typeof parsed.assessments === "object"
        ) {
          assessments = parsed.assessments;
        }
        if (!pid && parsed.patient_pid) {
          pid = parsed.patient_pid;
        }
      }
    }
  } catch {
    // Keep empty if unparseable
  }

  let dateStr = "";
  if (item.created_at) {
    try {
      const d = new Date(item.created_at);
      if (!isNaN(d.getTime())) {
        dateStr = `Ngày ${String(d.getDate()).padStart(2, "0")} tháng ${String(
          d.getMonth() + 1,
        ).padStart(2, "0")} năm ${d.getFullYear()}`;
      }
    } catch {
      // Fallback
    }
  }

  return {
    case_id: item.case_id,
    revision: item.revision,
    pid: pid || item.pid,
    patient: item.patient,
    physician: item.physician,
    fields,
    assessments,
    text: item.text,
    dateStr,
  };
}

export interface InlineFieldProps {
  path: string;
  value: string;
  label?: string;
  fallbackText?: string;
  multiline?: boolean;
  options?: string[];
  suffix?: string;
  prefix?: string;
  isManual?: boolean;
  onEdit?: (path: string, value: string) => Promise<boolean | void> | void;
  suppressMissingWarning?: boolean;
  className?: string;
}

export function InlineField({
  path,
  value,
  label,
  fallbackText = "",
  multiline = false,
  options,
  suffix = "",
  prefix = "",
  isManual = false,
  onEdit,
  className = "",
  suppressMissingWarning = false,
}: InlineFieldProps) {
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState(value);
  const [saving, setSaving] = useState(false);
  const inputRef = useRef<HTMLInputElement | HTMLTextAreaElement | null>(null);

  useEffect(() => {
    setDraft(value);
  }, [value]);

  useEffect(() => {
    if (editing && inputRef.current) {
      inputRef.current.focus();
      if ("select" in inputRef.current) {
        inputRef.current.select();
      }
    }
  }, [editing]);

  if (!onEdit) {
    if (!value && !fallbackText) return null;
    const display = value ? `${prefix}${value}${suffix}` : (fallbackText || "-");
    return (
      <span className={className}>
        {display}
      </span>
    );
  }

  const isMissing = !value.trim();
  const showMissingTag = isMissing && !suppressMissingWarning;

  const handleSave = async () => {
    if (draft.trim() === value.trim()) {
      setEditing(false);
      return;
    }
    setSaving(true);
    try {
      await onEdit(path, draft.trim());
      setEditing(false);
    } catch {
      // Preserve draft on error
    } finally {
      setSaving(false);
    }
  };

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === "Enter" && (!multiline || e.ctrlKey || e.metaKey)) {
      e.preventDefault();
      void handleSave();
    } else if (e.key === "Escape") {
      setDraft(value);
      setEditing(false);
    }
  };

  if (editing) {
    const listId = `list-${path.replace(".", "-")}`;
    return (
      <span className="a4-inline-editor" onClick={(e) => e.stopPropagation()}>
        {multiline ? (
          <textarea
            ref={inputRef as React.RefObject<HTMLTextAreaElement>}
            className="a4-inline-textarea"
            value={draft}
            disabled={saving}
            onChange={(e) => setDraft(e.target.value)}
            onKeyDown={handleKeyDown}
            rows={2}
          />
        ) : (
          <>
            <input
              ref={inputRef as React.RefObject<HTMLInputElement>}
              className="a4-inline-input"
              value={draft}
              disabled={saving}
              list={options ? listId : undefined}
              onChange={(e) => setDraft(e.target.value)}
              onKeyDown={handleKeyDown}
            />
            {options && (
              <datalist id={listId}>
                {options.map((opt) => (
                  <option key={opt} value={opt} />
                ))}
              </datalist>
            )}
          </>
        )}
        <span className="a4-inline-actions">
          <button
            type="button"
            className="a4-inline-save-btn"
            disabled={saving}
            onClick={() => void handleSave()}
            title="Lưu (Enter)"
          >
            ✓
          </button>
          <button
            type="button"
            className="a4-inline-cancel-btn"
            disabled={saving}
            onClick={() => {
              setDraft(value);
              setEditing(false);
            }}
            title="Hủy (Esc)"
          >
            ✕
          </button>
        </span>
      </span>
    );
  }

  return (
    <span
      className={`a4-inline-field ${showMissingTag ? "a4-missing" : "a4-present"} ${
        isManual ? "a4-manual" : ""
      } ${className}`}
      onClick={(e) => {
        e.stopPropagation();
        setEditing(true);
      }}
      title={
        isManual
          ? `Bác sĩ đã sửa: ${label || path} · Nhấp để sửa tiếp`
          : showMissingTag
          ? `Chưa ghi nhận ${label || path} · Nhấp để bổ sung ngay`
          : `Nhấp để sửa trực tiếp: ${label || path}`
      }
    >
      {prefix}
      {isMissing ? (
        showMissingTag ? (
          <span className="a4-missing-tag">
            [Chưa có {label || path.split(".").at(-1)}]
          </span>
        ) : (
          fallbackText || "-"
        )
      ) : (
        value
      )}
      {suffix}
      {isManual && (
        <span className="a4-manual-indicator" title="Đã sửa tay bởi bác sĩ">
          ✎
        </span>
      )}
    </span>
  );
}

export interface ReportA4Props {
  state?: Snapshot;
  data?: ReportData;
  config?: Config;
  onEdit?: (path: string, value: string) => Promise<boolean | void> | void;
  acknowledgedPending?: boolean;
}

export default function ReportA4({ state, data, config, onEdit, acknowledgedPending }: ReportA4Props) {
  const reportData: ReportData = state
    ? {
        case_id: state.case_id,
        revision: state.revision,
        pid: state.pid,
        patient: "TRẦN THỊ MAI",
        physician: "ThS. BS. Nguyễn Văn A",
        fields: state.fields,
        assessments: state.assessments,
        text: state.text,
      }
    : data || {
        case_id: "",
        revision: 1,
        pid: "",
        fields: {},
        assessments: {},
      };

  const fields = reportData.fields || {};
  const assessments = reportData.assessments || {};
  const getVal = (path: string) => fields[path]?.value || "";
  const isPhysicianEdited = (path: string) => fields[path]?.source === "physician";

  // Extract all nodules present in fields
  const noduleIds = [
    ...new Set(
      Object.keys(fields)
        .filter((p) => p.includes("."))
        .map((p) => p.split(".")[0]),
    ),
  ].sort();

  const nodules = noduleIds.map((id) => {
    const location = getVal(`${id}.location`);
    const size = getVal(`${id}.size_mm`);
    const composition = getVal(`${id}.composition`);
    const echogenicity = getVal(`${id}.echogenicity`);
    const shape = getVal(`${id}.shape`);
    const margin = getVal(`${id}.margin`);
    const foci = getVal(`${id}.echogenic_foci`);
    const tirads =
      getVal(`${id}.dictated_classification`) ||
      assessments[id] ||
      "";
    return {
      id,
      location,
      size,
      composition,
      echogenicity,
      shape,
      margin,
      foci,
      tirads,
    };
  });

  const rightNodules = nodules.filter((n) => {
    const loc = n.location.toLowerCase();
    return loc.includes("phải") || (!loc.includes("trái") && !loc.includes("eo"));
  });

  const leftNodules = nodules.filter((n) => {
    const loc = n.location.toLowerCase();
    return loc.includes("trái");
  });

  const isthmusNodules = nodules.filter((n) => {
    const loc = n.location.toLowerCase();
    return loc.includes("eo");
  });

  const today = new Date();
  const defaultDateStr = `Ngày ${String(today.getDate()).padStart(2, "0")} tháng ${String(
    today.getMonth() + 1,
  ).padStart(2, "0")} năm ${today.getFullYear()}`;
  const dateStr = reportData.dateStr || defaultDateStr;

  const patientName = reportData.patient || "TRẦN THỊ MAI";
  const physicianName = reportData.physician || "ThS. BS. Nguyễn Văn A";

  const rightLobeVal = getVal("right_lobe");
  const leftLobeVal = getVal("left_lobe");
  const isthmusVal = getVal("isthmus");
  const lymphNodesVal = getVal("lymph_nodes");
  const conclusionVal = getVal("conclusion");

  // Determine risk factors based on findings
  const hasNodules = nodules.length > 0;

  // Multi-page trigger: if multiple nodules, long text, or extensive findings exceed 1 page
  const isMultiPage =
    nodules.length >= 2 ||
    conclusionVal.length > 180 ||
    (Boolean(reportData.text) && (reportData.text?.length || 0) > 500);

  // Common UI Sections to keep DRY and unified
  const renderHeader = () => (
    <div className="a4-header-row">
      <div className="a4-clinic-info">
        <h4>SỞ Y TẾ TP. HỒ CHÍ MINH</h4>
        <h4>PHÒNG KHÁM ĐA KHOA CHUYÊN KHOA</h4>
        <p>Địa chỉ: 123 Đường Y Dược, Quận 1, TP. Hồ Chí Minh</p>
        <p>
          Phòng thực hiện: <strong>Phòng siêu âm 03</strong>
        </p>
      </div>
      <div className="a4-doc-meta">
        <p>
          Mã PID:{" "}
          <strong>
            <InlineField
              path="pid"
              value={reportData.pid || ""}
              fallbackText="Chưa nhập"
              label="Mã PID"
              onEdit={onEdit}
                  suppressMissingWarning={acknowledgedPending}
            />
          </strong>
        </p>
        <p>
          Mã ca khám: <strong>{reportData.case_id}</strong>
        </p>
        <p>
          Phiên bản: <strong>v{reportData.revision}</strong>
        </p>
        <p>{dateStr}</p>
      </div>
    </div>
  );

  const renderTitle = () => (
    <div className="a4-title">
      <h1>PHIẾU KẾT QUẢ SIÊU ÂM TUYẾN GIÁP</h1>
      <p>Mẫu chuẩn: Template_Sieu_Am_Tuyen_Giap · Phân loại theo ACR TI-RADS</p>
    </div>
  );

  const renderPatientTable = () => (
    <table className="a4-patient-table">
      <tbody>
        <tr>
          <td style={{ width: "50%" }}>
            Họ và tên: <strong>{patientName}</strong>
          </td>
          <td style={{ width: "25%" }}>
            Tuổi: <strong>48</strong>
          </td>
          <td style={{ width: "25%" }}>
            Giới tính: <strong>Nữ</strong>
          </td>
        </tr>
        <tr>
          <td>
            Bác sĩ chỉ định: <strong>{physicianName}</strong>
          </td>
          <td colSpan={2}>
            Chỉ định: <strong>Siêu âm khảo sát tuyến giáp & hạch cổ</strong>
          </td>
        </tr>
      </tbody>
    </table>
  );

  const renderSectionI = () => (
    <>
      <div className="a4-section-heading">I. MÔ TẢ HÌNH ẢNH SIÊU ÂM</div>

      <div className="a4-content-block">
        <p>
          <strong>1. Yếu tố nguy cơ & tiền sử:</strong>
        </p>
        <ul>
          <li>Tiền sử bản thân bị ung thư tuyến giáp: <strong>Không</strong></li>
          <li>Tiền sử gia đình bị ung thư tuyến giáp: <strong>Không</strong></li>
          <li>Tiền sử phơi nhiễm phóng xạ (chụp XQ, CT, PET-CT, xạ trị): <strong>Không</strong></li>
          <li>
            Tiền sử bệnh lý nội khoa tuyến giáp:{" "}
            <strong>{hasNodules ? "Có (Bướu nhân tuyến giáp)" : "Không"}</strong>
          </li>
        </ul>
      </div>

      <div className="a4-content-block">
        <p>
          <strong>2. Kỹ thuật:</strong> Siêu âm tuyến giáp với đầu dò linear tần số{" "}
          <strong>6 - 15 MHz</strong>.
        </p>
      </div>

      <div className="a4-content-block">
        <p>
          <strong>3. Khảo sát chi tiết tuyến giáp:</strong>
        </p>

        {/* Right Lobe */}
        <p style={{ marginLeft: "10px", marginTop: "4px" }}>
          • <strong>Thùy phải:</strong>
        </p>
        <div style={{ marginLeft: "24px" }}>
          <p>
            -{" "}
            <InlineField
              path="right_lobe"
              value={rightLobeVal}
              fallbackText="Kích thước trong giới hạn bình thường (~ 17 × 18 × 50 mm ~ 9,9 ml). Nhu mô đều, di động theo nhịp nuốt."
              label="thùy phải"
              multiline
              onEdit={onEdit}
                  suppressMissingWarning={acknowledgedPending}
              isManual={isPhysicianEdited("right_lobe")}
            />
          </p>
          {rightNodules.length > 0 ? (
            rightNodules.map((n) => (
              <p key={n.id}>
                - <strong>Tổn thương {n.id}:</strong> Vị trí:{" "}
                <InlineField
                  path={`${n.id}.location`}
                  value={n.location}
                  fallbackText="Thùy phải"
                  label="vị trí"
                  onEdit={onEdit}
                  suppressMissingWarning={acknowledgedPending}
                  isManual={isPhysicianEdited(`${n.id}.location`)}
                />
                ; Kích thước:{" "}
                <InlineField
                  path={`${n.id}.size_mm`}
                  value={n.size}
                  fallbackText="-"
                  label="kích thước"
                  suffix=" mm"
                  onEdit={onEdit}
                  suppressMissingWarning={acknowledgedPending}
                  isManual={isPhysicianEdited(`${n.id}.size_mm`)}
                />
                ; Thành phần:{" "}
                <InlineField
                  path={`${n.id}.composition`}
                  value={n.composition}
                  fallbackText="đặc"
                  label="thành phần"
                  options={COMPOSITION_OPTIONS}
                  onEdit={onEdit}
                  suppressMissingWarning={acknowledgedPending}
                  isManual={isPhysicianEdited(`${n.id}.composition`)}
                />
                ; Độ hồi âm:{" "}
                <InlineField
                  path={`${n.id}.echogenicity`}
                  value={n.echogenicity}
                  fallbackText="giảm âm"
                  label="độ hồi âm"
                  options={ECHOGENICITY_OPTIONS}
                  onEdit={onEdit}
                  suppressMissingWarning={acknowledgedPending}
                  isManual={isPhysicianEdited(`${n.id}.echogenicity`)}
                />
                ; Hình dạng:{" "}
                <InlineField
                  path={`${n.id}.shape`}
                  value={n.shape}
                  fallbackText="rộng hơn cao"
                  label="hình dạng"
                  options={SHAPE_OPTIONS}
                  onEdit={onEdit}
                  suppressMissingWarning={acknowledgedPending}
                  isManual={isPhysicianEdited(`${n.id}.shape`)}
                />
                ; Bờ:{" "}
                <InlineField
                  path={`${n.id}.margin`}
                  value={n.margin}
                  fallbackText="đều"
                  label="đường bờ"
                  options={MARGIN_OPTIONS}
                  onEdit={onEdit}
                  suppressMissingWarning={acknowledgedPending}
                  isManual={isPhysicianEdited(`${n.id}.margin`)}
                />
                ; Ổ tăng âm:{" "}
                <InlineField
                  path={`${n.id}.echogenic_foci`}
                  value={n.foci}
                  fallbackText="không có"
                  label="ổ tăng âm"
                  options={FOCI_OPTIONS}
                  onEdit={onEdit}
                  suppressMissingWarning={acknowledgedPending}
                  isManual={isPhysicianEdited(`${n.id}.echogenic_foci`)}
                />
                ; Phân loại:{" "}
                <span className="tirads-tag">
                  <strong>
                    <InlineField
                      path={`${n.id}.dictated_classification`}
                      value={getVal(`${n.id}.dictated_classification`)}
                      fallbackText={assessments[n.id] || "TR4"}
                      label="TI-RADS"
                      options={TIRADS_OPTIONS}
                      onEdit={onEdit}
                  suppressMissingWarning={acknowledgedPending}
                      isManual={isPhysicianEdited(`${n.id}.dictated_classification`)}
                    />
                  </strong>
                </span>
                .
              </p>
            ))
          ) : (
            <p>- Không phát hiện nốt / nhân bất thường khu trú.</p>
          )}
        </div>

        {/* Left Lobe */}
        <p style={{ marginLeft: "10px", marginTop: "4px" }}>
          • <strong>Thùy trái:</strong>
        </p>
        <div style={{ marginLeft: "24px" }}>
          <p>
            -{" "}
            <InlineField
              path="left_lobe"
              value={leftLobeVal}
              fallbackText="Kích thước trong giới hạn bình thường (~ 17 × 18 × 50 mm ~ 9,9 ml). Nhu mô đều, di động theo nhịp nuốt."
              label="thùy trái"
              multiline
              onEdit={onEdit}
                  suppressMissingWarning={acknowledgedPending}
              isManual={isPhysicianEdited("left_lobe")}
            />
          </p>
          {leftNodules.length > 0 ? (
            leftNodules.map((n) => (
              <p key={n.id}>
                - <strong>Tổn thương {n.id}:</strong> Vị trí:{" "}
                <InlineField
                  path={`${n.id}.location`}
                  value={n.location}
                  fallbackText="Thùy trái"
                  label="vị trí"
                  onEdit={onEdit}
                  suppressMissingWarning={acknowledgedPending}
                  isManual={isPhysicianEdited(`${n.id}.location`)}
                />
                ; Kích thước:{" "}
                <InlineField
                  path={`${n.id}.size_mm`}
                  value={n.size}
                  fallbackText="-"
                  label="kích thước"
                  suffix=" mm"
                  onEdit={onEdit}
                  suppressMissingWarning={acknowledgedPending}
                  isManual={isPhysicianEdited(`${n.id}.size_mm`)}
                />
                ; Thành phần:{" "}
                <InlineField
                  path={`${n.id}.composition`}
                  value={n.composition}
                  fallbackText="hỗn hợp nang và đặc"
                  label="thành phần"
                  options={COMPOSITION_OPTIONS}
                  onEdit={onEdit}
                  suppressMissingWarning={acknowledgedPending}
                  isManual={isPhysicianEdited(`${n.id}.composition`)}
                />
                ; Độ hồi âm:{" "}
                <InlineField
                  path={`${n.id}.echogenicity`}
                  value={n.echogenicity}
                  fallbackText="đồng âm"
                  label="độ hồi âm"
                  options={ECHOGENICITY_OPTIONS}
                  onEdit={onEdit}
                  suppressMissingWarning={acknowledgedPending}
                  isManual={isPhysicianEdited(`${n.id}.echogenicity`)}
                />
                ; Hình dạng:{" "}
                <InlineField
                  path={`${n.id}.shape`}
                  value={n.shape}
                  fallbackText="rộng hơn cao"
                  label="hình dạng"
                  options={SHAPE_OPTIONS}
                  onEdit={onEdit}
                  suppressMissingWarning={acknowledgedPending}
                  isManual={isPhysicianEdited(`${n.id}.shape`)}
                />
                ; Bờ:{" "}
                <InlineField
                  path={`${n.id}.margin`}
                  value={n.margin}
                  fallbackText="nhẵn"
                  label="đường bờ"
                  options={MARGIN_OPTIONS}
                  onEdit={onEdit}
                  suppressMissingWarning={acknowledgedPending}
                  isManual={isPhysicianEdited(`${n.id}.margin`)}
                />
                ; Ổ tăng âm:{" "}
                <InlineField
                  path={`${n.id}.echogenic_foci`}
                  value={n.foci}
                  fallbackText="không có"
                  label="ổ tăng âm"
                  options={FOCI_OPTIONS}
                  onEdit={onEdit}
                  suppressMissingWarning={acknowledgedPending}
                  isManual={isPhysicianEdited(`${n.id}.echogenic_foci`)}
                />
                ; Phân loại:{" "}
                <span className="tirads-tag">
                  <strong>
                    <InlineField
                      path={`${n.id}.dictated_classification`}
                      value={getVal(`${n.id}.dictated_classification`)}
                      fallbackText={assessments[n.id] || "TR2"}
                      label="TI-RADS"
                      options={TIRADS_OPTIONS}
                      onEdit={onEdit}
                  suppressMissingWarning={acknowledgedPending}
                      isManual={isPhysicianEdited(`${n.id}.dictated_classification`)}
                    />
                  </strong>
                </span>
                .
              </p>
            ))
          ) : (
            <p>- Không phát hiện nốt / nhân bất thường khu trú.</p>
          )}
        </div>

        {/* Isthmus */}
        <p style={{ marginLeft: "10px", marginTop: "4px" }}>
          • <strong>Eo tuyến:</strong>
        </p>
        <div style={{ marginLeft: "24px" }}>
          <p>
            -{" "}
            <InlineField
              path="isthmus"
              value={isthmusVal}
              fallbackText="Bề dày eo tuyến bình thường, nhu mô đồng nhất, không có nhân khu trú."
              label="eo tuyến"
              multiline
              onEdit={onEdit}
                  suppressMissingWarning={acknowledgedPending}
              isManual={isPhysicianEdited("isthmus")}
            />
          </p>
          {isthmusNodules.map((n) => (
            <p key={n.id}>
              - <strong>Tổn thương {n.id} (Eo tuyến):</strong> Kích thước {n.size} mm, {n.composition}, {n.echogenicity} ({n.tirads}).
            </p>
          ))}
        </div>

        {/* Lymph Nodes */}
        <p style={{ marginLeft: "10px", marginTop: "4px" }}>
          • <strong>Khảo sát hạch cổ:</strong>
        </p>
        <div style={{ marginLeft: "24px" }}>
          <p>
            - Hạch cổ phải:{" "}
            <InlineField
              path="lymph_nodes"
              value={lymphNodesVal}
              fallbackText="Hiện không thấy hạch bệnh lý."
              label="hạch cổ"
              multiline
              onEdit={onEdit}
                  suppressMissingWarning={acknowledgedPending}
              isManual={isPhysicianEdited("lymph_nodes")}
            />
          </p>
          <p>- Hạch cổ trái: Hiện không thấy hạch bệnh lý.</p>
        </div>
      </div>

      {/* Raw text fallback if no structured fields are present */}
      {Object.keys(fields).length === 0 && reportData.text && (
        <div className="a4-raw-preview">
          <p><strong>Nội dung báo cáo chi tiết:</strong></p>
          <pre className="a4-raw-text">{reportData.text}</pre>
        </div>
      )}
    </>
  );

  const renderSummaryTable = () => (
    nodules.length > 0 ? (
      <div style={{ marginTop: "8px", marginBottom: "8px" }}>
        <p style={{ fontSize: "12px", fontStyle: "italic", marginBottom: "4px" }}>
          * Bảng tổng hợp đặc tính các nhân giáp theo khuyến cáo ACR TI-RADS:
        </p>
        <table className="a4-table">
          <thead>
            <tr>
              <th>Mã</th>
              <th>Vị trí</th>
              <th>Kích thước (mm)</th>
              <th>Thành phần</th>
              <th>Độ hồi âm</th>
              <th>Hình dạng</th>
              <th>Bờ</th>
              <th>Ổ tăng âm</th>
              <th>TI-RADS</th>
            </tr>
          </thead>
          <tbody>
            {nodules.map((n) => (
              <tr key={n.id}>
                <td><strong>{n.id}</strong></td>
                <td>
                  <InlineField
                    path={`${n.id}.location`}
                    value={n.location}
                    fallbackText="-"
                    label="vị trí"
                    onEdit={onEdit}
                  suppressMissingWarning={acknowledgedPending}
                    isManual={isPhysicianEdited(`${n.id}.location`)}
                  />
                </td>
                <td>
                  <InlineField
                    path={`${n.id}.size_mm`}
                    value={n.size}
                    fallbackText="-"
                    label="KT"
                    onEdit={onEdit}
                  suppressMissingWarning={acknowledgedPending}
                    isManual={isPhysicianEdited(`${n.id}.size_mm`)}
                  />
                </td>
                <td>
                  <InlineField
                    path={`${n.id}.composition`}
                    value={n.composition}
                    fallbackText="-"
                    label="thành phần"
                    options={COMPOSITION_OPTIONS}
                    onEdit={onEdit}
                  suppressMissingWarning={acknowledgedPending}
                    isManual={isPhysicianEdited(`${n.id}.composition`)}
                  />
                </td>
                <td>
                  <InlineField
                    path={`${n.id}.echogenicity`}
                    value={n.echogenicity}
                    fallbackText="-"
                    label="hồi âm"
                    options={ECHOGENICITY_OPTIONS}
                    onEdit={onEdit}
                  suppressMissingWarning={acknowledgedPending}
                    isManual={isPhysicianEdited(`${n.id}.echogenicity`)}
                  />
                </td>
                <td>
                  <InlineField
                    path={`${n.id}.shape`}
                    value={n.shape}
                    fallbackText="-"
                    label="hình dạng"
                    options={SHAPE_OPTIONS}
                    onEdit={onEdit}
                  suppressMissingWarning={acknowledgedPending}
                    isManual={isPhysicianEdited(`${n.id}.shape`)}
                  />
                </td>
                <td>
                  <InlineField
                    path={`${n.id}.margin`}
                    value={n.margin}
                    fallbackText="-"
                    label="đường bờ"
                    options={MARGIN_OPTIONS}
                    onEdit={onEdit}
                  suppressMissingWarning={acknowledgedPending}
                    isManual={isPhysicianEdited(`${n.id}.margin`)}
                  />
                </td>
                <td>
                  <InlineField
                    path={`${n.id}.echogenic_foci`}
                    value={n.foci}
                    fallbackText="Không"
                    label="ổ tăng âm"
                    options={FOCI_OPTIONS}
                    onEdit={onEdit}
                  suppressMissingWarning={acknowledgedPending}
                    isManual={isPhysicianEdited(`${n.id}.echogenic_foci`)}
                  />
                </td>
                <td>
                  <strong>
                    <InlineField
                      path={`${n.id}.dictated_classification`}
                      value={getVal(`${n.id}.dictated_classification`)}
                      fallbackText={assessments[n.id] || "-"}
                      label="TI-RADS"
                      options={TIRADS_OPTIONS}
                      onEdit={onEdit}
                  suppressMissingWarning={acknowledgedPending}
                      isManual={isPhysicianEdited(`${n.id}.dictated_classification`)}
                    />
                  </strong>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    ) : null
  );

  const renderSectionII = () => (
    <>
      <div className="a4-section-heading">II. KẾT LUẬN & KHUYẾN NGHỊ</div>

      <div className="a4-conclusion-box">
        {conclusionVal ? (
          <p>
            •{" "}
            <InlineField
              path="conclusion"
              value={conclusionVal}
              label="kết luận"
              multiline
              onEdit={onEdit}
                  suppressMissingWarning={acknowledgedPending}
              isManual={isPhysicianEdited("conclusion")}
            />
          </p>
        ) : nodules.length > 0 ? (
          nodules.map((n) => (
            <p key={n.id}>
              • Hình ảnh {n.composition ? `nhân ${n.composition.toLowerCase()}` : "nhân"} {n.echogenicity ? `${n.echogenicity.toLowerCase()}` : ""} {n.location || "tuyến giáp"}{" "}
              {n.tirads ? `(${n.tirads.toUpperCase().startsWith("TR") ? `ACR-${n.tirads.toUpperCase()}` : n.tirads})` : ""}.
            </p>
          ))
        ) : (
          <p>• Không thấy hình ảnh bất thường trên siêu âm tuyến giáp.</p>
        )}
        <p>• Không thấy hình ảnh hạch bất thường vùng cổ 2 bên.</p>
        <p style={{ marginTop: "6px" }}>
          <strong>Khuyến nghị: </strong>
          {nodules.some((n) => (n.tirads || "").includes("4") || (n.tirads || "").includes("5"))
            ? "Nên phối hợp làm xét nghiệm chọc hút tế bào bằng kim nhỏ (FNA) dưới hướng dẫn siêu âm đối với các nhân có chỉ định theo phân loại ACR TI-RADS."
            : "Theo dõi định kỳ hàng năm bằng siêu âm tuyến giáp."}
        </p>
      </div>
    </>
  );

  const renderSignatures = () => (
    <div className="a4-signature-row">
      <div className="a4-signature-box" style={{ textAlign: "left" }}>
        <p className="date-line">&nbsp;</p>
        <p className="role-title">NGƯỜI LẬP PHIẾU</p>
        <div className="sign-space" />
        <p className="signer-name">Hệ thống Voice2TI-RADS</p>
      </div>
      <div className="a4-signature-box">
        <p className="date-line">{dateStr}</p>
        <p className="role-title">BÁC SĨ SIÊU ÂM</p>
        <p style={{ fontSize: "11px", fontStyle: "italic", margin: "2px 0 0" }}>(Ký và ghi rõ họ tên)</p>
        <div className="sign-space" />
        <p className="signer-name">{physicianName}</p>
      </div>
    </div>
  );

  if (!isMultiPage) {
    // Single A4 page: fits cleanly on 1 sheet
    return (
      <div className="a4-pages" id="printable-a4-report">
        <div className="a4-sheet" data-page="1">
          <div className="a4-page-content">
            {renderHeader()}
            {renderTitle()}
            {renderPatientTable()}
            {renderSectionI()}
            {renderSummaryTable()}
            {renderSectionII()}
            {renderSignatures()}
          </div>
        </div>

        <div className="a4-page-break-indicator">
          <span>Trang 1 / 1 — Kích thước chuẩn A4 (210mm × 297mm)</span>
        </div>
      </div>
    );
  }

  // Multi-page layout: Page 1 and Page 2 each maintain exact 210mm x 297mm dimensions
  return (
    <div className="a4-pages" id="printable-a4-report">
      {/* TRANG 1 */}
      <div className="a4-sheet" data-page="1">
        <div className="a4-page-content">
          {renderHeader()}
          {renderTitle()}
          {renderPatientTable()}
          {renderSectionI()}
        </div>
      </div>

      <div className="a4-page-break-indicator">
        <span>Trang 1 / 2 — Hết trang 1 (Chuyển sang trang 2)</span>
      </div>

      {/* TRANG 2: Tiếp tục từ bảng tổng hợp */}
      <div className="a4-sheet" data-page="2">
        <div className="a4-page-content">
          {renderSummaryTable()}
          {renderSectionII()}
          {renderSignatures()}
        </div>
      </div>

      <div className="a4-page-break-indicator">
        <span>Trang 2 / 2 — Hết phiếu kết quả (Chuẩn A4)</span>
      </div>
    </div>
  );
}
