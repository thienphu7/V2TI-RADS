// Every screen, in both themes: usable with a screen reader and a keyboard, and nothing sticks out
// of the window at the widths the app is used at.
import AxeBuilder from "@axe-core/playwright";
import { expect, openCase, row, test, NODULE } from "./app.js";
import { PUBLIC, SIGNED_IN, useTheme } from "./screens.js";

async function audit(page) {
  await page.addStyleTag({ content: "*,*::before,*::after{animation:none!important;transition:none!important}" });
  const { violations } = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
  return violations.flatMap((v) => v.nodes.map((n) => `${v.id}: ${n.target.join(" ")} ${n.any[0]?.message ?? ""}`));
}

const softly = expect.configure({ soft: true });

/** What makes the page wider than its window, if anything does. */
const overflow = (page) => page.evaluate(() => {
  const width = document.documentElement.clientWidth;
  if (document.documentElement.scrollWidth <= width) return [];
  return [...document.querySelectorAll("body *")].filter((el) => el.getBoundingClientRect().right > width + 1)
    .map((el) => `${el.tagName}.${el.className}`).slice(0, 5);
});

for (const theme of ["light", "dark"]) {
  for (const [name, open] of Object.entries(PUBLIC)) {
    test(`${name} is accessible (${theme})`, async ({ page }) => {
      await useTheme(page, theme);
      await open(page);
      expect.soft(await audit(page)).toEqual([]);
    });
  }
  for (const [name, open] of Object.entries(SIGNED_IN)) {
    test(`${name} is accessible (${theme})`, async ({ signedIn: page }) => {
      await useTheme(page, theme);
      await open(page);
      expect.soft(await audit(page)).toEqual([]);
    });
  }
}

for (const [name, open] of [...Object.entries(PUBLIC), ...Object.entries(SIGNED_IN)]) {
  test(`${name} fits a desktop, a tablet and a phone`, async ({ signedIn: page, context }) => {
    if (name in PUBLIC && name !== "landing") await context.clearCookies();
    await open(page);
    for (const [width, height] of [[1440, 900], [1024, 768], [390, 844]]) {
      await page.setViewportSize({ width, height });
      // some screens fit themselves in a resize handler, which runs after the size has changed
      await softly.poll(() => overflow(page), { message: `${width} px` }).toEqual([]);
    }
  });
}

test("a case can be scored and signed with the keyboard alone", async ({ signedIn: page }) => {
  const api = await openCase(page);
  await api.type(NODULE);
  await api.read();
  await page.reload();
  await expect(page.locator(".wx-finish")).toBeVisible();
  await page.keyboard.press("Alt+2");
  await expect(page.getByRole("tab", { name: /Nốt 1/ })).toHaveAttribute("aria-selected", "true");
  const choice = row(page, "nodules.1.margin").getByRole("button").nth(1);
  await choice.focus();
  await page.keyboard.press("Enter");
  await expect(choice).toHaveAttribute("aria-pressed", "true");
  await expect(choice).toBeFocused(); // the place is not lost when the case is drawn again

  await page.locator(".wx-finish").focus();
  await page.keyboard.press("Enter");
  const dialog = page.getByRole("dialog");
  await expect(dialog).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(dialog).toBeHidden();
  expect((await api.view()).status).toBe("draft");
  await page.keyboard.press("Enter"); // the focus is back on "Hoàn tất"
  await dialog.getByRole("button", { name: "Hoàn tất và xem bản in" }).focus();
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/\/preview$/);
});
