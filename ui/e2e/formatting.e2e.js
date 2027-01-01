// A section edited and formatted, signed and printed: the same on the screen, on the printed sheet and in
// the patient's history, and still there when the case is opened again.
import { LUNG_NODULE, NODULE, expect, finish, openCase, test } from "./app.js";

const CASES = {
  "TI-RADS": { line: NODULE, options: {} },
  "Lung-RADS": { line: LUNG_NODULE, options: { form: "lungrads-2022", template: "lungrads-nodule", diagnosis: "Tầm soát" } },
};

/** Writes the conclusion the way a physician does. */
async function write(page) {
  await page.locator(".sec-conclusion").getByRole("button", { name: "Sửa" }).click();
  const box = page.getByRole("textbox", { name: "Nội dung KẾT LUẬN" });
  await expect(box).toBeFocused();
  const { keyboard } = page;
  await keyboard.press("Control+a");
  await keyboard.press("Control+b");
  await keyboard.type("Nhân giáp ");
  for (const key of ["b", "i", "u"]) await keyboard.press(`Control+${key}`);
  await keyboard.type("thùy phải");
  for (const key of ["i", "u"]) await keyboard.press(`Control+${key}`);
  await keyboard.press("Enter");
  await page.getByRole("button", { name: "Danh sách số" }).click();
  await keyboard.type("Theo dõi");
  await keyboard.press("Enter");
  await keyboard.press("Tab");
  await page.getByRole("button", { name: "Danh sách dấu chấm" }).click();
  await keyboard.type("sau 6 tháng");
  await keyboard.press("Enter");
  await keyboard.press("Shift+Tab");
  await page.getByRole("button", { name: "Danh sách số" }).click();
  await keyboard.type("Siêu âm lại");
  await keyboard.press("Control+Enter");
  await expect(page.locator(".sec-conclusion strong")).toHaveText("Nhân giáp ");
}

/** The lines drawn inside `box`, with their formatting and how far they are set in. */
const drawn = (box) => box.locator(".line").evaluateAll((lines) => lines.map((l) => ({
  text: l.textContent,
  bold: [...l.querySelectorAll("strong")].map((e) => e.textContent).join(""),
  italic: [...l.querySelectorAll("em")].map((e) => e.textContent).join(""),
  underline: [...l.querySelectorAll("u")].map((e) => e.textContent).join(""),
  inset: parseFloat(getComputedStyle(l).paddingLeft) > 0,
})));
const plain = (text, inset = false) => ({ text, bold: "", italic: "", underline: "", inset });
const EXPECTED = [
  { text: "Nhân giáp thùy phải", bold: "Nhân giáp ", italic: "thùy phải", underline: "thùy phải", inset: false },
  plain("1. Theo dõi"), plain("• sau 6 tháng", true), plain("2. Siêu âm lại"),
];

for (const [system, { line, options }] of Object.entries(CASES)) {
  test(`${system}: edit, save, reload, sign, print and reopen keep the formatting`, async ({ signedIn: page }) => {
    const api = await openCase(page, options);
    await api.type(line);
    await api.read();
    await page.reload();
    await write(page);
    expect(await drawn(page.locator(".sec-conclusion"))).toEqual(EXPECTED);
    await page.reload();
    await expect(page.locator(".sec-conclusion")).toContainText("Siêu âm lại");
    expect(await drawn(page.locator(".sec-conclusion"))).toEqual(EXPECTED);

    await finish(page);
    const printed = page.locator(".pv-sec").last();
    await expect(printed).toContainText("Siêu âm lại");
    expect(await drawn(printed)).toEqual(EXPECTED);
    await page.emulateMedia({ media: "print" });
    expect(await drawn(printed)).toEqual(EXPECTED);
    await page.emulateMedia({ media: "screen" });

    await page.getByRole("button", { name: "Quay lại chỉnh sửa" }).click();
    await expect(page.locator(".sec-conclusion")).toContainText("Siêu âm lại");
    expect(await drawn(page.locator(".sec-conclusion"))).toEqual(EXPECTED);
    await finish(page);

    await openCase(page, options); // another case of the same patient
    await page.getByRole("button", { name: /Lịch sử/ }).first().click();
    await page.locator(".study", { hasText: "Siêu âm lại" }).first().click();
    const past = page.locator(".st-sec").last();
    await expect(past).toContainText("Siêu âm lại");
    expect(await drawn(past)).toEqual(EXPECTED);
  });
}
