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
import userEvent from "@testing-library/user-event";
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

it("renders compact minimal badge by default, expands chips on click, and saves selected value", async () => {
  const save = vi.fn().mockResolvedValue(true);
  const options = [
    { label: "Đặc", value: "Đặc", points: "+2" },
    { label: "Hỗn hợp", value: "Hỗn hợp nang và đặc", points: "+1" },
    { label: "Nang", value: "Nang hoàn toàn", points: "0" },
  ];

  render(
    <EditProvider>
      <Field label="Thành phần" value="Đặc" save={save} options={options} />
    </EditProvider>,
  );

  // In default compact mode: summary badge is rendered with current value and points
  expect(screen.getByText("Đặc")).toBeTruthy();
  expect(screen.getByText("+2")).toBeTruthy();
  expect(screen.queryByRole("radio", { name: /Hỗn hợp/i })).toBeNull();

  // Click on the summary badge to expand chips locally
  const summaryBtn = screen.getByRole("button", { name: /Đặc/i });
  await act(async () => {
    fireEvent.click(summaryBtn);
  });

  // Now chips are expanded
  expect(screen.getByRole("radio", { name: /Hỗn hợp/i })).toBeTruthy();
  expect(screen.getByRole("radio", { name: /Nang/i })).toBeTruthy();

  // Click on "Hỗn hợp" chip
  const mixedChip = screen.getByRole("radio", { name: /Hỗn hợp/i });
  await act(async () => {
    fireEvent.click(mixedChip);
  });

  expect(save).toHaveBeenCalledWith("Hỗn hợp nang và đặc");
});

it("opens only one chooser and closes it with Escape without saving", async () => {
  const save = vi.fn().mockResolvedValue(true);
  render(
    <EditProvider>
      <Field
        label="Thành phần"
        value="Đặc"
        options={["Đặc", "Nang"]}
        save={save}
      />
      <Field
        label="Bờ"
        value="Nhẵn"
        options={["Nhẵn", "Không đều"]}
        save={save}
      />
    </EditProvider>,
  );
  fireEvent.click(screen.getByRole("button", { name: /Đặc/ }));
  expect(screen.getByRole("radiogroup", { name: "Thành phần" })).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: /Nhẵn/ }));
  expect(screen.queryByRole("radiogroup", { name: "Thành phần" })).toBeNull();
  expect(screen.getByRole("radiogroup", { name: "Bờ" })).toBeTruthy();
  fireEvent.keyDown(document, { key: "Escape" });
  expect(screen.queryByRole("radiogroup")).toBeNull();
  expect(save).not.toHaveBeenCalled();
});

it("retains a failed option edit and blocks flush until retry succeeds", async () => {
  const save = vi
    .fn()
    .mockResolvedValueOnce(false)
    .mockResolvedValueOnce(false)
    .mockResolvedValue(true);
  const complete = vi.fn();
  function Complete() {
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
      <Field
        label="Thành phần"
        value="Đặc"
        options={["Đặc", "Nang"]}
        save={save}
      />
      <Complete />
    </EditProvider>,
  );
  fireEvent.click(screen.getByRole("button", { name: /Đặc/ }));
  await act(async () => {
    fireEvent.click(screen.getByRole("radio", { name: "Nang" }));
  });
  fireEvent.keyDown(document, { key: "Escape" });
  await act(async () => {
    fireEvent.click(screen.getByText("Complete"));
  });
  expect(complete).not.toHaveBeenCalled();
  expect(screen.getByRole("button", { name: /Nang/ })).toBeTruthy();
  await act(async () => {
    fireEvent.click(screen.getByText("Chưa lưu · Thử lại"));
  });
  await act(async () => {
    fireEvent.click(screen.getByText("Complete"));
  });
  expect(complete).toHaveBeenCalledOnce();
});

it("closes on outside pointer interaction without discarding custom text", async () => {
  const save = vi.fn().mockResolvedValue(false);
  render(
    <EditProvider>
      <Field label="Bờ" value="Nhẵn" options={["Nhẵn"]} save={save} />
      <button>Outside</button>
    </EditProvider>,
  );
  fireEvent.click(screen.getByRole("button", { name: /Nhẵn/ }));
  fireEvent.click(screen.getByRole("button", { name: "Tự nhập" }));
  fireEvent.change(screen.getByRole("textbox"), {
    target: { value: "Mô tả riêng" },
  });
  fireEvent.pointerDown(screen.getByText("Outside"));
  expect(screen.queryByRole("radiogroup")).toBeNull();
  expect(screen.getByRole("button", { name: /Mô tả riêng/ })).toBeTruthy();
});

it("does not steal focus when an option save finishes after moving to another field", async () => {
  let finish!: (ok: boolean) => void;
  const save = vi.fn(
    () =>
      new Promise<boolean>((resolve) => {
        finish = resolve;
      }),
  );
  const user = userEvent.setup();
  render(
    <EditProvider>
      <Field
        label="Thành phần"
        value="Đặc"
        options={["Đặc", "Nang"]}
        save={save}
      />
      <Field label="Vị trí" value="" save={vi.fn().mockResolvedValue(true)} />
    </EditProvider>,
  );
  await user.click(screen.getByRole("button", { name: /Thành phần: Đặc/ }));
  await user.click(screen.getByRole("radio", { name: "Nang" }));
  await user.click(screen.getByLabelText("Vị trí"));
  await act(async () => finish(true));
  expect(document.activeElement).toBe(screen.getByLabelText("Vị trí"));
});

it("honors an option click while custom text is saving on blur", async () => {
  let finish!: (ok: boolean) => void;
  const save = vi
    .fn()
    .mockImplementationOnce(
      () =>
        new Promise<boolean>((resolve) => {
          finish = resolve;
        }),
    )
    .mockResolvedValue(true);
  const user = userEvent.setup();
  render(
    <EditProvider>
      <Field
        label="Thành phần"
        value="Đặc"
        options={["Đặc", "Nang"]}
        save={save}
      />
    </EditProvider>,
  );
  await user.click(screen.getByRole("button", { name: /Thành phần: Đặc/ }));
  await user.click(screen.getByRole("button", { name: "Tự nhập" }));
  await user.type(screen.getByRole("textbox"), "Mô tả riêng");
  await user.click(screen.getByRole("radio", { name: "Nang" }));
  await act(async () => finish(true));
  expect(save).toHaveBeenLastCalledWith("Nang");
});
