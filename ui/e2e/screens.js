// The screens that the look, accessibility and layout tests go through, each in a fixed state.
import { FOCI, LUNG_NODULE, NODULE, SMOOTH, WIDER, expect, finish, openCase } from "./app.js";

async function readCase(page, lines, options) {
  const api = await openCase(page, options);
  for (const line of lines) await api.type(line);
  await api.read();
  await page.reload();
  await expect(page.locator(".wx-finish")).toBeVisible();
  return api;
}

const thyroid = async (page) => {
  await readCase(page, [NODULE, WIDER, SMOOTH, FOCI]);
  await page.getByRole("tab", { name: /Nốt 1/ }).click();
};

export const PUBLIC = {
  landing: async (page) => { await page.goto("/#/"); await expect(page.locator("h1").first()).toBeVisible(); },
  login: async (page) => { await page.goto("/#/login"); await expect(page.getByRole("button", { name: "Đăng nhập" })).toBeVisible(); },
  signup: async (page) => { await page.goto("/#/signup"); await expect(page.getByRole("button", { name: "Tạo tài khoản" })).toBeVisible(); },
};

export const SIGNED_IN = {
  privacy: async (page) => { await page.goto("/#/privacy"); await expect(page.locator(".co-doc")).toBeVisible(); },
  cases: async (page) => { await page.goto("/#/cases"); await expect(page.locator(".cl-row").first()).toBeVisible(); },
  "new-case": async (page) => {
    await page.goto("/#/cases");
    await page.getByRole("button", { name: "+ Tạo ca mới" }).click();
    await page.getByLabel("PID bệnh nhân").fill("24010502");
    await expect(page.locator(".nc-card")).toBeVisible();
  },
  thyroid,
  lung: async (page) => {
    await readCase(page, [LUNG_NODULE], { form: "lungrads-2022", template: "lungrads-nodule", diagnosis: "Tầm soát" });
    await page.getByRole("tab", { name: /Nốt 1/ }).click();
  },
  signing: async (page) => {
    await thyroid(page);
    await page.locator(".wx-finish").click();
    await expect(page.getByRole("button", { name: "Hoàn tất và xem bản in" })).toBeVisible();
  },
  sheet: async (page) => { await thyroid(page); await finish(page); await expect(page.locator(".sheet")).toBeVisible(); },
};

/** The theme is a choice kept in the browser, read when the page opens. */
export const useTheme = (page, theme) => page.addInitScript((t) => localStorage.setItem("v2r-theme", t), theme);
