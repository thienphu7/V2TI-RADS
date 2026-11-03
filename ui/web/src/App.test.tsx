// @vitest-environment jsdom
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import App from "./App";
import { EditProvider } from "./edits";
import { request } from "./api";
import type { Config, Snapshot } from "./types";

vi.mock("./api", () => ({ request: vi.fn(), download: vi.fn() }));

beforeEach(() => {
  window.matchMedia = vi.fn().mockImplementation((query) => ({
    matches: false,
    media: query,
    onchange: null,
    addListener: vi.fn(),
    removeListener: vi.fn(),
    addEventListener: vi.fn(),
    removeEventListener: vi.fn(),
    dispatchEvent: vi.fn(),
  }));
});

afterEach(() => {
  cleanup();
  vi.resetAllMocks();
  localStorage.clear();
  sessionStorage.clear();
});

const mockConfig: Config = {
  scenarios: { A: "Bình thường" },
  benchmarks: [],
  templates: ["Khảo sát tuyến giáp"],
  features: [],
  labels: { composition: "Thành phần" },
};

const mockSnapshot: Snapshot = {
  session_id: "s1",
  case_id: "DEMO-CASE",
  pid: "PID123",
  scenario: "A",
  benchmark_id: null,
  template: "Khảo sát tuyến giáp",
  status: "idle",
  revision: 1,
  saved_revision: 0,
  sequence: 0,
  fields: {},
  proposals: {},
  transcript: "",
  extraction_stale: false,
  validation_revision: null,
  reviewed_revision: null,
  warnings: [],
  error: "",
  notice: "",
  assessments: {},
  samples: [],
  completed: [],
  reference: "",
  pending: [],
  text: "",
  json: "{}",
};

it("renders collapsible sidebar and allows toggling and switching pages", async () => {
  vi.mocked(request).mockImplementation(async (path) => {
    if (path === "/config") return mockConfig;
    if (path === "/sessions") return mockSnapshot;
    if (path === "/reports") return [];
    return {};
  });

  render(
    <EditProvider>
      <App />
    </EditProvider>,
  );

  const heading = await screen.findByRole("heading", {
    name: "Siêu âm tuyến giáp",
  });
  expect(heading).toBeDefined();

  const sidebar = document.querySelector(".app-sidebar");
  expect(sidebar).toBeDefined();

  const workspaceBtn = screen.getByTitle(/Đang thăm khám/i);
  const archiveBtn = screen.getByTitle(/Lưu trữ/i);
  expect(workspaceBtn).toBeDefined();
  expect(archiveBtn).toBeDefined();

  const toggleBtn = screen.getByTitle(
    /thu gọn thanh điều hướng|mở rộng thanh điều hướng/i,
  );
  expect(toggleBtn).toBeDefined();

  const isInitiallyCollapsed = sidebar?.classList.contains("collapsed");
  await act(async () => {
    fireEvent.click(toggleBtn);
  });
  expect(sidebar?.classList.contains("collapsed")).toBe(!isInitiallyCollapsed);

  await act(async () => {
    fireEvent.click(archiveBtn);
  });
  expect(
    screen.getByRole("button", { name: /trở lại thăm khám/i }),
  ).toBeDefined();
});

it("allows toggling Medical Dark Mode and PACS Sidecar Mode", async () => {
  vi.mocked(request).mockImplementation(async (path) => {
    if (path === "/config") return mockConfig;
    if (path.startsWith("/sessions")) return mockSnapshot;
    return {};
  });

  render(
    <EditProvider>
      <App />
    </EditProvider>,
  );

  await screen.findByRole("heading", { name: "Siêu âm tuyến giáp" });
  const appShell = document.querySelector(".app-shell");
  expect(appShell?.getAttribute("data-theme")).toBe("light");

  // Toggle Dark Mode
  const themeBtn = screen.getByLabelText(/đổi giao diện sáng\/tối/i);
  await act(async () => {
    fireEvent.click(themeBtn);
  });
  expect(appShell?.getAttribute("data-theme")).toBe("dark");

  // Toggle PACS Mode
  const pacsBtn = screen.getByRole("button", { name: /Chế độ PACS/i });
  await act(async () => {
    fireEvent.click(pacsBtn);
  });
  expect(appShell?.getAttribute("data-pacs-mode")).toBe("true");
});
