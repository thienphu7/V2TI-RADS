// @vitest-environment jsdom
import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
} from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import Workspace from "./Workspace";
import { EditProvider } from "./edits";
import type { Config, Snapshot } from "./types";
import { triggerPdfDownload } from "./api";
vi.mock("./api", () => ({ triggerPdfDownload: vi.fn(), download: vi.fn() }));
beforeEach(() => {
  Element.prototype.scrollIntoView = vi.fn();
});
afterEach(() => {
  cleanup();
  vi.clearAllMocks();
  vi.useRealTimers();
});
const config: Config = {
  scenarios: { A: "Demo" },
  benchmarks: [],
  templates: ["Khảo sát tuyến giáp"],
  features: ["location", "composition", "dictated_classification"],
  labels: {
    location: "Vị trí",
    composition: "Thành phần",
    dictated_classification: "Phân loại bác sĩ đọc",
  },
};
const state: Snapshot = {
  session_id: "layout-session",
  case_id: "DEMO-TEST",
  revision: 2,
  sequence: 1,
  status: "finished",
  scenario: "A",
  benchmark_id: null,
  pid: "SYNTHETIC",
  template: config.templates[0],
  saved_revision: null,
  fields: {
    "N1.location": { value: "Thùy phải", source: "asr", evidence: "" },
    "N1.composition": { value: "Đặc", source: "asr", evidence: "" },
    "N1.dictated_classification": { value: "TR4", source: "asr", evidence: "" },
    "N2.location": { value: "Thùy trái", source: "asr", evidence: "" },
  },
  proposals: {},
  transcript: "Synthetic replay",
  extraction_stale: false,
  validation_revision: 2,
  reviewed_revision: 2,
  warnings: [],
  error: "",
  notice: "",
  assessments: { N1: "TR4" },
  samples: [],
  completed: ["N1"],
  reference: "Reference",
  pending: ["N2.composition"],
  text: "",
  json: "{}",
};
function mount(send = vi.fn().mockResolvedValue(state)) {
  render(
    <EditProvider>
      <Workspace state={state} config={config} send={send} busy={false} />
    </EditProvider>,
  );
  return send;
}
it("removes global editing shortcuts while preserving per-field editing and both classifications", () => {
  mount();
  expect(screen.queryByRole("button", { name: /Chỉnh sửa nhanh/ })).toBeNull();
  fireEvent.keyDown(window, { key: "F2" });
  expect(screen.queryByRole("radiogroup")).toBeNull();
  expect(
    screen.getByRole("button", { name: /Phân loại bác sĩ đọc: TR4/ }),
  ).toBeTruthy();
  expect(screen.getByText("Đánh giá hệ thống (ACR TI-RADS)")).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: /Thành phần: Đặc/ }));
  expect(screen.getByRole("radiogroup", { name: "Thành phần" })).toBeTruthy();
});
it("navigates pending fields across nodules and opens the local chooser", async () => {
  vi.useFakeTimers();
  mount();
  await act(async () => {
    fireEvent.click(
      screen.getByRole("button", { name: /N2 · Thành phần Bổ sung/ }),
    );
  });
  await act(async () => {
    vi.advanceTimersByTime(70);
  });
  expect(screen.getByRole("radiogroup", { name: "Thành phần" })).toBeTruthy();
  expect((screen.getByLabelText("Vị trí") as HTMLInputElement).value).toBe(
    "Thùy trái",
  );
  vi.useRealTimers();
});
it("exports only after successful flush and uses the returned reviewed revision", async () => {
  vi.mocked(triggerPdfDownload).mockImplementation(() => {
    expect(document.querySelector(".a4-sheet")).not.toBeNull();
  });
  const send = mount(vi.fn().mockResolvedValue({ ...state, revision: 3 }));
  await act(async () => {
    fireEvent.click(screen.getByRole("button", { name: "Tải PDF" }));
  });
  expect(send).toHaveBeenCalledWith({ kind: "review" });
  expect(triggerPdfDownload).toHaveBeenCalledWith(state.case_id, 3);
});
it("blocks export on failed input save and keeps text and preview hidden", async () => {
  const send = mount(vi.fn().mockResolvedValue(null));
  fireEvent.change(screen.getByLabelText("Vị trí"), {
    target: { value: "Mô tả sửa" },
  });
  await act(async () => {
    fireEvent.click(screen.getByRole("button", { name: "Tải PDF" }));
  });
  expect(send).toHaveBeenCalledWith({
    kind: "edit",
    path: "N1.location",
    value: "Mô tả sửa",
  });
  expect(send).not.toHaveBeenCalledWith({ kind: "review" });
  expect(triggerPdfDownload).not.toHaveBeenCalled();
  expect(document.querySelector(".export-panel")).toBeNull();
  expect((screen.getByLabelText("Vị trí") as HTMLInputElement).value).toBe(
    "Mô tả sửa",
  );
});

it("hides redundant foot-pedal bar when PACS mode is active and avoids duplicate title subtitles", () => {
  const { unmount } = render(
    <EditProvider>
      <Workspace state={state} config={config} send={vi.fn()} busy={false} pacsMode={false} />
    </EditProvider>,
  );
  expect(document.querySelector(".foot-pedal-bar")).not.toBeNull();
  expect(screen.getByText("Bản nháp báo cáo")).toBeTruthy();
  expect(screen.queryByText("Mô tả tổn thương & đối chiếu TI-RADS")).toBeNull();
  unmount();

  render(
    <EditProvider>
      <Workspace state={state} config={config} send={vi.fn()} busy={false} pacsMode={true} />
    </EditProvider>,
  );
  expect(document.querySelector(".pacs-sidecar-banner")).not.toBeNull();
  expect(document.querySelector(".foot-pedal-bar")).toBeNull();
});
