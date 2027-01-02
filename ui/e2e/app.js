// What the browser tests share: a server of their own per worker, a signed-in page, a microphone
// that plays tones, and the steps a physician takes.
import { execFileSync, spawn } from "node:child_process";
import { existsSync, mkdtempSync, readFileSync, rmSync } from "node:fs";
import { createServer } from "node:net";
import { tmpdir } from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { test as base, expect } from "@playwright/test";

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../..");
export const LINES = JSON.parse(readFileSync(new URL("./lines.json", import.meta.url), "utf8"));
/** Lines by what they say, for `say(page, NODULE, SMOOTH)`. */
export const [NODULE, WIDER, SMOOTH, FOCI, LYMPH, LUNG_NODULE, ALPHA, BRAVO, CHARLIE, DELTA, ECHO, FOXTROT] = LINES.keys();

function python() {
  if (process.env.E2E_PYTHON) return process.env.E2E_PYTHON;
  const local = path.join(ROOT, ".venv", process.platform === "win32" ? "Scripts/python.exe" : "bin/python");
  return existsSync(local) ? local : "python";
}

/** A port nobody uses: with fixed ones, a run in another checkout answers for this one's server.
 *  Below the range systems give to outgoing connections, where waiting for the server can connect to itself. */
async function freePort() {
  for (;;) {
    const port = 20_000 + Math.floor(Math.random() * 10_000);
    const free = await new Promise((resolve) => {
      const probe = createServer().once("error", () => resolve(false));
      probe.listen(port, "127.0.0.1", () => probe.close(() => resolve(true)));
    });
    if (free) return port;
  }
}

class Server {
  constructor(port) {
    this.port = port;
    this.url = `http://127.0.0.1:${port}`;
    this.dir = mkdtempSync(path.join(tmpdir(), "v2r-e2e-"));
  }

  async start() {
    let log = "";
    const child = spawn(python(), ["backend/tests/e2e/server.py", "--port", String(this.port), "--db", path.join(this.dir, "e2e.db")],
      { cwd: ROOT, env: { ...process.env, PYTHONUTF8: "1" } });
    this.child = child;
    child.stdout.on("data", (d) => { log += d; });
    child.stderr.on("data", (d) => { log += d; });
    for (let i = 0; i < 300; i += 1) {
      if (child.exitCode !== null) throw new Error(`the server stopped:\n${log}`);
      const ok = await fetch(`${this.url}/api/v1/health`, { signal: AbortSignal.timeout(2000) }).then((r) => r.ok, () => false);
      if (ok) return;
      await new Promise((r) => { setTimeout(r, 100); });
    }
    throw new Error(`the server did not answer:\n${log}`);
  }

  /** Ends the process at once, as a crash would. */
  async kill() {
    const { child } = this;
    if (!child || child.exitCode !== null || child.signalCode !== null) return;
    await new Promise((resolve) => { 
      child.once("exit", resolve);
      // on Windows the venv's python.exe starts the real one as its child
      if (process.platform === "win32") execFileSync("taskkill", ["/pid", String(child.pid), "/T", "/F"], { stdio: "ignore" });
      else child.kill("SIGKILL");
    });
  }
}

// Replaces the microphone by a stream this page controls; everything after getUserMedia (worklet,
// resampling, WebSocket) is the app's own. `__say` plays one tone per line with a pause after it.
function toneMicrophone() {
  const ctx = new AudioContext();
  const out = ctx.createMediaStreamDestination();
  navigator.mediaDevices.getUserMedia = async () => {
    await ctx.resume();
    return out.stream.clone();
  };
  let free = 0;
  window.__say = async (lines, { tone, pause }) => {
    let at = Math.max(ctx.currentTime + 0.1, free);
    for (const n of lines) {
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      gain.gain.value = 0.4;
      osc.frequency.value = 300 + 40 * n;
      osc.connect(gain).connect(out);
      osc.start(at);
      osc.stop(at + tone);
      at += tone + pause;
    }
    free = at;
    await new Promise((resolve) => { setTimeout(resolve, (at - ctx.currentTime) * 1000); });
  };
}

export const test = base.extend({
  // eslint-disable-next-line no-empty-pattern
  server: [async ({}, use) => {
    const server = new Server(await freePort());
    await server.start();
    await use(server);
    await server.kill();
    rmSync(server.dir, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 });
  }, { scope: "worker" }],

  baseURL: async ({ server }, use) => use(server.url),

  /** A page of a physician who has an account and has answered the consent screen. */
  signedIn: async ({ page, context }, use, info) => {
    const errors = [];
    page.on("pageerror", (err) => errors.push(err.message));
    await context.addInitScript(toneMicrophone);
    await signUp(context.request, `bs.${info.testId.slice(0, 8)}${info.retry}${Date.now() % 1e6}`);
    await use(page);
    expect(errors, "no uncaught error in the page").toEqual([]);
  },
});

export { expect };

async function call(request, method, url, data, headers) {
  const res = await request.fetch(`/api/v1${url}`, { method, data, headers });
  if (!res.ok()) throw new Error(`${method} ${url}: ${res.status()} ${await res.text()}`);
  return res.json();
}

export async function signUp(request, username) {
  await call(request, "POST", "/auth/users", { username, full_name: "Bác sĩ Thử Nghiệm", password: "mat-khau-thu-1" });
  const { notice } = await call(request, "GET", "/consents/voice");
  const decisions = Object.fromEntries(notice.purposes.map((p) => [p.id, "declined"]));
  await call(request, "POST", "/consents/voice", { notice_sha256: notice.sha256, decisions });
}

/** A case made over the API and opened in the page; `api` changes it as another screen would. */
export async function openCase(page, { template = "nodule", form = "tirads-acr-2017", patient = "p-demo-02", diagnosis = "Theo dõi nhân giáp" } = {}) {
  const request = page.context().request;
  const order = { ordered_at: "2026-12-26T02:00:00Z", clinical_diagnosis: diagnosis, rpid: "RP00000001" };
  const { id } = await call(request, "POST", "/reports", { patient_id: patient, template_id: template, form_id: form, order });
  const api = {
    id,
    view: () => call(request, "GET", `/reports/${id}`),
    type: (line) => call(request, "POST", `/reports/${id}/transcript-segments`, { text: LINES[line] ?? line }),
    set: (field, value) => call(request, "PUT", `/reports/${id}/overrides/${field}`, { value }),
    section: (key, text, lines) => call(request, "PUT", `/reports/${id}/section-edits/${key}`, { text, lines }),
    /** Waits until the AI has read the whole dictation. */
    read: async () => {
      let view;
      await expect.poll(async () => { view = await api.view(); return view.slm.state; }).toBe("ready");
      return view;
    },
    lines: async () => (await api.view()).transcript.map((s) => s.text),
  };
  await page.goto(`/#/cases/${id}`);
  await expect(page.getByRole("button", { name: "Hoàn tất" })).toBeVisible();
  return api;
}

export const mic = (page) => page.locator(".mic-btn");

export async function startDictation(page) {
  await expect(mic(page)).toBeEnabled();
  await mic(page).click();
  await expect(page.locator(".dictate-status")).toContainText("Đang nghe");
}

export const endDictation = (page) => page.getByRole("button", { name: "Kết thúc đọc" }).click();

/** Reads lines into the microphone; the local engine needs the pause to end each one. */
export const say = (page, ...lines) => page.evaluate(([l, o]) => window.__say(l, o), [lines, { tone: 0.8, pause: 1.1 }]);

export const row = (page, field) => page.locator(`.fx-body [data-attr="${field}"]`);

/** "Hoàn tất", then the dialog's own button. */
export async function finish(page) {
  await page.locator(".wx-finish").click();
  await page.getByRole("button", { name: "Hoàn tất và xem bản in" }).click();
  await expect(page).toHaveURL(/\/preview$/);
}
