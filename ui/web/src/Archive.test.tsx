// @vitest-environment jsdom
import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
} from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import Archive from "./Archive";
import { EditProvider } from "./edits";
import { request } from "./api";

vi.mock("./api", () => ({ request: vi.fn(), download: vi.fn() }));
afterEach(() => {
  cleanup();
  vi.resetAllMocks();
});

it("keeps unsaved notes and selected report when changing a filter after save failure", async () => {
  vi.mocked(request).mockResolvedValueOnce([
    {
      key: "qa:1",
      pid: "QA",
      case_id: "DEMO-QA",
      revision: "1",
      created_at: "2026-11-03T12:00:00",
      time: "12:00",
      patient: "Synthetic",
      physician: "Demo",
      text: "Synthetic report",
      json: "{}",
      note: "",
      deleted: "0",
    },
  ]);
  render(
    <EditProvider>
      <Archive />
    </EditProvider>,
  );
  const open = await screen.findByText("Xem báo cáo");
  await act(async () => {
    fireEvent.click(open);
  });
  fireEvent.change(screen.getByLabelText("Ghi chú nội bộ"), {
    target: { value: "Unsaved note" },
  });
  vi.mocked(request).mockRejectedValue(new Error("Storage unavailable"));
  await act(async () => {
    fireEvent.change(screen.getByLabelText("Thư mục"), {
      target: { value: "1" },
    });
  });
  expect(
    (screen.getByLabelText("Ghi chú nội bộ") as HTMLTextAreaElement).value,
  ).toBe("Unsaved note");
  expect((screen.getByLabelText("Thư mục") as HTMLSelectElement).value).toBe(
    "0",
  );
});


it("renders A4 report and action buttons when selecting an archived report", async () => {
  const jsonReport = JSON.stringify({
    case_id: "DEMO-CASE-88",
    report_revision: 2,
    patient_pid: "PID-8888",
    fields: {
      "N1.location": { value: "Thùy phải 1/3 dưới", source: "model", evidence: "" },
      "N1.size_mm": { value: "12", source: "model", evidence: "" },
      "N1.composition": { value: "Đặc", source: "model", evidence: "" },
      "N1.echogenicity": { value: "Giảm âm", source: "model", evidence: "" },
      "N1.shape": { value: "Song song", source: "model", evidence: "" },
      "N1.margin": { value: "Đều", source: "model", evidence: "" },
      "N1.dictated_classification": { value: "TR4", source: "physician", evidence: "" },
    },
    simulated_assessments: { N1: "TR4" },
  });

  vi.mocked(request).mockResolvedValueOnce([
    {
      key: "demo:88",
      pid: "PID-8888",
      case_id: "DEMO-CASE-88",
      revision: "2",
      created_at: "2026-11-03T14:30:00",
      time: "14:30 · 03/11/2026",
      patient: "TRẦN THỊ MAI",
      physician: "BS. Nguyễn Văn A",
      text: "PID: PID-8888\nBáo cáo siêu âm...",
      json: jsonReport,
      note: "Ghi chú mẫu",
      deleted: "0",
    },
  ]);

  render(
    <EditProvider>
      <Archive />
    </EditProvider>,
  );

  const open = await screen.findByText("Xem báo cáo");
  await act(async () => {
    fireEvent.click(open);
  });

  // Verify A4 report title and sections are rendered
  expect(
    screen.getByRole("heading", { name: /PHIẾU KẾT QUẢ SIÊU ÂM TUYẾN GIÁP/i }),
  ).toBeDefined();
  expect(screen.getAllByText(/PID-8888/).length).toBeGreaterThan(0);
  expect(screen.getAllByText(/DEMO-CASE-88/).length).toBeGreaterThan(0);
  expect(screen.getByText(/In phiếu A4/i)).toBeDefined();
  expect(screen.getByText(/Tải PDF/i)).toBeDefined();
  expect(screen.queryByText(/Tải TXT/i)).toBeNull();
  expect(screen.queryByText(/Tải JSON/i)).toBeNull();
  expect(screen.getByText(/Tổn thương N1:/i)).toBeDefined();
  expect(screen.queryByText(/Văn bản TXT/i)).toBeNull();
  expect(screen.queryByText(/Dữ liệu JSON/i)).toBeNull();

  // Verify close button closes the report viewer
  const closeBtn = screen.getByRole("button", { name: /Đóng/i });
  await act(async () => {
    fireEvent.click(closeBtn);
  });
  expect(
    screen.queryByRole("heading", { name: /PHIẾU KẾT QUẢ SIÊU ÂM TUYẾN GIÁP/i }),
  ).toBeNull();
});
