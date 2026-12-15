// Renders video/src/intro.html to ui/public/media: MP4 (H.264 + AAC), WebM (VP9 + Opus) and a
// poster. The page is a timeline of CSS animations; each frame is produced by seeking all of
// them to one instant and taking a screenshot, so the output does not depend on machine speed.
// timeline.mjs stretches the picture to fit the narration; audio.mjs builds the soundtrack.
//
//   node render.mjs              full render
//   node render.mjs --audio      soundtrack only, to video/out/soundtrack.wav
//   node render.mjs --still 31   one frame (seconds on the page's own timeline) to video/out/
//   node render.mjs --draft 18.5   silent draft of the first seconds of a page, to video/out/draft.mp4
//   node render.mjs --serve      preview server only (open the printed URL; add ?t=31 to pause)
import { spawn } from "node:child_process";
import { existsSync } from "node:fs";
import { mkdir, readFile, stat, writeFile } from "node:fs/promises";
import http from "node:http";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { buildSoundtrack } from "./audio.mjs";
import { chapters, loadTimeline } from "./timeline.mjs";

const FPS = 30;
const POSTER_AT_S = 26.9;  // on the page's own timeline: the filled TI-RADS workspace
const WIDTH = 1920;
const HEIGHT = 1080;
const NAME = "voice2rads-intro";

const here = path.dirname(fileURLToPath(import.meta.url));
const repo = path.resolve(here, "..");
const outDir = path.join(here, "out");
// V2R_MEDIA_DIR renders elsewhere (e.g. while a player holds the published files open)
const mediaDir = process.env.V2R_MEDIA_DIR ? path.resolve(process.env.V2R_MEDIA_DIR) : path.join(repo, "ui", "public", "media");

const MIME = { ".html": "text/html; charset=utf-8", ".css": "text/css", ".js": "text/javascript", ".woff2": "font/woff2", ".svg": "image/svg+xml", ".png": "image/png", ".json": "application/json" };

/** Maps a URL path to a file: the film source, the captured app screens (capture/capture.mjs) and the
 *  app's own font files (no copies). */
function resolveFile(urlPath) {
  if (urlPath === "/") return path.join(here, "src", "intro.html");
  if (urlPath === "/fonts.css") return path.join(repo, "ui", "src", "fonts.css");
  const root = urlPath.startsWith("/fonts/") ? path.join(repo, "ui", "public")
    : urlPath.startsWith("/screens/") ? here : path.join(here, "src");
  const file = path.join(root, path.normalize(urlPath));
  return file.startsWith(root) ? file : null;
}

function startServer(port = 0) {
  const server = http.createServer(async (req, res) => {
    const file = resolveFile(decodeURIComponent(new URL(req.url, "http://x").pathname));
    try {
      const body = await readFile(file);
      res.writeHead(200, { "Content-Type": MIME[path.extname(file)] ?? "application/octet-stream" });
      res.end(body);
    } catch {
      res.writeHead(404).end("not found");
    }
  });
  return new Promise((resolve) => server.listen(port, "127.0.0.1", () => resolve(server)));
}

function findBrowser() {
  const candidates = [
    process.env.CHROME_PATH,
    "C:/Program Files/Google/Chrome/Application/chrome.exe",
    "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe",
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/usr/bin/google-chrome",
    "/usr/bin/chromium",
    "/usr/bin/chromium-browser",
  ];
  const found = candidates.find((p) => p && existsSync(p));
  if (!found) throw new Error("No Chrome/Edge/Chromium found; set CHROME_PATH to the browser executable.");
  return found;
}

/** Runs ffmpeg; `feed` may write frames to its stdin. Rejects on a non-zero exit code. */
function ffmpeg(args, feed) {
  return new Promise((resolve, reject) => {
    const proc = spawn("ffmpeg", ["-hide_banner", "-loglevel", "error", "-y", ...args], { stdio: ["pipe", "inherit", "inherit"] });
    proc.on("error", reject);
    proc.on("close", (code) => (code === 0 ? resolve() : reject(new Error(`ffmpeg exited with code ${code}`))));
    Promise.resolve(feed?.(proc.stdin)).then(() => proc.stdin.end(), reject);
  });
}

async function openFilm(port, page) {
  const { default: puppeteer } = await import("puppeteer-core");
  const browser = await puppeteer.launch({
    executablePath: findBrowser(),
    headless: true,
    args: ["--hide-scrollbars", "--force-color-profile=srgb", "--font-render-hinting=none"],
  });
  const tab = await browser.newPage();
  await tab.setViewport({ width: WIDTH, height: HEIGHT, deviceScaleFactor: 1 });
  await tab.goto(`http://127.0.0.1:${port}/${page}?render`, { waitUntil: "networkidle0" });
  await tab.evaluate(async () => {
    await window.placed;
    await Promise.all([...document.fonts].map((face) => face.load()));
    await document.fonts.ready;
  });
  const frameAt = async (seconds, options) => {
    await tab.evaluate((t) => window.seek(t), seconds);
    return tab.screenshot(options);
  };
  return { browser, frameAt };
}

/** WebVTT captions of the narration, timed on the final timeline. */
function captions({ lines }) {
  const stamp = (s) => `${String(Math.floor(s / 60)).padStart(2, "0")}:${(s % 60).toFixed(3).padStart(6, "0")}`;
  const cues = lines.map((line) => `00:${stamp(line.startsAt)} --> 00:${stamp(line.startsAt + line.seconds)}\n${line.text}\n`);
  return ["WEBVTT\n", ...cues].join("\n");
}

const sizeMb = async (file) => `${((await stat(file)).size / 1048576).toFixed(2)} MB`;

async function main() {
  const pageArg = process.argv.find((arg) => arg.startsWith("--page="));
  const page = pageArg ? pageArg.slice(7) : "intro.html";
  const args = process.argv.slice(2).filter((arg) => arg !== pageArg);
  if (args[0] === "--serve") {
    const server = await startServer(5180);
    console.log(`Preview: http://127.0.0.1:${server.address().port}/  (add ?t=<seconds> to pause on one instant)`);
    return;
  }
  const server = await startServer();
  const { browser, frameAt } = await openFilm(server.address().port, page);
  try {
    await mkdir(outDir, { recursive: true });
    if (args[0] === "--still") {
      for (const t of args.slice(1)) {
        await frameAt(Number(t), { type: "png", path: path.join(outDir, `still-${t}.png`) });
        console.log(`video/out/still-${t}.png`);
      }
      return;
    }
    if (args[0] === "--draft") {
      const frames = Math.round(Number(args[1]) * FPS);
      await ffmpeg(["-f", "image2pipe", "-framerate", String(FPS), "-c:v", "png", "-i", "-", "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p", "-movflags", "+faststart", path.join(outDir, "draft.mp4")], async (stdin) => {
        for (let frame = 0; frame < frames; frame += 1) {
          const png = await frameAt(frame / FPS, { type: "png", optimizeForSpeed: true });
          if (!stdin.write(png)) await new Promise((resolve) => stdin.once("drain", resolve));
        }
      });
      console.log("video/out/draft.mp4");
      return;
    }
    await mkdir(mediaDir, { recursive: true });
    const timeline = loadTimeline();
    const soundtrack = path.join(outDir, "soundtrack.wav");
    buildSoundtrack(timeline, outDir, soundtrack);
    console.log(`soundtrack ${timeline.duration.toFixed(2)} s`);
    if (args[0] === "--audio") return;
    const master = path.join(outDir, "master.mkv");
    const total = Math.round(timeline.duration * FPS);
    // near-lossless intermediate, so both deliverables are encoded from the same frames
    await ffmpeg(
      ["-f", "image2pipe", "-framerate", String(FPS), "-c:v", "png", "-i", "-", "-c:v", "libx264", "-preset", "veryfast", "-crf", "8", "-pix_fmt", "yuv444p", master],
      async (stdin) => {
        for (let frame = 0; frame < total; frame += 1) {
          const png = await frameAt(timeline.toOld(frame / FPS), { type: "png", optimizeForSpeed: true });
          if (!stdin.write(png)) await new Promise((resolve) => stdin.once("drain", resolve));
          if (frame % 150 === 0) console.log(`frame ${frame}/${total}`);
        }
      },
    );
    const mp4 = path.join(mediaDir, `${NAME}.mp4`);
    const webm = path.join(mediaDir, `${NAME}.webm`);
    const poster = path.join(mediaDir, `${NAME}-poster.jpg`);
    await ffmpeg(["-i", master, "-i", soundtrack, "-c:v", "libx264", "-preset", "slow", "-crf", "27", "-profile:v", "high", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k", "-shortest", "-movflags", "+faststart", mp4]);
    await ffmpeg(["-i", master, "-i", soundtrack, "-c:v", "libvpx-vp9", "-crf", "41", "-b:v", "0", "-row-mt", "1", "-pix_fmt", "yuv420p", "-c:a", "libopus", "-b:a", "96k", "-shortest", webm]);
    await frameAt(POSTER_AT_S, { type: "jpeg", quality: 88, path: poster });
    await writeFile(path.join(mediaDir, `${NAME}.vi.vtt`), captions(timeline), "utf8");
    // the landing page seeks to these and reads the length from here
    await writeFile(path.join(mediaDir, `${NAME}.chapters.json`), `${JSON.stringify(chapters(timeline), null, 2)}
`, "utf8");
    for (const file of [mp4, webm, poster]) console.log(`${path.relative(repo, file)}  ${await sizeMb(file)}`);
  } finally {
    await browser.close();
    server.close();
  }
}

await main();
