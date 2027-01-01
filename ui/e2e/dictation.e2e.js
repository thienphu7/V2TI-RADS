// A dictation outlives its connection and its server: every line is in the report once.
import {
  ALPHA, BRAVO, CHARLIE, DELTA, LINES, endDictation, expect, mic, openCase, say, startDictation, test,
} from "./app.js";

const text = (...lines) => lines.map((n) => LINES[n]);
const status = (page) => page.locator(".dictate-status");

/** A switch in the page's network: `cut()` drops the dictation and refuses new ones until `mend()`. */
async function network(page) {
  let up = true;
  const open = new Set();
  await page.routeWebSocket(/\/dictation\?/, (ws) => {
    if (!up) { ws.close(); return; }
    const server = ws.connectToServer();
    open.add([ws, server]);
  });
  return {
    async cut() { up = false; for (const [ws, server] of open) { await ws.close(); await server.close(); } open.clear(); },
    mend() { up = true; },
  };
}

async function choose(page, mode) {
  await page.getByRole("radio", { name: mode }).click();
  await expect(page.getByRole("radio", { name: mode })).toBeChecked();
}

for (const mode of ["Nhanh", "Tối ưu"]) {
  test(`reading on through a dropped network (${mode})`, async ({ signedIn: page }) => {
    const net = await network(page);
    const api = await openCase(page);
    await choose(page, mode);
    await startDictation(page);
    await say(page, ALPHA);
    const reading = say(page, BRAVO, CHARLIE);
    await page.waitForTimeout(400); // in the middle of a word
    await net.cut();
    await expect(status(page)).toContainText("Mất kết nối, vẫn đang ghi");
    await reading;
    net.mend();
    await expect(status(page)).toContainText("Đang nghe");
    await say(page, DELTA);
    await endDictation(page);
    await expect.poll(api.lines).toEqual(text(ALPHA, BRAVO, CHARLIE, DELTA));
    await choose(page, "Nhanh");
  });

  test(`reading on while the server restarts (${mode})`, async ({ signedIn: page, server }) => {
    const api = await openCase(page);
    await choose(page, mode);
    await startDictation(page);
    await say(page, ALPHA);
    const reading = say(page, BRAVO, CHARLIE);
    await page.waitForTimeout(400);
    await server.kill();
    await expect(status(page)).toContainText("Mất kết nối");
    await reading;
    await server.start();
    await expect(status(page)).toContainText("Đang nghe", { timeout: 15_000 });
    await say(page, DELTA);
    await endDictation(page);
    await expect.poll(api.lines).toEqual(text(ALPHA, BRAVO, CHARLIE, DELTA));
  });
}

test("ended without a network: delivered when it is back, and closing the page warns", async ({ signedIn: page }) => {
  const net = await network(page);
  const api = await openCase(page);
  await startDictation(page);
  await say(page, ALPHA);
  await net.cut();
  await say(page, BRAVO);
  await endDictation(page);
  await expect(status(page)).toContainText("Mất kết nối, đang thử lại");
  await expect(mic(page)).toBeDisabled();
  const asked = await page.evaluate(() => !window.dispatchEvent(new Event("beforeunload", { cancelable: true })));
  expect(asked).toBe(true);

  net.mend();
  await expect.poll(api.lines).toEqual(text(ALPHA, BRAVO));
  await expect(status(page)).toContainText("Sẵn sàng");
  await expect(mic(page)).toBeEnabled();
});

test("leaving the case while offline still delivers the reading", async ({ signedIn: page }) => {
  const net = await network(page);
  const api = await openCase(page);
  await startDictation(page);
  await net.cut();
  await say(page, ALPHA);
  await page.goto("/#/cases");
  await expect(page.getByRole("heading", { name: "Danh sách ca" })).toBeVisible();
  net.mend();
  await expect.poll(api.lines).toEqual(text(ALPHA));
});

test("a microphone slow to start: nothing said after \"Đang nghe\" is lost", async ({ signedIn: page }) => {
  await page.addInitScript(() => {
    window.AudioContext = class extends AudioContext {
      constructor(...args) {
        super(...args);
        this.suspend();
        setTimeout(() => { if (this.state !== "closed") this.resume(); }, 1500);
      }
    };
  });
  const api = await openCase(page);
  await startDictation(page);
  await say(page, ALPHA, BRAVO);
  await endDictation(page);
  await expect.poll(api.lines).toEqual(text(ALPHA, BRAVO));
});

test("an answer cut off while reading: the page and every line survive", async ({ signedIn: page }) => {
  const api = await openCase(page);
  await startDictation(page);
  await say(page, ALPHA);
  const reading = say(page, BRAVO, CHARLIE);
  // what the page's engine check gets when the server dies halfway through its answer
  const cutOff = page.waitForResponse("**/api/v1/asr/engines");
  await page.route("**/api/v1/asr/engines", (route) => route.fulfill({
    status: 200, contentType: "application/json", body: '{"active": "fast", "engi',
  }), { times: 1 });
  await (await cutOff).finished();
  await reading;
  await expect(status(page)).toContainText("Đang nghe");
  await say(page, DELTA);
  await endDictation(page);
  await expect.poll(api.lines).toEqual(text(ALPHA, BRAVO, CHARLIE, DELTA));
});

test("an answer cut off while changing the speech mode: said, and the reading goes on", async ({ signedIn: page }) => {
  const api = await openCase(page);
  await startDictation(page);
  await say(page, ALPHA);
  await page.route("**/api/v1/asr/active-engine", (route) => route.fulfill({
    status: 200, contentType: "application/json", body: '{"active": "accu',
  }), { times: 1 });
  await page.getByRole("radio", { name: "Tối ưu" }).click();
  await expect(page.getByText("Chưa đổi được chế độ nhận diện")).toBeVisible();
  await startDictation(page); // changing to this mode had ended the first reading
  await say(page, BRAVO);
  await endDictation(page);
  await expect.poll(api.lines).toEqual(text(ALPHA, BRAVO));
});
