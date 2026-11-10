# Intro film for the landing page

Source of the 82-second film shown on the landing page (`ui/src/views/Landing.jsx`, route `#/`).
It is kept outside `ui/src`, so none of it ends up in the UI bundle; only the rendered files in
`ui/public/media/` are served.

| File | Purpose |
| --- | --- |
| `src/intro.html` | The film: scenes, on-screen text and the time of every element |
| `src/intro.css` | Look and motion (CSS animations only) |
| `render.mjs` | Renders the page frame by frame and encodes it with ffmpeg |
| `../ui/public/media/voice2tirads-intro.{mp4,webm}`, `-poster.jpg` | Rendered output (committed) |
| `preview/` | Contact sheet of the film and landing-page screenshots, linked from the PR |

## How it works

The film is one HTML page at 1920×1080. Every motion is a CSS animation whose delay is an
absolute time on the film's timeline (`--at` / `--out`, in seconds). `window.seek(t)` pauses
all animations and moves them to the instant `t`, so `render.mjs` can take one screenshot per
frame (30 fps) in a headless browser. The result does not depend on machine speed and is the
same on every run.

Fonts are the app's own files (`ui/public/fonts`, `ui/src/fonts.css`), served to the page by
the render script; nothing is downloaded while rendering.

## Render

Requirements: Node 20+, `ffmpeg` on the `PATH` (with `libx264` and `libvpx-vp9`), and Chrome,
Edge or Chromium (set `CHROME_PATH` if it is not in a standard location).

```bash
make video                     # from the repository root: npm ci + full render (~5 min)
```

or, inside `video/`:

```bash
npm ci
npm run render                 # MP4 + WebM + poster into ui/public/media/
npm run still -- 31 43.5       # single frames (seconds) into video/out/, for review
npm run preview                # http://127.0.0.1:5180/ plays the film; add ?t=31 to pause there
```

After a render, run `make ui-build` so `ui/dist` picks up the new files.

## Editing

- Text and timing live in `src/intro.html`. Scenes are `<section class="scene">` with
  `--at` (start) and `--out` (end); elements inside appear at their own `--at`. The captions at
  the bottom of the file carry the story, because the landing page plays the film muted.
- If the length changes, update `DURATION_S` in `render.mjs` and the duration mentioned in
  `Landing.jsx`. Keep the text alternative (`FILM_TEXT` in `Landing.jsx`) in line with the film.
- Review stills before committing: Vietnamese spelling and diacritics, no clipped text.

## Content rules

- The film describes what the product does and nothing more: it assists with reporting, does
  not analyse ultrasound images and does not diagnose; the physician decides.
- The case on screen is the mock demo case from the README (left-lobe nodule, 4 points, TR4,
  11.3 mm, follow-up), with no patient name. Never use real patient data.
- No figures unless they come from `eval/results/*.md` with their measurement conditions. The
  current film quotes none; the points and thresholds shown are ACR TI-RADS 2017 values from
  `data/ontology/tirads.yaml`.
- No hospital branding, real faces or real voices.

## Assets and licences

| Asset | Source | Licence |
| --- | --- | --- |
| Be Vietnam Pro, Noto Serif | `ui/public/fonts` (Google Fonts) | SIL Open Font License 1.1 (`OFL-*.txt` next to the files) |
| Icons, ultrasound fan, monitor and lock drawings | Drawn by hand as inline SVG in `src/intro.html` | Part of this repository |
| Audio | None (the film is silent) | — |

`puppeteer-core` (Apache-2.0) is a render-time dependency only.
