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
