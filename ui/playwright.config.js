// Browser tests: the built UI on the real API, with speech and LLM that need no model
// (backend/tests/e2e/server.py). Run `npm run build` first, then `npm run test:e2e`.
// Uses the installed Chrome; CI and machines without one set E2E_CHANNEL=chromium.
import { defineConfig } from "@playwright/test";

const channel = process.env.E2E_CHANNEL || "chrome";

export default defineConfig({
  testDir: "e2e",
  testMatch: "*.e2e.js",
  fullyParallel: true,
  workers: process.env.CI ? 2 : 6,
  timeout: 45_000,
  expect: { timeout: 10_000 },
  forbidOnly: Boolean(process.env.CI),
  reporter: process.env.CI ? [["list"], ["html", { open: "never", outputFolder: "e2e/.report" }]] : [["list"]],
  outputDir: "e2e/.results",
  // not in git: made from the branch one compares with, on the same machine (see e2e/README.md)
  snapshotPathTemplate: "e2e/pictures/{arg}{ext}",
  use: {
    channel: channel === "chromium" ? undefined : channel,
    // the tones are made in the page: no sound device is needed, and none may slow the audio clock
    launchOptions: { args: ["--autoplay-policy=no-user-gesture-required", "--disable-audio-output"] },
    viewport: { width: 1440, height: 900 },
    locale: "vi-VN",
    timezoneId: "Asia/Ho_Chi_Minh",
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
});
