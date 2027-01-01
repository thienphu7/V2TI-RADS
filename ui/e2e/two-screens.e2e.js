// The same case on two screens: a signature, a print or an edit only ever covers what was seen.
import { FOCI, NODULE, expect, finish, openCase, row, test } from "./app.js";

const TOAST = "Nội dung này vừa thay đổi";

async function readCase(page) {
  const api = await openCase(page);
  await api.type(NODULE);
  await api.read();
  await page.reload();
  await page.getByRole("tab", { name: /Nốt 1/ }).click();
  return api;
}

test("a case changed behind the signing dialog is shown, not signed", async ({ signedIn: page }) => {
  const api = await readCase(page);
  await page.locator(".wx-finish").click();
  await expect(page.getByRole("button", { name: "Hoàn tất và xem bản in" })).toBeVisible();
  await api.set("nodules.1.margin", "irregular");
  await page.getByRole("button", { name: "Hoàn tất và xem bản in" }).click();

  await expect(page.getByText(TOAST)).toBeVisible();
  expect((await api.view()).status).toBe("draft");
  // the new value is on the screen now; signing it is a decision of its own
  await expect(row(page, "nodules.1.margin").getByRole("button", { pressed: true })).toHaveText(/không đều/i);
  await finish(page);
  await expect(page).toHaveURL(/\/preview$/);
});

test("another field changed elsewhere does not get in the way", async ({ signedIn: page }) => {
  const api = await readCase(page);
  await api.set("gland.echotexture", "homogeneous");
  await row(page, "nodules.1.margin").getByRole("button", { name: "Bờ đều" }).or(
    row(page, "nodules.1.margin").getByRole("button").first()).first().click();
  await expect.poll(async () => (await api.view()).fields["nodules.1.margin"].status).toBe("confirmed");
  await expect(page.getByText(TOAST)).toHaveCount(0);
  expect((await api.view()).fields["gland.echotexture"].value).toBe("homogeneous");
});

test("a value set elsewhere is not overwritten unseen", async ({ signedIn: page }) => {
  const api = await readCase(page);
  await api.set("nodules.1.shape", "taller_than_wide");
  await row(page, "nodules.1.shape").getByRole("button").first().click();
  await expect(page.getByText(TOAST)).toBeVisible();
  expect((await api.view()).fields["nodules.1.shape"].value).toBe("taller_than_wide");
});

test("text typed over a section that changed meanwhile is kept for a decision", async ({ signedIn: page }) => {
  const api = await readCase(page);
  const conclusion = page.locator(".sec-conclusion");
  await conclusion.hover();
  await conclusion.getByRole("button", { name: "Sửa" }).click();
  const box = page.getByRole("textbox", { name: "Nội dung KẾT LUẬN" });
  await box.fill("Kết luận của tôi");
  await api.section("conclusion", "Kết luận từ màn hình khác");
  await page.getByRole("button", { name: "Lưu", exact: true }).click();

  const dialog = page.getByRole("dialog");
  await expect(dialog).toContainText("Kết luận từ màn hình khác");
  await expect(dialog).toContainText("Kết luận của tôi");
  await dialog.getByRole("button", { name: "Ghi bản tôi vừa sửa" }).click();
  await expect(conclusion).toContainText("Kết luận của tôi");
});

test("formatting set on another screen is not lost under an older text", async ({ signedIn: page }) => {
  const api = await readCase(page);
  await api.section("conclusion", "Nhân giáp");
  await page.reload();
  const conclusion = page.locator(".sec-conclusion");
  await conclusion.getByRole("button", { name: "Sửa" }).click();
  await api.section("conclusion", "", [{ spans: [{ text: "Nhân giáp", marks: ["bold"] }] }]);
  await page.getByRole("textbox", { name: "Nội dung KẾT LUẬN" }).pressSequentially("Một ");
  await page.getByRole("button", { name: "Lưu", exact: true }).click();

  const dialog = page.getByRole("dialog");
  await expect(dialog.locator("strong")).toHaveText("Nhân giáp");
  await dialog.getByRole("button", { name: "Dùng nội dung mới" }).click();
  await expect(conclusion.locator("strong")).toHaveText("Nhân giáp");
});

test("formatting typed over a changed section is kept with the text", async ({ signedIn: page }) => {
  const api = await readCase(page);
  const conclusion = page.locator(".sec-conclusion");
  await conclusion.getByRole("button", { name: "Sửa" }).click();
  const box = page.getByRole("textbox", { name: "Nội dung KẾT LUẬN" });
  await box.press("Control+a");
  await box.press("Control+b");
  await box.pressSequentially("Kết luận của tôi");
  await api.section("conclusion", "Kết luận từ màn hình khác");
  await box.press("Control+Enter");

  const dialog = page.getByRole("dialog");
  await expect(dialog.locator("strong")).toHaveText("Kết luận của tôi");
  await dialog.getByRole("button", { name: "Ghi bản tôi vừa sửa" }).click();
  await expect(conclusion.locator("strong")).toHaveText("Kết luận của tôi");
});

test("a name typed just before Hoàn tất is part of what is signed", async ({ signedIn: page }) => {
  const api = await readCase(page);
  await page.getByLabel("Bác sĩ", { exact: true }).fill("BS. Lan");
  await finish(page); // the click takes the focus from the name, which saves it
  await expect(page).toHaveURL(/\/preview$/);
  expect(await api.view()).toMatchObject({ status: "finalized", doctor_name: "BS. Lan" });
});

test("a double click on a choice is one decision, not a conflict", async ({ signedIn: page }) => {
  const api = await readCase(page);
  await row(page, "nodules.1.margin").getByRole("button").nth(1).dblclick();
  await expect.poll(async () => (await api.view()).fields["nodules.1.margin"].status).toBe("confirmed");
  await expect(page.getByText(TOAST)).toHaveCount(0);
});

test("a sheet that is no longer the report is not printed", async ({ signedIn: page, server }) => {
  await page.addInitScript(() => { window.print = () => { window.__printed = true; }; });
  const api = await readCase(page);
  await finish(page);
  await expect(page.getByRole("button", { name: "In báo cáo" })).toBeVisible();
  const url = `${server.url}/api/v1/reports/${api.id}`;
  const request = page.context().request;
  await request.delete(`${url}/finalization`);
  await api.type(FOCI);
  const { version } = await api.read();
  await request.post(`${url}/finalization`, { headers: { "If-Match": `"${version}"` } });

  await page.getByRole("button", { name: "In báo cáo" }).click();
  await expect(page.getByText("Báo cáo vừa được thay đổi ở nơi khác")).toBeVisible();
  await expect(page.locator(".sheet")).toContainText("vi vôi hóa");
  expect(await page.evaluate(() => window.__printed)).toBeUndefined();
});

test("coming back to the tab shows what changed elsewhere", async ({ signedIn: page }) => {
  const api = await readCase(page);
  await api.set("nodules.1.margin", "irregular");
  await page.evaluate(() => window.dispatchEvent(new Event("focus")));
  await expect(row(page, "nodules.1.margin").getByRole("button", { pressed: true })).toHaveText(/không đều/i);
});
