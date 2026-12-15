# Landing film v2 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Re-make the landing intro film around real, PII-blurred screens of the current app (TI-RADS and Lung-RADS, Tối ưu pipeline, complete A4 report). Bring the landing copy to the multi-RADS scope without "\*-RADS".

**Architecture:** A new capture step (`video/capture/`) drives a locally running app in headless Chrome. A synthetic dictation WAV is fed in as a fake microphone, and the script writes element-aligned PNG stills plus a manifest. The existing HTML film (`video/src/intro.html`) places those stills in a monitor frame and animates camera, cursor and highlights on the existing `--at/--out` timeline. The render stays offline and deterministic. The landing page reads the film's chapters from a JSON file that the render writes.

**Tech Stack:** Node 20 + puppeteer-core 24.10, VieNeu-TTS via `uv`, ffmpeg, React/Vite UI, `node --test`.

**Spec:** `docs/superpowers/specs/2026-12-10-landing-film-v2-design.md`

## Global Constraints

- No browser chrome, address bar, host or URL in any still, frame, file name or manifest field.
- Capture viewport 1600×900 CSS px, deviceScaleFactor 2. Close-ups are element screenshots/rects of real DOM elements plus padding, never free crops.
- Blur (`filter: blur(6px)`) applied before every capture to: patient name, PID, date of birth, address, phone. This holds even though the seed patients are fictional.
- No vendor or hospital branding on screen or in narration (no ElevenLabs, OpenAI, Vinmec, Times City).
- Never write "\*-RADS". The scope is "các hệ thống RADS của ACR" plus named systems.
- Film makes no claim about where data is processed. No "không gửi ra ngoài".
- Figures only from `eval/results/2026-12-08-kpi-benchmark.md`, with "Đo trên 38 ca ghi âm thử nghiệm TI-RADS, 12/2026": edit rate 2,5 %, wait p95 16 s, cost p95 250 ₫.
- The 3–5 / ~60 survey figures do not appear anywhere.
- Narration `say` spells the product "Voice tu RADS". Product name on screen: "Voice2RADS".
- Film ≈ 60 s; product UI on screen by ≈ 8 s.
- Audio clips and dictation WAVs are never committed. Stills, manifest, rendered MP4/WebM/poster/VTT/chapters are committed.
- Repo docs in English. On-screen and narration text in Vietnamese with correct diacritics.
- One PR from `feat/landing-film-v2` into `develop`.

## Review Focus

1. **A PII element the blur list misses** (e.g. the patient name in the A4 preview header, the PID chip in the case header, the case-list row): every capture must be checked. Task 1 adds `check-screens.mjs`, which fails when a known PII string from the seed patient (name, PID, DOB) is present unblurred in the page text at capture time.
2. **The LLM answer differs from the documented expected result** (e.g. TR3 instead of TR4, or a missing nodule): the film would then show numbers its narration contradicts. The capture asserts the expected extraction before shooting (Task 1, step 5).
3. **The app is started with the default local SLM (`qwen3.5:4b`) instead of the benchmarked one**: the capture must refuse to run unless `GET /api/v1/version` (or settings endpoint) reports the expected SLM model and the accurate ASR mode is available (Task 1, preflight).
4. **The real hospital header leaks** because the header request URL changes: the interception must fail the capture if the header endpoint was never hit (Task 1).
5. **Chapter buttons on the landing seek to stale times after a re-render**: chapters come from the render's JSON, not constants (Task 3, test).

---

### Task 1: Capture real app stills

**Files:**
- Create: `video/capture/dictations.json`, `video/capture/dictate_tts.py`, `video/capture/report_header.film.json`, `video/capture/capture.mjs`, `video/capture/blur.css`, `video/capture/check-screens.mjs`, `video/capture/check-screens.test.mjs`
- Create (output, committed): `video/screens/*.png`, `video/screens/screens.json`
- Modify: `video/package.json` (scripts `dictation`, `capture`, `test`), `video/.gitignore` (`out/` already ignored; keep WAVs under `video/out/dictation/`)

**Interfaces:**
- Produces `video/screens/screens.json`:
  ```json
  { "viewport": {"width":1600,"height":900,"scale":2},
    "shots": { "<name>": { "file": "<name>.png", "width": <px>, "height": <px>,
               "targets": { "<target>": {"x":..,"y":..,"w":..,"h":..} } } } }
  ```
  Target rects are in CSS px relative to that shot's top-left.
- Shot names (fixed, used by Task 2): `case-list`, `new-case`, `ws-empty` (TI-RADS case just opened, reminders show red items), `ws-recording` (mic on, Tối ưu), `ws-transcribing` (the post-stop recognising/AI state), `ws-filled`, `ws-scale` (element: TR1–TR5 scale + points chips of Nốt 1), `ws-reminders` (element: reminders panel after fill, items crossed out), `ws-confirmed` (after "Xác nhận tất cả"), `lung-filled`, `lung-category` (element: Lung-RADS category bar), `a4-preview` (full-page, tall), `case-printed` (case list with the row at *Đã in*).
- Target names: `mic` (ws-empty, ws-recording), `end` ("Kết thúc đọc", ws-recording), `confirm-all` (ws-filled), `finish` ("Hoàn tất", ws-confirmed), `print` ("In báo cáo", a4-preview), `tr4` (ws-scale), `status` (case-printed row status).

- [ ] **Step 1: Write the failing manifest check test** in `video/capture/check-screens.test.mjs` (`node --test`):
  - `checkManifest(manifest, fileSizes)` returns `[]` for a valid manifest with all 13 shot names.
  - It returns an error naming the shot for a missing shot, for a PNG whose size ≠ `width*2 × height*2`, and for a target rect outside its shot.
  - It returns an error when any string field matches `/https?:|localhost|127\.0\.0\.1/`.
  - `findPii(text, pii)` returns the matched values when the page text contains `"Nguyễn Thị Lan"`, `"24010501"` or `"14/03/1979"`, and `[]` otherwise.
- [ ] **Step 2: Run** `npm --prefix video test` → FAIL (module not found).
- [ ] **Step 3: Implement** `export function checkManifest(manifest, fileSizes): string[]` and `export function findPii(text: string, pii: string[]): string[]` in `check-screens.mjs`. A CLI entry (`node capture/check-screens.mjs`) reads `video/screens/` and exits 1 on errors.
- [ ] **Step 4: Run** `npm --prefix video test` → PASS.
- [ ] **Step 5: Dictation audio.**
  - `dictations.json` holds `{ "tirads": [17 lines verbatim from docs/manual-tests/three-templates.md §1], "lungrads": [the `input` of the first record of data/forms/lungrads-2022/prompts/extraction/v1/few_shots.jsonl, split at ". "] }`, plus `"expect"` per case. TI-RADS: nodule 1 `TR4` 4 points, nodule 2 `TR2`. Lung-RADS: the category the app computes for a 9×7 mm solid baseline nodule. Per Lung-RADS v2022 a baseline solid nodule of 8 to <15 mm is 4A. Assert the app gives 4A; if it does not, stop and report (do not film a wrong category).
  - `dictate_tts.py` (same `uv`/VieNeu invocation as `voice.mjs`, voice "Ngọc Huyền") writes `video/out/dictation/<case>.wav`: 48 kHz mono, each line followed by 0.9 s silence.
  - Script `npm run dictation`.
- [ ] **Step 6: `capture.mjs`** (`npm run capture -- --url http://127.0.0.1:8000 --user <u> --password-env V2R_FILM_PASSWORD`). The password comes from an env var and is never printed.
  - Chrome flags: `--use-fake-ui-for-media-stream --use-fake-device-for-media-stream --use-file-for-fake-audio-capture=<wav>` (relaunch per case), `--hide-scrollbars`, headless.
  - Preflight: the accurate ASR mode is available and the configured SLM model is `gpt-6-luna`. Check from the API the app exposes (find it in `backend/app/api/v1/`; if none exposes the SLM model, check `.env` values passed in via `--expect-env` and document it). Otherwise exit with a clear message.
  - `page.setRequestInterception`: answer the report-header request (`catalog.py:get_report_header` route) with `report_header.film.json`. Record that it was hit, and fail at the end if not.
  - Flow TI-RADS: sign in (answer consent if shown) → case list (`case-list`) → Tạo ca mới, PID 24010501, template "Có nốt tuyến giáp" (`new-case`) → open (`ws-empty`) → select Tối ưu → mic on (`ws-recording` ~3 s in) → wait WAV length + 0.5 s → Kết thúc đọc (`ws-transcribing`) → wait for the SLM ready state → assert the expected TR levels from `GET /api/v1/reports/{id}` → `ws-filled`, `ws-scale`, `ws-reminders` → Xác nhận tất cả (`ws-confirmed`) → Hoàn tất → preview (`a4-preview`, full-page) → In báo cáo (handle the print dialog by stubbing `window.print` via `evaluateOnNewDocument`) → case list (`case-printed`).
  - Flow Lung-RADS: new case for PID 24010502, system Lung-RADS → same dictation steps → `lung-filled`, `lung-category`.
  - Before each shot inject `blur.css`. Its selectors cover every element showing name, PID, DOB, address, phone in case list, workspace header, report patient block and A4 header. Then run `findPii` on the text of unblurred elements (`document.body.innerText` minus elements matched by the blur selectors). Abort on a hit.
  - Write PNGs and `screens.json`. Then run `check-screens.mjs`.
- [ ] **Step 7: Run it.** Start the app with `.env` set to the accurate pipeline and `V2R_DEMO_MODE=false`, then `make reset-demo`, then `npm run dictation && npm run capture -- …`. Expected: 13 PNGs; `node capture/check-screens.mjs` prints `ok`.
- [ ] **Step 8: Look at every PNG** (Read tool). Check: no URL, no readable PII, layout not cut, diacritics right, real hospital name absent.
- [ ] **Step 9: Commit** capture sources, `video/screens/`, package.json.
  `git commit -m "feat(video): capture blurred real app screens for the intro film"`

### Task 2: Rebuild the film on the real screens

**Files:**
- Modify: `video/src/intro.html` (all scenes), `video/src/intro.css` (`.screen` frame, `.cursor`, `.ring`, `.zoom` primitives), `video/src/scenes.css` (room scene shortened; camera keyframes), `video/src/narration.json` (9 lines, spec table), `video/timeline.mjs` (`PICTURE_END_S`), `video/audio.mjs` (`intensity` points and `effects` cues retimed), `video/render.mjs` (serve `/screens/*` from `video/screens`; `.png`/`.json` MIME; `POSTER_AT_S` → a frame of scene 5; write chapters JSON)
- Create: `video/timeline.test.mjs`

**Interfaces:**
- Consumes `video/screens/screens.json` and the shot/target names of Task 1. In `intro.html`, `<img class="still" data-shot="ws-filled">` and `<i class="cursor" data-target="ws-filled:confirm-all">`. A small inline script runs before `window.seek` is used: it fetches `screens.json` and sets `--x/--y/--w/--h` on every `[data-target]` element in shot pixels. The render already waits for `networkidle0`.
- Produces `ui/public/media/voice2rads-intro.chapters.json`: `{ "duration": <s>, "chapters": [{ "title": "Đọc kết quả", "start": <s> }, { "title": "Xem lại", … }, { "title": "Xác nhận và in", … }] }`, times on the final timeline.

- [ ] **Step 1: Failing test** `video/timeline.test.mjs`: `chapters({ toNew: (t) => t * 2, duration: 120 }, [["Đọc kết quả", 15], ["Xem lại", 24], ["Xác nhận và in", 39]])` deep-equals `{ duration: 120, chapters: [{title:"Đọc kết quả",start:30},{title:"Xem lại",start:48},{title:"Xác nhận và in",start:78}] }`. Values are rounded to 0.1 s.
- [ ] **Step 2: Run** `npm --prefix video test` → FAIL.
- [ ] **Step 3: Implement** `export function chapters(timeline, marks: [string, number][])` in `timeline.mjs`. Export `CHAPTER_MARKS` (old-timeline starts of the three chapter cards) from `timeline.mjs`. `render.mjs` writes the JSON next to the VTT.
- [ ] **Step 4: Run** → PASS.
- [ ] **Step 5: Narration.** Replace `narration.json` with the 9 lines of the spec's shot table. `at` = the scene starts there (0.5, 7.2, 11, 15, 24, 34, 39, 48, 54). `say` is used where needed ("Voice tu RADS", "Ti-rát", "A bốn", "hai phẩy năm phần trăm"). Set `PICTURE_END_S = 61`. Run `npm --prefix video run voice` (needs `uv`; ~1 min CPU).
- [ ] **Step 6: Scenes.** Rewrite `intro.html` per the spec table. Scene 1 reuses the room drawing, cut to 7 s. The survey stat chips and their label are removed; the "?" bubble stays. Scene 2: title "Voice2RADS", the subtitle and chips "TI-RADS" "Lung-RADS". Scenes 3–8 use `.screen` (a 1600×900 still at 2×, shown in a monitor bezel without any browser bar, on the dark background) with zoom moves onto `ws-scale`, `ws-reminders`, `lung-category`. Cursor clicks on targets. The `a4-preview` is panned top to bottom. Scene 8 is the figures card with the spec's small print. Scene 9 has the three steps, roadmap chips "PI-RADS · BI-RADS · LI-RADS · O-RADS — đang phát triển" and the disclaimer plus "Minh họa bằng ca mẫu giả lập". Captions follow the narration.
- [ ] **Step 7: Sound.** Move `effects()` cues to the new scene instants: chapter cards, mic tone, clicks on targets, reminder chimes, print sound at the *Đã in* status. Re-point `intensity()` to the new scene starts. Mix constants unchanged.
- [ ] **Step 8: Check stills.** Run `npm --prefix video run still -- 3 9 13 18 22 28 32 36 42 46 51 57`, then Read each PNG. Check: no clipped text, diacritics, no URL, PII blurred, cursor on its target.
- [ ] **Step 9: Render.** `npm --prefix video run render` (~6 min). Expected output: MP4, WebM, poster, VTT, chapters JSON. Duration 55–65 s. MP4 ≤ 8 MB.
- [ ] **Step 10: Contact sheet.** Regenerate `video/preview/frames.jpg` with an ffmpeg tile of 16 frames (`-vf "fps=16/<duration>,scale=640:-1,tile=4x4"`).
- [ ] **Step 11: Commit** `feat(video): rebuild the intro film on real app screens, multi-RADS scope`.

### Task 3: Landing, sign-in and docs copy

**Files:**
- Create: `ui/src/landing/film.js`, `ui/src/landing/film.test.js`
- Modify: `ui/src/views/Landing.jsx`, `ui/src/views/landing.css`, `ui/src/views/Auth.jsx:49`, `README.md` (video section, workflow mermaid nodes C/D, Key features rows on dictation/extraction/SLM: describe Nhanh local + Tối ưu speech API + LLM), `video/README.md`, `docs/assets/demo/demo-video-thumbnail.jpg`, `video/preview/landing-*.jpg`

**Interfaces:**
- Consumes `ui/public/media/voice2rads-intro.chapters.json` (Task 2), imported statically: `import film from "../../public/media/voice2rads-intro.chapters.json"`.
- Produces `export function systemNames(systems): string` (live systems joined with " · ", e.g. `"TI-RADS · Lung-RADS"`) and `export function filmLabel(duration: number): string` → `"Video giới thiệu, ví dụ với TI-RADS và Lung-RADS, 1 phút 2 giây, có lời đọc tiếng Việt"` (seconds rounded; under 60 s → "58 giây").

- [ ] **Step 1: Failing tests** `ui/src/landing/film.test.js`:
  - `systemNames([{name:"TI-RADS",live:true},{name:"PI-RADS",live:false},{name:"Lung-RADS",live:true}]) === "TI-RADS · Lung-RADS"`
  - `filmLabel(62.4)` contains `"1 phút 2 giây"`; `filmLabel(58)` contains `"58 giây"`.
  - A test that reads `Landing.jsx` and `Auth.jsx` as text and asserts neither contains `"*-RADS"`. This pins the copy rule.
- [ ] **Step 2: Run** `npm --prefix ui test` → FAIL.
- [ ] **Step 3: Implement** `film.js` and copy:
  - hero h1 "Báo cáo chẩn đoán hình ảnh có cấu trúc, theo các hệ thống RADS của ACR", with `c-grad` on "các hệ thống RADS của ACR". Below the CTAs, `<p className="c-live">Đang dùng: {systemNames(systems)}</p>`.
  - Feature card title "Đúng từ vựng và thang điểm ACR".
  - Lock card → `["lock", "Chọn nơi xử lý", "Chế độ Nhanh nhận dạng ngay trên máy của khoa. Chế độ Tối ưu dùng dịch vụ nhận dạng giọng nói và mô hình ngôn ngữ qua API, cho độ chính xác cao hơn."]`. The demo variant is unchanged.
  - Film: figcaption "Ví dụ: TI-RADS và Lung-RADS". `aria-label={filmLabel(film.duration)}`. Under the film, an `<ol className="c-chapters">` of buttons from `film.chapters`. A click sets `video.currentTime = start` and plays, as the play button does (unmuted).
  - Remove the "Ba bước" section, its nav link and `.c-steps` CSS. Add `.c-chapters` (the three-step look moves here: number, title).
  - Auth headline "Báo cáo chẩn đoán hình ảnh theo các hệ thống RADS của ACR, bằng giọng nói".
- [ ] **Step 4: Run** `npm --prefix ui test` → PASS. `npm --prefix ui run build` → OK.
- [ ] **Step 5: Docs.**
  - README video section: new duration, a thumbnail from the new poster, a sentence that the film shows real screens with blurred identifiers.
  - Mermaid nodes C/D and the three feature rows describe Nhanh (local) and Tối ưu (speech API + LLM fills the draft, ADR 0011).
  - `video/README.md`: the capture step and its requirements (running app, accurate pipeline, `V2R_FILM_PASSWORD`). Updated file table and content rules: real screens, blur list, header override, no data-location claim, figures only from `eval/results` with conditions, multi-RADS, survey figures removed. Duration 86 s → new.
- [ ] **Step 6: Verify in the browser.** `make ui-build`, `preview_start voice2tirads`, open `#/`, read the page.
  - Hero and live line are correct. No "\*-RADS". The film plays. Each chapter button seeks to its chapter. Check light/dark themes and phone width.
  - Screenshot the landing in light, dark and phone into `video/preview/landing-*.jpg`.
- [ ] **Step 7: Commit** `feat(ui): multi-RADS landing copy, film chapters; docs for the new film`.

### Task 4: Branch review and PR

- [ ] Run `npm --prefix ui test`, `npm --prefix video test`, `node video/capture/check-screens.mjs`, `make check` (backend unchanged; confirms nothing else broke).
- [ ] Watch the rendered MP4 frames at 1 fps (ffmpeg → contact sheet) one last time against the anti-goals list in the spec.
- [ ] Push and open one PR into `develop` with the contact sheet and landing screenshots.
