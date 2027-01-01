// A physician's own template, for each system: made from a built-in one, used, changed and deleted.
import { expect, openCase, test } from "./app.js";

const dialog = (page) => page.getByRole("dialog");
const open = (page) => page.getByRole("button", { name: "Tùy chỉnh mẫu" }).click();
const used = (page) => page.getByRole("combobox", { name: "Mẫu báo cáo" }).or(page.getByRole("button", { name: /Mẫu báo cáo/ })).first();

const SYSTEMS = {
  "TI-RADS": {
    options: {}, first: "nodule",
    change: async (d) => { await d.getByLabel("Nhu mô mặc định").fill("Nhu mô đều"); },
    printed: "Nhu mô đều",
  },
  "Lung-RADS": {
    options: { form: "lungrads-2022", template: "lungrads-nodule", diagnosis: "Tầm soát" }, first: "lungrads-nodule",
    change: async (d) => {
      await d.getByLabel("Xương", { exact: true }).fill("không thấy tổn thương tiêu xương");
      await d.getByLabel("Nhãn in trước mục Thực quản").fill("Thực quản ngực");
    },
    printed: "Xương: không thấy tổn thương tiêu xương.",
  },
};

for (const [system, { options, first, change, printed }] of Object.entries(SYSTEMS)) {
  test(`${system}: a template of one's own from first to last`, async ({ signedIn: page }) => {
    const api = await openCase(page, options);
    await open(page);
    await expect(dialog(page).getByRole("button", { name: "Xóa mẫu" })).toHaveCount(0); // a built-in one
    await dialog(page).getByLabel("Tên mẫu").fill("Mẫu kiểm thử");
    await dialog(page).getByLabel("Kỹ thuật").fill("Kỹ thuật của khoa.");
    await change(dialog(page));
    await dialog(page).getByRole("button", { name: "+ Thêm mục văn bản tự do" }).click();
    await dialog(page).getByPlaceholder("Nội dung, mỗi dòng một ý").fill("Đã hội chẩn.");
    await dialog(page).getByRole("button", { name: "Lưu thành mẫu mới" }).click();

    await expect(page.locator(".sec-technique")).toContainText("Kỹ thuật của khoa.");
    await expect(page.locator(".sec-description")).toContainText(printed);
    await expect(page.locator(".sec-description")).toContainText("Đã hội chẩn.");
    await expect(used(page)).toContainText("Mẫu kiểm thử");
    const { template_id: own } = await api.view();

    await page.reload();
    await open(page);
    await dialog(page).getByLabel("Kỹ thuật").fill("Kỹ thuật mới.");
    await dialog(page).getByRole("button", { name: "Lưu mẫu này" }).click();
    await expect(page.locator(".sec-technique")).toContainText("Kỹ thuật mới.");
    expect((await api.view()).template_id).toBe(own);

    page.once("dialog", (d) => d.accept());
    await open(page);
    await dialog(page).getByRole("button", { name: "Xóa mẫu" }).click();
    await expect(page.locator(".sec-technique")).not.toContainText("Kỹ thuật mới.");
    expect((await api.view()).template_id).toBe(first);
  });
}

test("Lung-RADS: fixed wording is not offered, and a cleared sentence is the default again", async ({ signedIn: page }) => {
  await openCase(page, SYSTEMS["Lung-RADS"].options);
  await open(page);
  const d = dialog(page);
  await expect(d.getByText(/phiên bản|42 mm|4X/)).toHaveCount(0);
  for (const input of await d.locator("input[type=text], input:not([type])").all()) {
    expect(await input.inputValue()).not.toMatch(/phiên bản|42 mm/);
  }
  const bones = d.getByLabel("Xương", { exact: true });
  await bones.fill("");
  await expect(bones).toHaveAttribute("placeholder", "trong giới hạn bình thường");
  await d.getByLabel("Tên mẫu").fill("Mẫu mặc định");
  await d.getByRole("button", { name: "Lưu thành mẫu mới" }).click();
  await expect(page.locator(".sec-description")).toContainText("Xương: trong giới hạn bình thường.");
});

test("Lung-RADS: a finding of a block that is off is still printed", async ({ signedIn: page }) => {
  const api = await openCase(page, SYSTEMS["Lung-RADS"].options);
  await open(page);
  await dialog(page).getByRole("checkbox", { name: "Hiển thị mục Màng phổi" }).uncheck();
  await dialog(page).getByRole("button", { name: "Lưu thành mẫu mới" }).click();
  await expect(page.locator(".sec-description")).not.toContainText("Màng phổi");
  await api.set("pleura.findings", ["effusion"]);
  await page.reload();
  await expect(page.locator(".sec-description")).toContainText("Màng phổi: tràn dịch màng phổi.");
});
