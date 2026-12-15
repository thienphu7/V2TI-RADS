// Captures the real app's screens for the intro film: a running local instance is driven in
// headless Chrome (only the page is captured, never browser chrome or a URL), the synthetic
// dictation of dictations.json is fed in as a fake microphone, and each state the film needs is
// saved as a PNG with a manifest of element positions (video/screens/screens.json).
//
// Patient identifiers (name, PID, date of birth, address, phone of every directory patient) are
// blurred on the page before each shot, and the shot is refused if one can still be read. The
// report carries the app's own hospital header and logo (data/templates/report_header.json). Needs the app on the accurate pipeline
// (gpt-6-luna) and the film account of .env (V2R_FILM_USER, V2R_FILM_PASSWORD).
//
//   node capture/capture.mjs [--url http://127.0.0.1:8000] [--only tirads|lungrads]
import { existsSync, readFileSync } from "node:fs";
import { mkdir, readFile, writeFile } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { checkManifest, findPii, pngSize } from "./check-screens.mjs";

const VIEW = { width: 1600, height: 900, scale: 2 };
const PAD = 3;           // CSS px around an element shot (more shows half lines of the neighbours)
const SLM_MODEL = "gpt-6-luna";
const here = path.dirname(fileURLToPath(import.meta.url));
const repo = path.resolve(here, "..", "..");
const screensDir = path.join(here, "..", "screens");
const dictations = JSON.parse(readFileSync(path.join(here, "dictations.json"), "utf8"));

const arg = (name, fallback) => { const i = process.argv.indexOf(name); return i > 0 ? process.argv[i + 1] : fallback; };
const BASE = arg("--url", "http://127.0.0.1:8000");
const ONLY = arg("--only", null);

/** KEY=value pairs of the repository's .env (no expansion). */
function dotenv() {
  const file = path.join(repo, ".env");
  if (!existsSync(file)) return {};
  return Object.fromEntries(readFileSync(file, "utf8").split(/\r?\n/).map((l) => l.match(/^([A-Z0-9_]+)=(.*)$/)).filter(Boolean).map((m) => [m[1], m[2]]));
}
const env = { ...dotenv(), ...process.env };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

function findBrowser() {
  const found = [env.CHROME_PATH, "C:/Program Files/Google/Chrome/Application/chrome.exe",
    "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe", "/usr/bin/google-chrome", "/usr/bin/chromium"]
    .find((p) => p && existsSync(p));
  if (!found) throw new Error("No Chrome/Edge found; set CHROME_PATH.");
  return found;
}

async function until(what, fn, timeoutMs = 60000, everyMs = 500) {
  const end = Date.now() + timeoutMs;
  for (;;) {
    const value = await fn();
    if (value) return value;
    if (Date.now() > end) throw new Error(`timed out waiting for ${what}`);
    await sleep(everyMs);
  }
}

/** One browser session whose microphone plays `wav`. */
async function open(wav) {
  const { default: puppeteer } = await import("puppeteer-core");
  const browser = await puppeteer.launch({
    executablePath: findBrowser(), headless: true,
    args: ["--hide-scrollbars", "--force-color-profile=srgb", "--use-fake-ui-for-media-stream",
      "--use-fake-device-for-media-stream", `--use-file-for-fake-audio-capture=${wav}`, "--autoplay-policy=no-user-gesture-required"],
  });
  const page = await browser.newPage();
  await page.setViewport({ width: VIEW.width, height: VIEW.height, deviceScaleFactor: VIEW.scale });
  await page.evaluateOnNewDocument(() => { window.print = () => {}; localStorage.setItem("v2r-theme", "light"); });
  const api = (method, url, body) => page.evaluate(async (m, u, b) => {
    const r = await fetch(u, { method: m, credentials: "include", headers: b ? { "content-type": "application/json" } : {}, body: b ? JSON.stringify(b) : undefined });
    const text = await r.text();
    return { status: r.status, json: text ? JSON.parse(text) : null };
  }, method, `/api/v1${url}`, body);
  await page.goto(`${BASE}/#/login`, { waitUntil: "networkidle0" });
  return { browser, page, api };
}

/** Signs the film account in, answers the voice-data consent once, selects the accurate mode. */
async function signIn({ page, api }) {
  if (!env.V2R_FILM_USER || !env.V2R_FILM_PASSWORD) throw new Error("Set V2R_FILM_USER and V2R_FILM_PASSWORD in .env.");
  const s = await api("POST", "/auth/session", { username: env.V2R_FILM_USER, password: env.V2R_FILM_PASSWORD });
  if (s.status !== 200) throw new Error(`sign-in failed (${s.status})`);
  if (s.json.consent_pending) {
    const c = (await api("GET", "/consents/voice")).json;
    const decisions = Object.fromEntries(c.notice.purposes.map((p) => [p.id, "declined"]));
    await api("POST", "/consents/voice", { notice_sha256: c.notice.sha256, decisions });
  }
  const mode = await api("PUT", "/asr/active-engine", { mode: "accurate" });
  if (mode.status >= 300) throw new Error(`cannot select the accurate mode (${mode.status})`);
  // reload so the app starts with the new session
  await page.goto(`${BASE}/`, { waitUntil: "networkidle0" });
}

/** Every identifier of every directory patient, in the forms the UI prints them. */
async function patientIdentifiers(api) {
  const r = await api("GET", "/patients");
  if (r.status !== 200) throw new Error(`cannot list patients (${r.status})`);
  const out = new Set();
  for (const p of r.json) {
    for (const key of ["pid", "name", "full_name", "address", "phone"]) if (p[key]) out.add(String(p[key]));
    const dob = p.dob || p.date_of_birth || p.birth_date;
    if (dob) { const [y, m, d] = String(dob).slice(0, 10).split("-"); out.add(`${d}/${m}/${y}`); out.add(String(dob).slice(0, 10)); }
  }
  return [...out].filter((v) => v.length >= 4);
}

/** Marks every element whose own text, or input value, holds an identifier; returns what stays readable. */
function blurPage(page, pii) {
  return page.evaluate((values) => {
    if (!document.getElementById("film-blur")) {
      const style = document.createElement("style");
      style.id = "film-blur";
      style.textContent = "[data-film-pii]{filter:blur(6px)!important}";
      document.head.append(style);
    }
    document.querySelectorAll("[data-film-pii]").forEach((el) => el.removeAttribute("data-film-pii"));
    // case-insensitive: the printed report shows the name in capitals
    const wanted = values.map((v) => v.toLocaleUpperCase("vi"));
    const hit = (text) => { const t = text.toLocaleUpperCase("vi"); return wanted.some((v) => t.includes(v)); };
    const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    for (let n = walker.nextNode(); n; n = walker.nextNode()) if (n.parentElement && hit(n.nodeValue)) n.parentElement.setAttribute("data-film-pii", "");
    document.querySelectorAll("input, textarea").forEach((el) => { if (hit(el.value)) el.setAttribute("data-film-pii", ""); });
    // what a viewer could still read: text and values outside a blurred element
    const readable = [];
    const all = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    for (let n = all.nextNode(); n; n = all.nextNode()) if (!n.parentElement?.closest("[data-film-pii]")) readable.push(n.nodeValue);
    document.querySelectorAll("input:not([data-film-pii]), textarea:not([data-film-pii])").forEach((el) => readable.push(el.value));
    return readable.join("\n");
  }, pii);
}

/** Rect of `el` relative to `origin` (CSS px). */
async function rectOf(el, origin = { x: 0, y: 0 }) {
  const b = await el.boundingBox();
  return { x: Math.round(b.x - origin.x), y: Math.round(b.y - origin.y), w: Math.round(b.width), h: Math.round(b.height) };
}

async function byText(page, selector, text) {
  const handles = await page.$$(selector);
  for (const h of handles) if ((await h.evaluate((e) => e.textContent)).includes(text)) return h;
  return null;
}

function shooter(page, pii, manifest) {
  /** Saves a shot: the viewport, one element (`element`), or the whole page (`fullPage`). */
  return async (name, { element, fullPage, targets = {} } = {}) => {
    await sleep(400);  // let transitions settle
    const left = findPii(await blurPage(page, pii), pii);
    if (left.length) throw new Error(`${name}: patient identifiers still readable: ${left.length} value(s)`);
    const file = path.join(screensDir, `${name}.png`);
    let origin = { x: 0, y: 0 };
    let width = VIEW.width;
    let height = VIEW.height;
    if (element) {
      const b = await element.boundingBox();
      origin = { x: Math.max(0, Math.floor(b.x - PAD)), y: Math.max(0, Math.floor(b.y - PAD)) };
      width = Math.min(VIEW.width - origin.x, Math.ceil(b.width + 2 * PAD));
      height = Math.min(VIEW.height - origin.y, Math.ceil(b.height + 2 * PAD));
      await page.screenshot({ path: file, clip: { ...origin, width, height } });
    } else if (fullPage) {
      await page.screenshot({ path: file, fullPage: true });
      ({ width, height } = pngSize(await readFile(file)));
      width /= VIEW.scale; height /= VIEW.scale;
    } else {
      await page.screenshot({ path: file });
    }
    const rects = {};
    for (const [key, handle] of Object.entries(targets)) if (handle) rects[key] = await rectOf(handle, origin);
    manifest.shots[name] = { file: `${name}.png`, width, height, targets: rects };
    await page.evaluate(() => document.querySelectorAll("[data-film-pii]").forEach((el) => el.removeAttribute("data-film-pii")));
    console.log(`  ${name}`);
  };
}

const wavSeconds = (file) => { const b = readFileSync(file); return (b.length - 44) / b.readUInt32LE(28); };

/** Picks the option of the dialog's `index`-th select whose label contains `label`. */
async function pick(page, index, label) {
  const select = (await page.$$("dialog[open] select"))[index];
  const value = await select.evaluate((el, l) => [...el.options].find((o) => o.textContent.includes(l))?.value, label);
  if (value === undefined) throw new Error(`no option "${label}"`);
  await select.select(value);
  await sleep(300);
}

/** Opens the case list; the returned function fills the new-case dialog (PID, system, template, diagnosis). */
async function newCase(page, pid, system, template, diagnosis) {
  await page.goto(`${BASE}/#/cases`, { waitUntil: "networkidle0" });
  await page.waitForSelector(".cl-new:not([disabled])");
  return async () => {
    await page.click(".cl-new");
    const pidInput = await page.waitForSelector("dialog[open] input");
    await pidInput.type(pid, { delay: 40 });
    await page.waitForSelector(".nc-card", { timeout: 15000 });
    if (system) await pick(page, 0, system);
    if (template) await pick(page, 1, template);
    // the clinical diagnosis prints under CHẨN ĐOÁN, so the report is complete
    const field = await page.evaluateHandle(() => [...document.querySelectorAll("dialog[open] label.field")]
      .find((l) => l.textContent.includes("Chẩn đoán lâm sàng"))?.querySelector("input, textarea"));
    const input = field.asElement();
    if (!input) throw new Error("no clinical diagnosis field");
    await input.click({ clickCount: 3 });
    await input.type(diagnosis, { delay: 15 });
    await sleep(300);
  };
}

async function dictate(page, api, wav, shoot, { recordingShot, transcribingShot }) {
  await page.waitForFunction(() => document.querySelector(".mic-btn") && !document.querySelector(".mic-btn").disabled
    && document.querySelector(".dictate-status")?.textContent.includes("Sẵn sàng"), { timeout: 60000 });
  const mic = await page.$(".mic-btn");
  await mic.click();
  const started = Date.now();
  await page.waitForSelector(".end-btn", { timeout: 20000 });
  await sleep(3500);
  if (recordingShot) await shoot(recordingShot, { targets: { mic: await page.$(".mic-btn"), end: await page.$(".end-btn") } });
  await sleep(Math.max(0, wavSeconds(wav) * 1000 + 600 - (Date.now() - started)));
  await page.click(".end-btn");
  if (transcribingShot) {
    await page.waitForFunction(() => /Đang chuyển|AI đang đọc/.test(document.querySelector(".dictate-status")?.textContent || ""), { timeout: 20000 });
    await shoot(transcribingShot);
  }
  const id = page.url().split("#/cases/")[1].split(/[/?]/)[0];
  await until("the AI to fill the report", async () => {
    const status = await page.$eval(".dictate-status", (e) => e.textContent).catch(() => "");
    return status.includes("Sẵn sàng") && !(await page.$(".wx-ai .spinner"));
  }, 180000, 1000);
  await sleep(1500);
  return { id, view: (await api("GET", `/reports/${id}`)).json };
}

async function captureTirads(manifest) {
  const spec = dictations.tirads;
  const wav = path.join(here, "..", "out", "dictation", "tirads.wav");
  const s = await open(wav);
  const { page, api } = s;
  try {
    await signIn(s);
    if ((await api("GET", "/version")).json.slm_model !== SLM_MODEL) throw new Error(`the app must run ${SLM_MODEL}`);
    const pii = await patientIdentifiers(api);
    const shoot = shooter(page, pii, manifest);
    const fill = await newCase(page, spec.pid, "TI-RADS", "Có nốt", spec.diagnosis);
    await shoot("case-list");
    await fill();
    await shoot("new-case");
    await (await byText(page, "dialog[open] button", "Tạo và mở")).click();
    await page.waitForSelector(".mic-btn", { timeout: 30000 });
    await page.waitForFunction(() => document.querySelector(".dictate-status")?.textContent.includes("Sẵn sàng"), { timeout: 60000 });
    await shoot("ws-empty", { targets: { mic: await page.$(".mic-btn") } });
    const { view } = await dictate(page, api, wav, shoot, { recordingShot: "ws-recording", transcribingShot: "ws-transcribing" });
    const levels = JSON.stringify(view).match(/"tr_level":"(TR\d)"/g) || [];
    for (const want of spec.expect.levels) if (!levels.some((l) => l.includes(want))) throw new Error(`expected ${want}, the app gave ${levels.join(", ") || "none"}`);
    await shoot("ws-filled", { targets: { "confirm-all": await byText(page, "button.link", "Xác nhận tất cả") } });
    const scale = await page.$(".score:not(.lung-bar)");
    await shoot("ws-scale", { element: scale, targets: { tr4: await byText(page, ".score:not(.lung-bar) li", "TR4") } });
    await shoot("ws-reminders", { element: await page.$(".p-reminders") });
    // the mock physician signs the report, as a real one would
    const doctor = await page.$("input[placeholder='Tên bác sĩ']");
    if (doctor && env.V2R_FILM_FULL_NAME) { await doctor.type(env.V2R_FILM_FULL_NAME, { delay: 15 }); await page.keyboard.press("Tab"); await sleep(800); }
    for (const label of ["Xác nhận tất cả", "Xác nhận mặc định"]) {
      const b = await byText(page, "button.link", label);
      if (b) { await b.click(); await sleep(1500); }
    }
    await shoot("ws-confirmed", { targets: { finish: await page.$(".wx-finish") } });
    await page.click(".wx-finish");
    const ok = await until("the completion dialog", () => byText(page, "dialog[open] button", "Hoàn tất"), 20000);
    await ok.click();
    await page.waitForSelector(".sheet", { timeout: 30000 });
    await sleep(2500);
    await shoot("a4-preview", { fullPage: true, targets: { print: await byText(page, ".pv-bar button", "In báo cáo") } });
    await (await byText(page, ".pv-bar button", "In báo cáo")).click();
    await sleep(1500);
    await page.goto(`${BASE}/#/cases`, { waitUntil: "networkidle0" });
    await page.waitForSelector(".cl-status");
    await shoot("case-printed", { targets: { status: await byText(page, ".cl-status", "Đã in") } });
  } catch (err) {
    // the page as it was when a step failed, for debugging (video/out is not committed)
    await page.screenshot({ path: path.join(here, "..", "out", "capture-error.png") }).catch(() => {});
    throw err;
  } finally {
    await s.browser.close();
  }
}

async function captureLungrads(manifest) {
  const spec = dictations.lungrads;
  const wav = path.join(here, "..", "out", "dictation", "lungrads.wav");
  const s = await open(wav);
  const { page, api } = s;
  try {
    await signIn(s);
    const pii = await patientIdentifiers(api);
    const shoot = shooter(page, pii, manifest);
    const fill = await newCase(page, spec.pid, "Lung-RADS", null, spec.diagnosis);
    await fill();
    await (await byText(page, "dialog[open] button", "Tạo và mở")).click();
    await page.waitForSelector(".mic-btn", { timeout: 30000 });
    await dictate(page, api, wav, shoot, {});
    const bar = await page.waitForSelector(".score.lung-bar");
    const text = await bar.evaluate((e) => e.textContent);
    if (!text.includes(spec.expect.category)) throw new Error(`expected Lung-RADS ${spec.expect.category}, the bar reads: ${text.slice(0, 120)}`);
    await shoot("lung-filled");
    await shoot("lung-category", { element: bar });
  } catch (err) {
    // the page as it was when a step failed, for debugging (video/out is not committed)
    await page.screenshot({ path: path.join(here, "..", "out", "capture-error.png") }).catch(() => {});
    throw err;
  } finally {
    await s.browser.close();
  }
}

async function main() {
  await mkdir(screensDir, { recursive: true });
  const file = path.join(screensDir, "screens.json");
  const manifest = existsSync(file) ? JSON.parse(await readFile(file, "utf8")) : { viewport: VIEW, shots: {} };
  manifest.viewport = VIEW;
  try {
    if (!ONLY || ONLY === "tirads") { console.log("TI-RADS"); await captureTirads(manifest); }
    if (!ONLY || ONLY === "lungrads") { console.log("Lung-RADS"); await captureLungrads(manifest); }
  } finally {
    await writeFile(file, `${JSON.stringify(manifest, null, 2)}\n`);
  }
  const sizes = {};
  for (const shot of Object.values(manifest.shots)) sizes[shot.file] = pngSize(await readFile(path.join(screensDir, shot.file)));
  const errors = checkManifest(manifest, sizes);
  console.log(errors.length ? errors.join("\n") : "ok");
}

await main();
