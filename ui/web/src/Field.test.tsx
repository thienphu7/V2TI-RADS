// @vitest-environment jsdom
import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
} from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import Field from "./Field";
import { EditProvider, useEdits } from "./edits";

afterEach(cleanup);

it("retains newer typing when the preceding save finishes", async () => {
  let finish!: (ok: boolean) => void;
  const save = vi.fn(
    () =>
      new Promise<boolean>((resolve) => {
        finish = resolve;
      }),
  );
  render(
    <EditProvider>
      <Field label="Size" value="15" save={save} />
    </EditProvider>,
  );
  const input = screen.getByLabelText("Size") as HTMLInputElement;
  fireEvent.change(input, { target: { value: "20" } });
  fireEvent.blur(input);
  fireEvent.change(input, { target: { value: "25" } });
  await act(async () => finish(true));
  expect(input.value).toBe("25");
  expect(screen.getByText("Chưa lưu")).toBeTruthy();
});

it("blocks completion on failed save and keeps the edit available for retry", async () => {
  const save = vi.fn().mockResolvedValueOnce(false).mockResolvedValueOnce(true);
  const complete = vi.fn();
  function Completion() {
    const edits = useEdits();
    return (
      <button
        onClick={async () => {
          if (await edits.flush()) complete();
        }}
      >
        Complete
      </button>
    );
  }
  render(
    <EditProvider>
      <Field label="Size" value="15" save={save} />
      <Completion />
    </EditProvider>,
  );
  const input = screen.getByLabelText("Size") as HTMLInputElement;
  fireEvent.change(input, { target: { value: "20" } });
  await act(async () => {
    fireEvent.click(screen.getByText("Complete"));
  });
  expect(complete).not.toHaveBeenCalled();
  expect(input.value).toBe("20");
  await act(async () => {
    fireEvent.click(screen.getByText("Complete"));
  });
  expect(complete).toHaveBeenCalledOnce();
});

it("renders clickable ACR chips when options are provided and saves selected value", async () => {
  const save = vi.fn().mockResolvedValue(true);
  const options = [
    { label: "Đặc", value: "Đặc", points: "+2" },
    { label: "Hỗn hợp", value: "Hỗn hợp nang và đặc", points: "+1" },
    { label: "Nang", value: "Nang hoàn toàn", points: "0" },
  ];

  render(
    <EditProvider>
      <Field
        label="Thành phần"
        value="Đặc"
        save={save}
        options={options}
      />
    </EditProvider>,
  );

  // Check chips are rendered
  expect(screen.getByText("Đặc")).toBeTruthy();
  expect(screen.getByText("+2")).toBeTruthy();
  expect(screen.getByText("Hỗn hợp")).toBeTruthy();
  expect(screen.getByText("Nang")).toBeTruthy();

  // Click on "Hỗn hợp" chip
  const mixedChip = screen.getByRole("radio", { name: /Hỗn hợp/i });
  await act(async () => {
    fireEvent.click(mixedChip);
  });

  expect(save).toHaveBeenCalledWith("Hỗn hợp nang và đặc");
});
