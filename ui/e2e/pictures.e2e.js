// How each screen looks, in both themes, against pictures of the version one compares with
// (e2e/README.md). A difference is something to look at, not always a defect.
import { expect, test } from "./app.js";
import { PUBLIC, SIGNED_IN, useTheme } from "./screens.js";

// what differs on every run: today's dates, the film, and numbers made from the clock
const CHANGING = [".cl-date", ".signs .date", ".nc-card dd", "input[type=datetime-local]", "video", ".c-film", ".um-avatar"];

// without the cases of the tests that ran before on the same server (openCase: PID 24010502)
const hideOwnCases = (page) => page.route(/\/api\/v1\/reports(\?.*)?$/, async (route) => {
  if (route.request().method() !== "GET") { await route.fallback(); return; }
  const response = await route.fetch();
  const cases = await response.json();
  await route.fulfill({ response, json: cases.filter((c) => c.patient.pid !== 24010502) });
});

for (const theme of ["light", "dark"]) {
  for (const [name, open] of [...Object.entries(PUBLIC), ...Object.entries(SIGNED_IN)]) {
    test(`${name} looks as it did (${theme})`, async ({ signedIn: page, context }) => {
      if (name in PUBLIC) await context.clearCookies();
      await hideOwnCases(page);
      await useTheme(page, theme);
      await open(page);
      await page.evaluate(() => document.fonts.ready);
      await page.mouse.move(0, 0);
      await expect(page).toHaveScreenshot(`${name}-${theme}.png`, {
        animations: "disabled",
        maxDiffPixelRatio: 0.005,
        mask: [...CHANGING.map((s) => page.locator(s)), page.locator(".pv-info .row", { hasText: "Ngày hoàn thành" })],
      });
    });
  }
}
