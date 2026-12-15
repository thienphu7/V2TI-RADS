# Landing film v2 and multi-RADS landing copy: design

Date: 2026-12-10 · Status: draft, waiting for the product owner's approval

## Why

The intro film on the landing page (`video/`, rendered to `ui/public/media/voice2rads-intro.*`)
is the first thing a hospital sees when the team pitches Voice2RADS. Today it:

- describes a pipeline the product no longer runs (live text from Zipformer/PhoWhisper, rules first
  and the SLM only for gaps). Since ADR 0011 and PR #101, **Tối ưu** sends the whole dictation pass
  to a medical speech API once the physician stops, and the LLM alone fills the draft. **Nhanh** is
  the local engine;
- claims "mọi dữ liệu xử lý ngay trên máy, không gửi ra ngoài", which is false for Tối ưu;
- still shows and says "Voice2TI-RADS" (the rendered files predate the rename);
- shows drawn mock panels, not the real app, and only TI-RADS;
- opens on survey figures from one thyroid department, labelled as an internal survey. This does
  not fit a pitch to other hospitals;
- runs 86 s, and the product first appears after 17 s.

The landing copy also says "ACR \*-RADS", which reads as a placeholder.

Success: a visitor from another hospital understands in about a minute that this is real
software, that it covers several ACR RADS systems, what the physician does in three steps, and
what was measured. Nothing in the film is untrue for the deployment they would buy.

## Goals

1. Film shows **real screens of the app** (TI-RADS and Lung-RADS), captured from a running instance.
2. Film and landing describe the **current** pipeline and present the scope as several named RADS
   systems, never "\*-RADS".
3. The printed report shown is a **complete** report. Patient identifiers are blurred.
4. The opening is **general context** for any imaging department, not one department's survey.
5. About **60 s**; the product is on screen by about 8 s.
6. Measured figures appear only with their conditions (from `eval/results/2026-12-08-kpi-benchmark.md`).

## Non-goals

- New app features or UI redesign. The film shows the app as it is on `develop`.
- English version of the film.
- Live screen recording (video capture of the browser).

## Anti-goals (failure even if it renders)

- Any browser chrome, address bar, host name or URL visible in the film.
- Screens cropped mid-layout, or stretched/squeezed away from the app's real responsive layout.
- Readable PII: name, PID, date of birth, address, phone. This applies even to the fictional seed
  patients.
- Vendor branding (ElevenLabs, OpenAI). The Vinmec logo and report header stay (user decision, 2026-12-10).
- Claims the product does not keep: on-device processing for every mode, diagnosis, image
  analysis, "replaces the secretary", or figures without their measurement conditions.

## Approaches considered

| Approach | Trade-off | Verdict |
| --- | --- | --- |
| **A. Capture real stills with Puppeteer, animate them in the existing HTML film** (camera pans/zooms, cursor, highlights over the stills) | Deterministic and offline at render time; reuses `render.mjs`, timeline and audio; re-capture when the UI changes. Motion inside the app (fields filling) is staged from several stills, not recorded. | **Picked** |
| B. Screen-record the app (CDP screencast) and cut the clips into the film | Real motion, but frame timing depends on machine and API latency. Not reproducible, harder to blur PII frame by frame, and the URL bar risk is higher. | Rejected |
| C. Redraw the mock panels to look like the app | No capture step, but it is still a mock. That is exactly what the owner wants to replace. | Rejected |

## Design

### 1. Screen capture: `video/capture.mjs` (new)

- Drives a running local instance (`--url`, default `http://127.0.0.1:8000`) with `puppeteer-core`,
  in **headless Chrome with no window chrome**. Only the page viewport is captured, so no URL can
  appear. The URL is not written into any output file name or metadata.
- Viewport **1600×900 CSS px, deviceScaleFactor 2** (3200×1800 PNG). 16:9 matches the film, and
  1600 px is above the app's widest breakpoint (1440 px), so the full desktop layout is the one a
  physician sees. Close-ups
  are **element screenshots** (bounding box of a real DOM element plus padding), never arbitrary
  crops through a layout. Light theme, which is what departments use. The film frames it on its dark
  background as a monitor without a browser bar.
- Data: the seed demo patients (`V2R_SEED_DEMO`), `V2R_DEMO_MODE=false` so no demo banner or
  watermark shows. The report keeps the app's own Vinmec logo and header
  (`data/templates/report_header.json`, filled with the name, address and hotline Vinmec publishes;
  no published fax or emergency number, so those stay empty and the report prints only filled numbers).
- Dictation goes through the real pipeline in **Tối ưu** mode. The script streams a synthetic
  dictation (VieNeu-TTS voice already used for the narration) over the dictation WebSocket, as
  `eval/e2e/replay_app.py` does. The ASR and LLM API keys come from the developer's `.env`. The capture
  uses the configuration that the figures in scene 8 measure (`scribe_v2_medical` with keyterms +
  `gpt-6-luna`; `.env.example` still defaults the SLM to a local `qwen3.5:4b`), so the film shows the
  pipeline it quotes.
  Scripts:
  - TI-RADS: the 17-line script of `docs/manual-tests/three-templates.md` §1, which has documented
    expected results (right-lobe solid hypoechoic nodule 12 mm, 4 points, TR4, follow-up; a TR2
    left-lobe nodule; normal gland and lymph nodes). The A4 report is therefore complete. This
    replaces the old film's 11.3 mm case, whose expected output was never checked against the app.
  - Lung-RADS: one short screening case with a solid nodule. The builder writes it from the
    Lung-RADS form pack and `backend/tests` fixtures, so the category it yields is checked.
- **PII blur**: before each screenshot the script injects a stylesheet that applies
  `filter: blur(6px)` to the elements holding patient name, PID, date of birth, address and phone
  (case header, report patient block, case list rows, printed header). The selectors live in one
  list in the script. Layout is unchanged because blur keeps the box.
- Output: `video/screens/*.png` with a manifest (`screens.json`: name, viewport or element, what
  state it shows). These are committed so a render needs no app or API. `npm run capture`
  regenerates them.
- Each state needed by the film is one named capture. The list is fixed in the script; the shot list
  below names them.

### 2. Film: script and shot list (about 60 s)

Narration in Vietnamese, synthetic voice as today. `say` spells "Voice tu RADS" (the old
"Ti-rát" spelling goes). Captions carry the story when muted.

| # | ~Time | Picture | Narration (draft) |
| --- | --- | --- | --- |
| 1 | 0–7 | Existing room illustration, shortened: physician dictates, secretary types, a "?" bubble. | "Ở nhiều khoa chẩn đoán hình ảnh, bác sĩ vừa khám vừa đọc kết quả cho thư ký gõ. Nghe chưa rõ lại phải hỏi lại, ca nào cũng vậy, mỗi ngày hàng chục ca." |
| 2 | 7–11 | Title "Voice2RADS"; subtitle "Báo cáo chẩn đoán hình ảnh có cấu trúc theo các hệ thống RADS của ACR"; chips TI-RADS · Lung-RADS. | "Voice2RADS: bác sĩ vẫn đọc như mọi ngày, báo cáo vào đúng mẫu." |
| 3 | 11–15 | Real: case list (PII blurred) → new-case dialog by PID, system TI-RADS. | "Tạo ca theo mã bệnh nhân, chọn hệ RADS." |
| 4 | 15–24 | Chapter 1 *Đọc kết quả*. Real workspace: mic bar recording in Tối ưu → "đang nhận dạng" state → fields and report filled. Zoom on the filled report text. | "Bác sĩ bấm micro và đọc tự nhiên. Đọc xong, giọng nói được nhận dạng bằng mô hình chuyên ngành y, rồi mô hình ngôn ngữ điền vào mẫu." |
| 5 | 24–34 | Chapter 2 *Xem lại*. Zooms: TR1–TR5 scale with TR4 and 4 points; dashed values from dictation; reminders red/yellow/grey, then one crossed out. | "Điểm và mức được tính theo ACR. Giá trị lấy từ lời đọc chờ bác sĩ xác nhận; mục thiếu hay mâu thuẫn được nhắc theo ba mức." |
| 6 | 34–39 | Real Lung-RADS workspace: category bar and findings. | "Cùng một cách đọc cho CT phổi liều thấp với Lung-RADS, và các hệ RADS khác đang được phát triển." |
| 7 | 39–48 | Chapter 3 *Xác nhận và in*. Hoàn tất → full A4 preview (complete report, PII blurred), slow pan top to bottom → status *Đã in*. | "Bác sĩ hoàn tất, xem trước bản in A4 đầy đủ, rồi in." |
| 8 | 48–54 | Measured results card: edit rate 2.5 %, wait p95 16 s, cost p95 250 ₫ per case. Small print: "Đo trên 38 ca ghi âm thử nghiệm TI-RADS, 12/2026". | "Trên 38 ca thử nghiệm, bác sĩ chỉ phải sửa khoảng 2,5 phần trăm số trường." |
| 9 | 54–60 | Close: Voice2RADS, the three steps, roadmap chips (PI-RADS, BI-RADS, LI-RADS, O-RADS "sắp có"), disclaimer. | "Voice2RADS là công cụ hỗ trợ: không phân tích ảnh, không chẩn đoán. Quyết định thuộc về bác sĩ." |

Notes:

- Scene 1's figures are general ("hàng chục ca", "hỏi lại") with no source label. The 3–5 / ~60
  survey numbers are dropped from the film.
- The film makes **no claim about where data is processed**. That depends on the deployment
  (Nhanh is local; Tối ưu uses APIs), and the landing page states it per deployment (below).
- Scenes with app stills reuse the film's timeline primitives (`--at`/`--out`). Stills are placed as
  `<img>` in a `.screen` frame. Camera moves are CSS transforms on that frame. A drawn cursor and
  highlight rings point at real element positions from `screens.json`.
- Music and effects (`audio.mjs`) are re-placed for the new timings. Gains and mix rules stay.
- Poster: a frame of scene 5 (workspace with TR4), so the thumbnail shows software.

### 3. Landing page and other copy

- Hero h1: "Báo cáo chẩn đoán hình ảnh có cấu trúc, theo các hệ thống RADS của ACR". A line under
  the CTAs lists the live systems by name from `liveSystems()` (e.g. "TI-RADS · Lung-RADS").
- Feature card "Đúng cấu trúc ACR \*-RADS" → "Đúng từ vựng và thang điểm ACR". Auth headline
  (`Auth.jsx:49`) gets the same wording as the hero, shortened.
- The "Dữ liệu ở lại trên máy" card is wrong for Tối ưu. It becomes "Chọn nơi xử lý": Nhanh runs
  entirely on the department's machine; Tối ưu uses a speech-recognition and language-model service
  over the API. The online-demo variant stays as is.
- Film section: caption "Ví dụ: TI-RADS" → "Ví dụ: TI-RADS và Lung-RADS". aria-label duration
  follows the final length. **Chapters under the film**: the three steps become buttons that seek to
  their chapter. This replaces the separate "Ba bước" section, which repeats the film, and its nav
  link.
- README (video section: duration, thumbnail `docs/assets/demo/demo-video-thumbnail.jpg`, pipeline
  description), `video/README.md` (new capture step, updated content rules: real screens, blur
  list, no data-location claim, figures from `eval/results` only, multi-RADS), `video/preview/`
  contact sheet and landing screenshots.

## Constraints

- Render stays offline and deterministic from committed inputs (stills, narration clips generated
  locally, fonts). Capture is the only step that needs a running app and API keys.
- Narration clips and rendered audio stay out of git (CONVENTIONS); the rendered MP4/WebM/poster/VTT
  are committed as today.
- Vietnamese spelling and diacritics checked on stills before committing. No clipped text.
- One PR based on `develop`.

## Left to the builder

- Exact selectors for the blur list. Exact narration wording within the meanings above (each line
  must fit its scene once spoken). Camera paths. Lung-RADS dictation text (checked against the form
  pack). Whether the measured-results card shows two or three figures, if three do not read in 6 s.

## Calls made by Claude (check these)

1. No data-location sentence in the film; the landing page states it per mode.
2. Light-theme app screens inside the dark film frame.
3. Capture viewport 1600×900 @2x.
4. The "Ba bước" landing section is folded into clickable chapters under the film.
5. The survey numbers are removed rather than generalised into a figure.
