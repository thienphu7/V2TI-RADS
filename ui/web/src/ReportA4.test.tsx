// @vitest-environment jsdom
import { render, screen } from "@testing-library/react";
import { expect, it } from "vitest";
import ReportA4 from "./ReportA4";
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
    screen.getAllByText(/ThS\. BS\. Nguyễn Văn A/i).length,
  ).toBeGreaterThan(0);
});
