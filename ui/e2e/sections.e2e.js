// Sections the physician rewrites by hand, and the way back to the text made from the findings.
import { FOCI, LUNG_NODULE, NODULE, expect, finish, openCase, test } from "./app.js";

const MINE = "Kết luận của tôi";
const CASES = {
  "TI-RADS": { lines: [NODULE], options: {} },
  "Lung-RADS": { lines: [LUNG_NODULE], options: { form: "lungrads-2022", template: "lungrads-nodule", diagnosis: "Tầm soát" } },
};

const textOf = (view, key) => view.report.sections.find((s) => s.key === key).lines
  .map((l) => l.spans.map((s) => s.text).join("")).join("\n");

async function readCase(page, { lines, options }) {
  const api = await openCase(page, options);
  for (const line of lines) await api.type(line);
  const view = await api.read();
  return { api, view };
}

const restore = (section) => section.getByRole("button", { name: "Về nội dung tự động" });
const confirm = (page) => page.getByRole("dialog").getByRole("button", { name: "Bỏ bản sửa tay" });

for (const [system, setup] of Object.entries(CASES)) {
  test(`${system}: a hand-edited section goes back to the generated text`, async ({ signedIn: page }) => {
    const { api, view } = await readCase(page, setup);
    await api.section("conclusion", MINE);
    await page.reload();
    const conclusion = page.locator(".sec-conclusion");
    await expect(conclusion).toContainText(MINE);
    await expect(restore(page.locator(".sec-description"))).toHaveCount(0); // nothing to go back from

    await restore(conclusion).click();
    await page.getByRole("dialog").getByRole("button", { name: "Giữ bản sửa" }).click();
    await expect(conclusion).toContainText(MINE);

    await restore(conclusion).click();
    await confirm(page).click();
    await expect(conclusion).not.toContainText(MINE);
    await expect(restore(conclusion)).toHaveCount(0);
    expect(textOf(await api.view(), "conclusion")).toBe(textOf(view, "conclusion"));
  });
}

test("a section rewritten on another screen is not dropped unseen", async ({ signedIn: page }) => {
  const { api } = await readCase(page, CASES["TI-RADS"]);
  await api.section("conclusion", MINE);
  await page.reload();
  const conclusion = page.locator(".sec-conclusion");
  await restore(conclusion).click();
  await api.section("conclusion", "Kết luận từ màn hình khác");
  await confirm(page).click();

  await expect(page.getByText("Nội dung này vừa thay đổi")).toBeVisible();
  await expect(conclusion).toContainText("Kết luận từ màn hình khác");
  expect(textOf(await api.view(), "conclusion")).toBe("Kết luận từ màn hình khác");
});

test("a line dictated meanwhile does not get in the way of going back", async ({ signedIn: page }) => {
  const { api } = await readCase(page, CASES["TI-RADS"]);
  await api.section("conclusion", MINE);
  await page.reload();
  const conclusion = page.locator(".sec-conclusion");
  await restore(conclusion).click();
  await api.type(FOCI);
  await api.read();
  await confirm(page).click();
  await expect(conclusion).not.toContainText(MINE);
  await expect(conclusion).toContainText("TIRADS");
});

test("a signed report offers no way back to the generated text", async ({ signedIn: page }) => {
  const { api } = await readCase(page, CASES["TI-RADS"]);
  await api.section("conclusion", MINE);
  await page.reload();
  await finish(page);
  await page.goto(`/#/cases/${api.id}`);
  await expect(page.locator(".sec-conclusion")).toContainText(MINE);
  await expect(restore(page.locator(".sec-conclusion"))).toHaveCount(0);
});
