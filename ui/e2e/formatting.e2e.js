// Formatting of a section: the same on the screen, on the printed sheet and in the patient's history.
import { LUNG_NODULE, NODULE, expect, finish, openCase, test } from "./app.js";

const LINES = [
  { spans: [{ text: "Nhân giáp ", marks: ["bold"] }, { text: "thùy phải", marks: ["italic", "underline"] }] },
  { spans: [{ text: "Theo dõi" }], list_kind: "number" },
  { spans: [{ text: "sau 6 tháng" }], list_kind: "bullet", indent: 1 },
  { spans: [{ text: "Siêu âm lại" }], list_kind: "number" },
];
const CASES = {
  "TI-RADS": { line: NODULE, options: {} },
  "Lung-RADS": { line: LUNG_NODULE, options: { form: "lungrads-2022", template: "lungrads-nodule", diagnosis: "Tầm soát" } },
};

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
  test(`${system}: screen, print and history show the same formatting`, async ({ signedIn: page }) => {
    const api = await openCase(page, options);
    await api.type(line);
    await api.read();
    await api.section("conclusion", "", LINES);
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

    await openCase(page, options); // another case of the same patient
    await page.getByRole("button", { name: /Lịch sử/ }).first().click();
    await page.locator(".study", { hasText: "Siêu âm lại" }).first().click();
    const past = page.locator(".st-sec").last();
    await expect(past).toContainText("Siêu âm lại");
    expect(await drawn(past)).toEqual(EXPECTED);
  });
}
