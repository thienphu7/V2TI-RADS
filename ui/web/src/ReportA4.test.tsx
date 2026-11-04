// @vitest-environment jsdom
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, it } from "vitest";

afterEach(() => {
  cleanup();
});
import ReportA4, { parseArchivedReport } from "./ReportA4";
import type { Snapshot } from "./types";

const mockSnapshot: Snapshot = {
  session_id: "test-s1",
  case_id: "DEMO-CASE-123",
  pid: "PID-9999",
  scenario: "A",
  benchmark_id: null,
  template: "Khảo sát tuyến giáp",
  status: "idle",
  revision: 5,
  saved_revision: 5,
  sequence: 1,
  fields: {
    right_lobe: {
      value: "Kích thước 17 x 18 x 50 mm, nhu mô giảm âm không đều.",
      source: "model",
      evidence: "evidence right lobe",
    },
    left_lobe: {
      value: "Kích thước 15 x 16 x 48 mm, nhu mô đều.",
      source: "model",
      evidence: "evidence left lobe",
    },
    "N1.location": { value: "Thùy phải 1/3 dưới", source: "model", evidence: "N1 loc" },
    "N1.size_mm": { value: "15", source: "model", evidence: "15mm" },
    "N1.composition": { value: "Đặc", source: "model", evidence: "solid" },
    "N1.echogenicity": { value: "Rất giảm âm", source: "model", evidence: "hypo" },
    "N1.shape": { value: "Song song", source: "model", evidence: "parallel" },
    "N1.margin": { value: "Không đều", source: "model", evidence: "irregular" },
    "N1.echogenic_foci": { value: "Vi vôi hóa", source: "model", evidence: "microcalc" },
    "N1.dictated_classification": { value: "TR5", source: "physician", evidence: "TR5" },
    conclusion: {
      value: "Hình ảnh nhân đặc rất giảm âm thùy phải nghi ngờ ác tính (ACR TI-RADS 5).",
      source: "physician",
      evidence: "conclusion",
    },
  },
  proposals: {},
  transcript: "Bác sĩ đọc siêu âm...",
  extraction_stale: false,
  validation_revision: 5,
  reviewed_revision: 5,
  warnings: [],
  error: "",
  notice: "",
  assessments: { N1: "TR5" },
  samples: [],
  completed: ["N1"],
  reference: "",
  pending: [],
  text: "",
  json: "{}",
};

it("renders A4 report with Template_Sieu_Am_Tuyen_Giap structure and clinical sections", () => {
  render(<ReportA4 state={mockSnapshot} />);

  // Title
  expect(
    screen.getByRole("heading", { name: /PHIẾU KẾT QUẢ SIÊU ÂM TUYẾN GIÁP/i }),
  ).toBeDefined();

  // Template subtitle
  expect(
    screen.getAllByText(/Template_Sieu_Am_Tuyen_Giap/i).length,
  ).toBeGreaterThan(0);

  // Patient Info
  expect(screen.getByText("TRẦN THỊ MAI")).toBeDefined();
  expect(screen.getByText("PID-9999")).toBeDefined();
  expect(screen.getByText("DEMO-CASE-123")).toBeDefined();

  // Section I: Description
  expect(screen.getByText(/I\. MÔ TẢ HÌNH ẢNH SIÊU ÂM/i)).toBeDefined();
  expect(screen.getByText(/Yếu tố nguy cơ & tiền sử/i)).toBeDefined();
  expect(screen.getByText(/6 - 15 MHz/i)).toBeDefined();
  expect(screen.getByText(/Thùy phải:/i)).toBeDefined();
  expect(screen.getByText(/Thùy trái:/i)).toBeDefined();

  // Nodule details
  expect(screen.getByText(/Tổn thương N1:/i)).toBeDefined();
  expect(screen.getAllByText(/TR5/i).length).toBeGreaterThan(0);

  // Section II: Conclusion & Recommendation
  expect(screen.getByText(/II\. KẾT LUẬN & KHUYẾN NGHỊ/i)).toBeDefined();
  expect(screen.getByText(/FNA/i)).toBeDefined();

  // Doctor signature
  expect(
    screen.getAllByText(/BS\.\s*Nguyễn Văn A/i).length,
  ).toBeGreaterThan(0);

  // Lymph nodes - single unified field, no hardcoded unilateral fake line
  expect(screen.getByText(/Hạch cổ hai bên:/i)).toBeDefined();
  expect(screen.queryByText(/Hạch cổ trái: Hiện không thấy hạch bệnh lý/i)).toBeNull();
});


it("correctly parses archived record and renders A4 report via data prop", () => {
  const archivedItem = {
    key: "arch:1",
    case_id: "DEMO-ARCH-77",
    revision: "3",
    created_at: "2026-11-03T10:00:00",
    time: "10:00 · 03/11/2026",
    patient: "BỆNH NHÂN THỬ NGHIỆM",
    physician: "BS. Chuyên Khoa Tuyến Giáp",
    pid: "PID-7777",
    text: "PID: PID-7777\nNội dung văn bản thuần",
    json: JSON.stringify({
      case_id: "DEMO-ARCH-77",
      report_revision: 3,
      patient_pid: "PID-7777",
      fields: {
        "N1.location": { value: "Thùy trái 1/3 trên", source: "physician", evidence: "" },
        "N1.size_mm": { value: "8 x 9 x 10", source: "physician", evidence: "" },
        "N1.composition": { value: "Nang", source: "physician", evidence: "" },
        "N1.echogenicity": { value: "Trống âm", source: "physician", evidence: "" },
        "N1.shape": { value: "Rộng hơn cao", source: "physician", evidence: "" },
        "N1.margin": { value: "Nhẵn", source: "physician", evidence: "" },
        "N1.dictated_classification": { value: "TR1", source: "physician", evidence: "" },
      },
      simulated_assessments: { N1: "TR1" },
    }),
    note: "",
    deleted: "0",
  };

  const parsedData = parseArchivedReport(archivedItem);
  expect(parsedData.case_id).toBe("DEMO-ARCH-77");
  expect(parsedData.pid).toBe("PID-7777");
  expect(parsedData.patient).toBe("BỆNH NHÂN THỬ NGHIỆM");
  expect(parsedData.physician).toBe("BS. Chuyên Khoa Tuyến Giáp");
  expect(parsedData.fields?.["N1.location"]?.value).toBe("Thùy trái 1/3 trên");

  render(<ReportA4 data={parsedData} />);

  expect(screen.getByText("BỆNH NHÂN THỬ NGHIỆM")).toBeDefined();
  expect(screen.getAllByText("BS. Chuyên Khoa Tuyến Giáp").length).toBeGreaterThan(0);
  expect(screen.getByText("DEMO-ARCH-77")).toBeDefined();
  expect(screen.getByText(/Tổn thương N1:/i)).toBeDefined();
  expect(screen.getAllByText(/TR1/i).length).toBeGreaterThan(0);
});

it("handles fallback gracefully when archived JSON is empty or missing fields", () => {
  const fallbackItem = {
    key: "arch:fallback",
    case_id: "DEMO-FALLBACK",
    revision: "1",
    created_at: "",
    time: "09:00",
    patient: "TRẦN THỊ MAI",
    physician: "BS. Nguyễn Văn A",
    pid: "PID-FALLBACK",
    text: "Mô tả siêu âm tự do không qua trích xuất cấu trúc",
    json: "{}",
    note: "",
    deleted: "0",
  };

  const parsed = parseArchivedReport(fallbackItem);
  render(<ReportA4 data={parsed} />);

  expect(screen.getByText("DEMO-FALLBACK")).toBeDefined();
  expect(screen.getByText("PID-FALLBACK")).toBeDefined();
  expect(screen.getByText(/Mô tả siêu âm tự do không qua trích xuất cấu trúc/i)).toBeDefined();
});


it("paginates into multiple A4 sheets when findings exceed 1 page", () => {
  const multiNoduleSnapshot = {
    ...mockSnapshot,
    fields: {
      ...mockSnapshot.fields,
      "N2.location": { value: "Thùy phải 1/3 giữa", source: "model", evidence: "" },
      "N2.size_mm": { value: "11 x 10 x 9", source: "model", evidence: "" },
      "N2.composition": { value: "Hỗn hợp", source: "model", evidence: "" },
      "N2.echogenicity": { value: "Đồng âm", source: "model", evidence: "" },
      "N2.shape": { value: "Rộng hơn cao", source: "model", evidence: "" },
      "N2.margin": { value: "Đều", source: "model", evidence: "" },
      "N2.dictated_classification": { value: "TR3", source: "physician", evidence: "" },
      "N3.location": { value: "Thùy trái 1/3 dưới", source: "model", evidence: "" },
      "N3.size_mm": { value: "18 x 14 x 16", source: "model", evidence: "" },
      "N3.composition": { value: "Đặc", source: "model", evidence: "" },
      "N3.echogenicity": { value: "Giảm âm", source: "model", evidence: "" },
      "N3.shape": { value: "Song song", source: "model", evidence: "" },
      "N3.margin": { value: "Không đều", source: "model", evidence: "" },
      "N3.dictated_classification": { value: "TR4", source: "physician", evidence: "" },
    },
    assessments: { N1: "TR5", N2: "TR3", N3: "TR4" },
  };

  render(<ReportA4 state={multiNoduleSnapshot} />);

  // Should render both Page 1 and Page 2
  expect(screen.getAllByText(/Trang 1 \/ 2/i).length).toBeGreaterThan(0);
  expect(screen.getAllByText(/Trang 2 \/ 2/i).length).toBeGreaterThan(0);

  // Page 1 has Section I description and nodules
  expect(screen.getByText(/I\. MÔ TẢ HÌNH ẢNH SIÊU ÂM/i)).toBeDefined();
  expect(screen.getByText(/Tổn thương N1:/i)).toBeDefined();
  expect(screen.getByText(/Tổn thương N2:/i)).toBeDefined();
  expect(screen.getByText(/Tổn thương N3:/i)).toBeDefined();

  // Page 2 has TI-RADS summary table, Section II and Signatures
  expect(screen.getByText(/II\. KẾT LUẬN & KHUYẾN NGHỊ/i)).toBeDefined();
  expect(screen.getAllByText(/BÁC SĨ SIÊU ÂM/i).length).toBeGreaterThan(0);

  // Removed elements: no redundant continued title or footer stamps on Page 2
  expect(screen.queryByText(/PHIẾU KẾT QUẢ SIÊU ÂM TUYẾN GIÁP \(TIẾP THEO\)/i)).toBeNull();
  expect(screen.queryByText(/Phiếu kết quả điện tử theo mẫu/i)).toBeNull();
});

it('supports inline click-to-edit on A4 sheet and calls onEdit', async () => {
  let editedPath = '';
  let editedVal = '';
  const onEdit = (path: string, val: string) => {
    editedPath = path;
    editedVal = val;
  };

  const { fireEvent } = await import('@testing-library/react');
  render(<ReportA4 state={mockSnapshot} onEdit={onEdit} />);

  // Should display physician-edited indicator for N1.dictated_classification or conclusion
  expect(screen.getAllByTitle(/Bác sĩ đã sửa/i).length).toBeGreaterThan(0);

  // Click on N1 size
  const sizeField = screen.getByTitle(/Nhấp để sửa trực tiếp: kích thước/i);
  expect(sizeField).toBeDefined();
  fireEvent.click(sizeField);

  // Editor should be open with input
  const input = screen.getByDisplayValue('15');
  expect(input).toBeDefined();

  // Change input and save
  fireEvent.change(input, { target: { value: '22' } });
  const saveBtn = screen.getByTitle(/Lưu/i);
  fireEvent.click(saveBtn);

  expect(editedPath).toBe('N1.size_mm');
  expect(editedVal).toBe('22');
});

it('displays missing data warning tag and allows quick inline completion', async () => {
  let editedPath = '';
  let editedVal = '';
  const onEdit = (path: string, val: string) => {
    editedPath = path;
    editedVal = val;
  };

  const incompleteSnapshot: Snapshot = {
    ...mockSnapshot,
    fields: {
      ...mockSnapshot.fields,
      'N1.size_mm': { value: '', source: 'model', evidence: '' },
    },
  };

  const { fireEvent } = await import('@testing-library/react');
  render(<ReportA4 state={incompleteSnapshot} onEdit={onEdit} />);

  // Should show missing tag
  const missingTag = screen.getByText(/Chưa có kích thước/i);
  expect(missingTag).toBeDefined();

  // Click missing tag to input value
  fireEvent.click(missingTag);
  const input = screen.getByRole('textbox');
  fireEvent.change(input, { target: { value: '18' } });
  const saveBtn = screen.getByTitle(/Lưu/i);
  fireEvent.click(saveBtn);

  expect(editedPath).toBe('N1.size_mm');
  expect(editedVal).toBe('18');
});

it('suppresses missing tags when acknowledgedPending is true', () => {
  const incompleteSnapshot: Snapshot = {
    ...mockSnapshot,
    fields: {
      ...mockSnapshot.fields,
      'N1.size_mm': { value: '', source: 'model', evidence: '' },
    },
  };

  render(<ReportA4 state={incompleteSnapshot} acknowledgedPending={true} />);

  // Should NOT show missing tag
  expect(screen.queryByText(/Chưa có kích thước/i)).toBeNull();
});
