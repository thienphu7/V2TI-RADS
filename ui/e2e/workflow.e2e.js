// The way of one case, through every screen, as a physician goes it.
import {
  FOCI, LUNG_NODULE, LYMPH, NODULE, SMOOTH, WIDER, endDictation, expect, finish, openCase, row, say, startDictation, test,
} from "./app.js";

test("a new account decides on its voice data before it sees a case", async ({ page }) => {
  await page.goto("/#/signup");
  await page.getByLabel("Họ và tên").fill("Nguyễn Thị Lan");
  await page.getByLabel("Tên đăng nhập").fill(`bs.lan${Date.now() % 1e8}`);
  for (const box of await page.locator("input[type=password]").all()) await box.fill("mat-khau-thu-1");
  await page.getByRole("button", { name: "Tạo tài khoản" }).click();

  const go = page.getByRole("button", { name: "Ghi nhận và tiếp tục" });
  await expect(go).toBeDisabled(); // nothing is chosen in advance
  for (const option of await page.getByRole("radio", { name: "Không đồng ý" }).all()) await option.check();
  await go.click();
  await expect(page.getByRole("heading", { name: "Danh sách ca" })).toBeVisible();
});

test("TI-RADS: PID, dictation, AI, correction, signature, print", async ({ signedIn: page }) => {
  await page.addInitScript(() => { window.print = () => { window.__printed = (window.__printed || 0) + 1; }; });
  await page.goto("/#/cases");
  await page.getByRole("button", { name: "+ Tạo ca mới" }).click();
  await page.getByLabel("PID bệnh nhân").fill("24010502");
  await expect(page.locator(".nc-card")).toBeVisible();
  await page.getByLabel("Chẩn đoán lâm sàng").fill("Theo dõi nhân giáp");
  await page.getByRole("button", { name: "Tạo và mở" }).click();

  await startDictation(page);
  await say(page, NODULE, WIDER, SMOOTH);
  await expect(page.locator(".dictate-caption")).toHaveText("bờ đều");
  await endDictation(page);
  await expect(page.getByRole("tab", { name: /Nốt 1/ })).toContainText("TR4");
  await expect(page.locator(".wx-ai")).toHaveCount(0); // read and merged

  // the physician corrects two findings on the form; the level follows, the AI does not take it back
  await page.getByRole("tab", { name: /Nốt 1/ }).click();
  await row(page, "nodules.1.margin").getByRole("button", { name: /không đều/i }).first().click();
  await row(page, "nodules.1.echogenic_foci").getByRole("button", { name: /vi vôi hóa/i }).first().click();
  await expect(page.getByRole("tab", { name: /Nốt 1/ })).toContainText("TR5");

  await finish(page);
  await expect(page).toHaveURL(/\/preview$/);
  const sheet = page.locator(".sheet");
  await expect(sheet).toContainText("24010502");
  await expect(sheet).toContainText("Theo dõi nhân giáp");
  await expect(sheet).toContainText("ACR-TIRADS 5");
  await expect(sheet).toContainText("12 x 11 x 9 mm");
  await expect(sheet).not.toContainText("BẢN NHÁP");
  await page.getByRole("button", { name: "In báo cáo" }).click();
  await expect(page.getByRole("button", { name: "In lại" })).toBeVisible();
  expect(await page.evaluate(() => window.__printed)).toBe(1);

  await page.getByRole("button", { name: "Danh sách ca" }).click();
  await expect(page.locator(".cl-row").first()).toContainText("Đã in");
});

test("Lung-RADS: the same way, with its own category", async ({ signedIn: page }) => {
  const api = await openCase(page, { form: "lungrads-2022", template: "lungrads-normal", diagnosis: "Tầm soát ung thư phổi" });
  await startDictation(page);
  await say(page, LUNG_NODULE);
  await endDictation(page);
  await api.read();
  await expect(page.locator(".fx-body")).toContainText("4A");
  await finish(page);
  await expect(page.locator(".sheet")).toContainText("4A");
  expect((await api.view()).status).toBe("finalized");
});

test("the whole pass is transcribed after the end in Tối ưu", async ({ signedIn: page }) => {
  const api = await openCase(page);
  await page.getByRole("radio", { name: /Tối ưu/ }).click();
  await startDictation(page);
  await say(page, NODULE, SMOOTH, LYMPH);
  expect(await api.lines()).toEqual([]);
  await endDictation(page);
  await expect.poll(api.lines).toHaveLength(3);
  await expect(page.getByRole("tab", { name: /Nốt 1/ })).toContainText("TR4");
  await page.getByRole("radio", { name: /Nhanh/ }).click();
});

test("a signed case is read-only until it is opened again", async ({ signedIn: page }) => {
  const api = await openCase(page);
  await api.type(NODULE);
  await api.type(FOCI);
  await api.read();
  await page.reload();
  await finish(page);
  await page.goto(`/#/cases/${api.id}`);
  await page.getByRole("tab", { name: /Nốt 1/ }).click();
  await expect(row(page, "nodules.1.margin").getByRole("button").first()).toBeDisabled();
  await page.getByRole("button", { name: "Mở lại để chỉnh sửa" }).click();
  await expect(row(page, "nodules.1.margin").getByRole("button").first()).toBeEnabled();
});
