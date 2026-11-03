// @vitest-environment jsdom
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import Recorder from "./Recorder";
import type { Snapshot } from "./types";

afterEach(() => {
  cleanup();
});

const mockState: Snapshot = {
  session_id: "s-1",
  case_id: "CASE-1",
  pid: "PID-1",
  scenario: "A",
  benchmark_id: null,
  template: "Mẫu chuẩn",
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
  samples: [{ id: "N1", text: "Nhân thùy phải 15mm" }],
  completed: [],
  reference: "",
  pending: [],
  text: "",
  json: "",
};

it("does not render waveform box when idle, stopped, or finished", () => {
  const send = vi.fn();

  // Idle state
  const { rerender } = render(<Recorder state={mockState} send={send} blocked={false} />);
  expect(document.querySelector(".waveform")).toBeNull();

  // Stopped state
  rerender(
    <Recorder
      state={{ ...mockState, status: "stopped" }}
      send={send}
      blocked={false}
    />
  );
  expect(document.querySelector(".waveform")).toBeNull();

  // Finished state
  rerender(
    <Recorder
      state={{ ...mockState, status: "finished" }}
      send={send}
      blocked={false}
    />
  );
  expect(document.querySelector(".waveform")).toBeNull();
});

it("renders active waveform box only when recording or paused", () => {
  const send = vi.fn();

  // Recording state
  const { rerender } = render(
    <Recorder
      state={{ ...mockState, status: "recording" }}
      send={send}
      blocked={false}
    />
  );
  const activeWave = document.querySelector(".waveform.active");
  expect(activeWave).not.toBeNull();
  expect(activeWave?.getAttribute("aria-label")).toContain("Sóng âm đang ghi nhận");

  // Paused state
  rerender(
    <Recorder
      state={{ ...mockState, status: "paused" }}
      send={send}
      blocked={false}
    />
  );
  const pausedWave = document.querySelector(".waveform.paused");
  expect(pausedWave).not.toBeNull();
});
