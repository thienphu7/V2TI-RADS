# Intro film for the landing page

Source of the 86-second film shown on the landing page (`ui/src/views/Landing.jsx`, route `#/`).
It is kept outside `ui/src`, so none of it ends up in the UI bundle; only the rendered files in
`ui/public/media/` are served.

| File | Purpose |
| --- | --- |
| `src/intro.html` | The film: scenes, on-screen text and the time of every element |
| `src/intro.css` | Look and motion (CSS animations only) |
| `src/narration.json` | Narration: each line and the instant of the picture where it starts |
| `voice/NN.mp3` | Narration clips, one per line (committed; made by `voice.mjs`) |
| `voice.mjs` | Regenerates the narration clips with edge-tts (online) |
| `timeline.mjs` | Stretches or tightens the picture so every narration line fits |
| `audio.mjs` | Synthesises music and sound effects and mixes them with the narration |
| `render.mjs` | Renders the page frame by frame and encodes picture and sound with ffmpeg |
| `../ui/public/media/voice2tirads-intro.{mp4,webm}`, `-poster.jpg`, `.vi.vtt` | Rendered output (committed) |
| `preview/` | Contact sheet of the film and landing-page screenshots, linked from the PR |

## How it works

The film is one HTML page at 1920×1080. Every motion is a CSS animation whose delay is an
absolute time on the film's timeline (`--at` / `--out`, in seconds). `window.seek(t)` pauses
all animations and moves them to the instant `t`, so `render.mjs` can take one screenshot per
frame (30 fps) in a headless browser. The result does not depend on machine speed and is the
same on every run.

Sound has three layers. The narration is one clip per line of `src/narration.json`.
`timeline.mjs` reads the clip lengths and maps the picture's own timeline to the final one:
a stretch of picture is slowed where its line is longer and tightened (at most 1.25×) where
it is shorter, so picture, effects and voice share one clock. `audio.mjs` then synthesises the
music (a slow pad and a plucked line) and the effects (clicks, chimes, whooshes, a printer)
from sine waves and noise, lowers the music while the voice speaks, and normalises the mix
to −16 LUFS. The landing page starts the film muted; the sound is heard once the visitor
unmutes, and the on-screen text still tells the whole story without it.

Fonts are the app's own files (`ui/public/fonts`, `ui/src/fonts.css`), served to the page by
the render script; nothing is downloaded while rendering.

## Render

Requirements: Node 20+, `ffmpeg` on the `PATH` (with `libx264` and `libvpx-vp9`), and Chrome,
Edge or Chromium (set `CHROME_PATH` if it is not in a standard location). Changing the
narration also needs `uv` and a network connection (see below).

```bash
make video                     # from the repository root: npm ci + full render (~5 min)
```

or, inside `video/`:

```bash
npm ci
npm run render                 # MP4 + WebM + poster into ui/public/media/
npm run still -- 31 43.5       # single frames (seconds on the picture's own timeline) into video/out/
npm run audio                  # soundtrack only, into video/out/soundtrack.wav
npm run voice                  # regenerate all narration clips; `npm run voice -- 3 7` for lines 3 and 7
npm run preview                # http://127.0.0.1:5180/ plays the film; add ?t=31 to pause there
```

After a render, run `make ui-build` so `ui/dist` picks up the new files.

## Editing

- Text and timing live in `src/intro.html`. Scenes are `<section class="scene">` with
  `--at` (start) and `--out` (end); elements inside appear at their own `--at`. The captions at
  the bottom of the file carry the story, because the landing page plays the film muted.
- Narration lives in `src/narration.json`: `at` is the instant of the picture where the line
  starts, `text` is what the captions show, and `say` (optional) is the spelling sent to the
  voice when a term is read badly ("Ti-rát" for TI-RADS). After changing it, run
  `npm run voice`, then render. The voice is `vi-VN-HoaiMyNeural` from Microsoft Edge's online
  read-aloud service through the `edge-tts` package (`uvx edge-tts`): the narration text is sent
  to that service, so never put anything private in it. The service sometimes returns no
  audio; the script retries.
- Sound effects are placed in `audio.mjs` at instants of the picture's own timeline, next to
  the element they belong to in `src/intro.html`.
- The final length follows the narration. If it changes, update the duration mentioned in
  `Landing.jsx` and keep the text alternative (`FILM_TEXT`) in line with the film.
- Review stills before committing: Vietnamese spelling and diacritics, no clipped text.

## Content rules

- The film describes what the product does and nothing more: it assists with reporting, does
  not analyse ultrasound images and does not diagnose; the physician decides.
- The case on screen is the mock demo case from the README (left-lobe nodule, 4 points, TR4,
  11.3 mm, follow-up), with no patient name. Never use real patient data.
- No figures unless they come from `eval/results/*.md` with their measurement conditions. The
  current film quotes none; the points and thresholds shown are ACR TI-RADS 2017 values from
  `data/ontology/tirads.yaml`.
- No hospital branding, real faces or recordings of real people. The narrator is a synthetic voice.

## Assets and licences

| Asset | Source | Licence |
| --- | --- | --- |
| Be Vietnam Pro, Noto Serif | `ui/public/fonts` (Google Fonts) | SIL Open Font License 1.1 (`OFL-*.txt` next to the files) |
| Icons, ultrasound fan, monitor and lock drawings | Drawn by hand as inline SVG in `src/intro.html` | Part of this repository |
| Music and sound effects | Synthesised by `audio.mjs` (no samples or recordings) | Part of this repository |
| Narration | Synthetic voice `vi-VN-HoaiMyNeural`, Microsoft Edge online text-to-speech, generated with `edge-tts` 7.3.1 | See the note below |

`puppeteer-core` (Apache-2.0) is a render-time dependency only; `edge-tts` (LGPL-3.0) is run
through `uvx` and is not installed in the project.

Note on the narration: `edge-tts` uses the read-aloud endpoint of Microsoft Edge, which is not
a documented public API, and Microsoft publishes no licence for reusing its output outside
Edge. Before the film is shown outside the team, either confirm that this use is acceptable or
replace the clips in `voice/` (same file names) with a voice whose licence is clear, for
example Azure AI Speech under a subscription, or a recording made with consent.
