import type { Snapshot, Config, Archived } from "./types";

export interface ReportData {
  case_id: string;
  revision?: number | string;
  pid?: string;
  patient?: string;
  physician?: string;
  dateStr?: string;
  fields?: Record<string, { value: string | null } | undefined>;
  assessments?: Record<string, string | null | undefined>;
  text?: string;
}

export function parseArchivedReport(item: Archived): ReportData {
  let fields: Record<string, { value: string | null }> = {};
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

export interface ReportA4Props {
  state?: Snapshot;
  data?: ReportData;
  config?: Config;
}

export default function ReportA4({ state, data, config }: ReportA4Props) {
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

  if (!isMultiPage) {
    // Single A4 page: fits cleanly on 1 sheet
    return (
      <div className="a4-pages" id="printable-a4-report">
        <div className="a4-sheet" data-page="1">
          <div className="a4-page-content">
            {/* Upper header */}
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
                  Mã PID: <strong>{reportData.pid || "Chưa nhập"}</strong>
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

            {/* Main Title */}
            <div className="a4-title">
              <h1>PHIẾU KẾT QUẢ SIÊU ÂM TUYẾN GIÁP</h1>
              <p>Mẫu chuẩn: Template_Sieu_Am_Tuyen_Giap · Phân loại theo ACR TI-RADS</p>
            </div>

            {/* Patient info box */}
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

            {/* Section I: Description */}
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
                  - {rightLobeVal || "Kích thước trong giới hạn bình thường (~ 17 × 18 × 50 mm ~ 9,9 ml). Nhu mô đều, di động theo nhịp nuốt."}
                </p>
                {rightNodules.length > 0 ? (
                  rightNodules.map((n) => (
                    <p key={n.id}>
                      - <strong>Tổn thương {n.id}:</strong> Vị trí: {n.location || "Thùy phải"}; Kích thước: {n.size ? `${n.size} mm` : "chưa rõ"};{" "}
                      Thành phần: {n.composition || "đặc"}; Độ hồi âm: {n.echogenicity || "giảm âm"};{" "}
                      Hình dạng: {n.shape || "rộng hơn cao"}; Bờ: {n.margin || "đều"};{" "}
                      Ổ tăng âm: {n.foci || "không có"}; Phân loại:{" "}
                      <span className="tirads-tag"><strong>{n.tirads || "TR4"}</strong></span>.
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
                  - {leftLobeVal || "Kích thước trong giới hạn bình thường (~ 17 × 18 × 50 mm ~ 9,9 ml). Nhu mô đều, di động theo nhịp nuốt."}
                </p>
                {leftNodules.length > 0 ? (
                  leftNodules.map((n) => (
                    <p key={n.id}>
                      - <strong>Tổn thương {n.id}:</strong> Vị trí: {n.location || "Thùy trái"}; Kích thước: {n.size ? `${n.size} mm` : "chưa rõ"};{" "}
                      Thành phần: {n.composition || "hỗn hợp nang và đặc"}; Độ hồi âm: {n.echogenicity || "đồng âm"};{" "}
                      Hình dạng: {n.shape || "rộng hơn cao"}; Bờ: {n.margin || "nhẵn"};{" "}
                      Ổ tăng âm: {n.foci || "không có"}; Phân loại:{" "}
                      <span className="tirads-tag"><strong>{n.tirads || "TR2"}</strong></span>.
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
                  - {isthmusVal || "Bề dày eo tuyến bình thường, nhu mô đồng nhất, không có nhân khu trú."}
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
                <p>- Hạch cổ phải: {lymphNodesVal || "Hiện không thấy hạch bệnh lý."}</p>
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

            {/* Summary Table if nodules exist */}
            {nodules.length > 0 && (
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
                        <td>{n.location || "-"}</td>
                        <td>{n.size || "-"}</td>
                        <td>{n.composition || "-"}</td>
                        <td>{n.echogenicity || "-"}</td>
                        <td>{n.shape || "-"}</td>
                        <td>{n.margin || "-"}</td>
                        <td>{n.foci || "Không"}</td>
                        <td><strong>{n.tirads || "-"}</strong></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}

            {/* Section II: Conclusion */}
            <div className="a4-section-heading">II. KẾT LUẬN & KHUYẾN NGHỊ</div>

            <div className="a4-conclusion-box">
              {conclusionVal ? (
                <p>• {conclusionVal}</p>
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

            {/* Signatures */}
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
          </div>

          {/* Bottom stamp */}
          <div className="a4-footer-stamp">
            <span>Phiếu kết quả điện tử theo mẫu Template_Sieu_Am_Tuyen_Giap · Trang 1/1</span>
            <span>Mã ca: {reportData.case_id} · Lưu phiên bản v{reportData.revision}</span>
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
          {/* Upper header */}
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
                Mã PID: <strong>{reportData.pid || "Chưa nhập"}</strong>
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

          {/* Main Title */}
          <div className="a4-title">
            <h1>PHIẾU KẾT QUẢ SIÊU ÂM TUYẾN GIÁP</h1>
            <p>Mẫu chuẩn: Template_Sieu_Am_Tuyen_Giap · Phân loại theo ACR TI-RADS</p>
          </div>

          {/* Patient info box */}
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

          {/* Section I: Description */}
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
                - {rightLobeVal || "Kích thước trong giới hạn bình thường (~ 17 × 18 × 50 mm ~ 9,9 ml). Nhu mô đều, di động theo nhịp nuốt."}
              </p>
              {rightNodules.length > 0 ? (
                rightNodules.map((n) => (
                  <p key={n.id}>
                    - <strong>Tổn thương {n.id}:</strong> Vị trí: {n.location || "Thùy phải"}; Kích thước: {n.size ? `${n.size} mm` : "chưa rõ"};{" "}
                    Thành phần: {n.composition || "đặc"}; Độ hồi âm: {n.echogenicity || "giảm âm"};{" "}
                    Hình dạng: {n.shape || "rộng hơn cao"}; Bờ: {n.margin || "đều"};{" "}
                    Ổ tăng âm: {n.foci || "không có"}; Phân loại:{" "}
                    <span className="tirads-tag"><strong>{n.tirads || "TR4"}</strong></span>.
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
                - {leftLobeVal || "Kích thước trong giới hạn bình thường (~ 17 × 18 × 50 mm ~ 9,9 ml). Nhu mô đều, di động theo nhịp nuốt."}
              </p>
              {leftNodules.length > 0 ? (
                leftNodules.map((n) => (
                  <p key={n.id}>
                    - <strong>Tổn thương {n.id}:</strong> Vị trí: {n.location || "Thùy trái"}; Kích thước: {n.size ? `${n.size} mm` : "chưa rõ"};{" "}
                    Thành phần: {n.composition || "hỗn hợp nang và đặc"}; Độ hồi âm: {n.echogenicity || "đồng âm"};{" "}
                    Hình dạng: {n.shape || "rộng hơn cao"}; Bờ: {n.margin || "nhẵn"};{" "}
                    Ổ tăng âm: {n.foci || "không có"}; Phân loại:{" "}
                    <span className="tirads-tag"><strong>{n.tirads || "TR2"}</strong></span>.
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
                - {isthmusVal || "Bề dày eo tuyến bình thường, nhu mô đồng nhất, không có nhân khu trú."}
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
              <p>- Hạch cổ phải: {lymphNodesVal || "Hiện không thấy hạch bệnh lý."}</p>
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

          <div className="a4-continuation-note">
            *(Bảng tổng hợp ACR TI-RADS, Kết luận & Chữ ký bác sĩ xem tiếp tại Trang 2)*
          </div>
        </div>

        {/* Bottom stamp */}
        <div className="a4-footer-stamp">
          <span>Phiếu kết quả điện tử theo mẫu Template_Sieu_Am_Tuyen_Giap · Trang 1/2</span>
          <span>Mã ca: {reportData.case_id} · Lưu phiên bản v{reportData.revision}</span>
        </div>
      </div>

      <div className="a4-page-break-indicator">
        <span>Trang 1 / 2 — Hết trang 1 (Chuyển sang trang 2)</span>
      </div>

      {/* TRANG 2 */}
      <div className="a4-sheet" data-page="2">
        <div className="a4-page-content">
          {/* Header Trang 2 */}
          <div className="a4-header-row a4-header-continued">
            <div className="a4-clinic-info">
              <h4>PHÒNG KHÁM ĐA KHOA CHUYÊN KHOA — PHÒNG SIÊU ÂM 03</h4>
              <p>Địa chỉ: 123 Đường Y Dược, Quận 1, TP. Hồ Chí Minh</p>
            </div>
            <div className="a4-doc-meta">
              <p>
                Mã PID: <strong>{reportData.pid || "Chưa nhập"}</strong> · Mã ca: <strong>{reportData.case_id}</strong>
              </p>
              <p>
                Phiên bản: <strong>v{reportData.revision}</strong> · {dateStr}
              </p>
            </div>
          </div>

          <div className="a4-title a4-title-continued">
            <h2>PHIẾU KẾT QUẢ SIÊU ÂM TUYẾN GIÁP (TIẾP THEO)</h2>
            <p>
              Người bệnh: <strong>{patientName}</strong> · Giới tính: <strong>Nữ</strong> · Tuổi: <strong>48</strong>
            </p>
          </div>

          {/* Summary Table if nodules exist */}
          {nodules.length > 0 && (
            <div style={{ marginTop: "6px", marginBottom: "12px" }}>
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
                      <td>{n.location || "-"}</td>
                      <td>{n.size || "-"}</td>
                      <td>{n.composition || "-"}</td>
                      <td>{n.echogenicity || "-"}</td>
                      <td>{n.shape || "-"}</td>
                      <td>{n.margin || "-"}</td>
                      <td>{n.foci || "Không"}</td>
                      <td><strong>{n.tirads || "-"}</strong></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {/* Section II: Conclusion */}
          <div className="a4-section-heading">II. KẾT LUẬN & KHUYẾN NGHỊ</div>

          <div className="a4-conclusion-box">
            {conclusionVal ? (
              <p>• {conclusionVal}</p>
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

          {/* Signatures */}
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
        </div>

        {/* Bottom stamp */}
        <div className="a4-footer-stamp">
          <span>Phiếu kết quả điện tử theo mẫu Template_Sieu_Am_Tuyen_Giap · Trang 2/2</span>
          <span>Mã ca: {reportData.case_id} · Lưu phiên bản v{reportData.revision}</span>
        </div>
      </div>

      <div className="a4-page-break-indicator">
        <span>Trang 2 / 2 — Hết phiếu kết quả (Chuẩn A4)</span>
      </div>
    </div>
  );
}
