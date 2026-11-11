# Intro film for the landing page

Source of the 86-second film shown on the landing page (`ui/src/views/Landing.jsx`, route `#/`).
It is kept outside `ui/src`, so none of it ends up in the UI bundle; only the rendered files in
`ui/public/media/` are served.

| File | Purpose |
| --- | --- |
| `src/intro.html` | The film: scenes, on-screen text and the time of every element |
| `src/intro.css` | Palette, timeline primitives and the product panels |
| `src/scenes.css` | The ultrasound-room scene, camera moves, chapter cards |
| `src/narration.json` | Narration: each line and the instant of the picture where it starts |
| `voice/NN.mp3` | Narration clips, one per line (committed; made by `voice.mjs`) |
| `voice.mjs`, `voice_vieneu.py` | Regenerate the narration clips with VieNeu-TTS (local) |
| `timeline.mjs` | Stretches or tightens the picture so every narration line fits |
| `audio.mjs` | Synthesises music and sound effects and mixes them with the narration |
| `render.mjs` | Renders the page frame by frame and encodes picture and sound with ffmpeg |
| `../ui/public/media/voice2tirads-intro.{mp4,webm}`, `-poster.jpg`, `.vi.vtt` | Rendered output (committed) |
| `preview/` | Contact sheet of the film and landing-page screenshots, linked from the PR |

## How it works

The film is one HTML page at 1920×1080. Every motion, including the camera, is a CSS animation
whose delay is an absolute time on the picture's own timeline (`--at` / `--out`, in seconds).
`window.seek(t)` pauses all animations and moves them to the instant `t`, so `render.mjs` can
take one screenshot per frame (30 fps) in a headless browser. The result does not depend on
machine speed and is the same on every run.

Sound has three layers. The narration is one clip per line of `src/narration.json`.
`timeline.mjs` reads the clip lengths and maps the picture's own timeline to the final one: a
stretch of picture is slowed where its line is longer and tightened (at most 1.14×) where it is
shorter, so picture, effects and voice share one clock. `audio.mjs` synthesises the music (a
slow pad and a plucked line that grow with the three steps) and the effects (keyboard, clicks,
chimes, whooshes, a printer) from sine waves and noise.

The mix uses fixed gains only, with no dynamic normalisation, so the music cannot swell
between two sentences: the narration is measured and set to −15.5 LUFS, and the music is held
about 20 dB below it for as long as someone speaks (pauses shorter than 1.6 s do not release
it). `render.mjs --audio` writes the three stems to `video/out/` for checking these levels.

The landing page starts the film muted; the sound is heard once the visitor unmutes, and the
on-screen text still tells the whole story without it.

Fonts are the app's own files (`ui/public/fonts`, `ui/src/fonts.css`), served to the page by
the render script; nothing is downloaded while rendering.

## Render

Requirements: Node 20+, `ffmpeg` on the `PATH` (with `libx264`, `libvpx-vp9`, `libopus`), and
Chrome, Edge or Chromium (set `CHROME_PATH` if it is not in a standard location). Changing the
narration also needs `uv` (see below).

```bash
make video                     # from the repository root: npm ci + full render (~7 min)
```

or, inside `video/`:

```bash
npm ci
npm run render                 # MP4 + WebM + poster + captions into ui/public/media/
npm run still -- 31 43.5       # single frames (seconds on the picture's own timeline) into video/out/
npm run audio                  # soundtrack and stems only, into video/out/
npm run voice                  # regenerate all narration clips; `npm run voice -- 3 7` for lines 3 and 7
npm run preview                # http://127.0.0.1:5180/ plays the picture; add ?t=31 to pause there
```

After a render, run `make ui-build` so `ui/dist` picks up the new files.

## Editing

- Text and timing live in `src/intro.html`. Scenes are `<section class="scene">` with `--at`
  (start) and `--out` (end); elements inside appear at their own `--at`. Camera moves are the
  `cam-*` keyframes in `src/scenes.css`; their percentages follow the scene's length. The
  captions at the bottom of the page carry the story when the film plays muted.
- Narration lives in `src/narration.json`: `at` is the instant of the picture where the line
  starts, `text` is what the captions track shows, and `say` (optional) is the spelling given
  to the voice when a term is read badly ("Voice tu Ti-rát" for the product name, so that
  "to" is read the English way). After changing it, run `npm run voice`, then render.
- The voice is the preset "Ngọc Huyền" of VieNeu-TTS v3 Turbo, an open Vietnamese model that
  runs on the CPU. `npm run voice` fetches the `vieneu` package with `uv` and, on first use,
  the model from Hugging Face (`pnnbao-ump/VieNeu-TTS-v3-Turbo`); nothing is sent to a
  service. To use another voice, replace the clips in `voice/` (same file names) and render.
- Sound effects are placed in `audio.mjs` at instants of the picture's own timeline, next to
  the element they belong to in `src/intro.html`.
- The final length follows the narration. If it changes, update the duration mentioned in
  `Landing.jsx` and keep the text alternative (`FILM_TEXT`) in line with the film.
- Review stills before committing: Vietnamese spelling and diacritics, no clipped text.

## Content rules

- The real workflow, which the film must show correctly: the physician holds the probe in the
  right hand, watches the ultrasound screen and dictates; a secretary sitting on the
  physician's left types the report on another computer and asks again when something was not
  heard clearly. The physician does not type. The product takes the same dictation straight
  into the structured report; it aims to reduce the secretary's typing and questions and to
  help physicians who have no secretary of their own. Do not say it replaces the secretary.
- The figures in the opening (3–5 questions per case, about 60 thyroid ultrasound cases a day)
  come from the product owner's internal survey and are labelled as such on screen. No other
  figures unless they come from `eval/results/*.md` with their measurement conditions. The
  points and thresholds shown are ACR TI-RADS 2017 values from `data/ontology/tirads.yaml`.
- The film describes what the product does and nothing more: it assists with reporting, does
  not analyse ultrasound images and does not diagnose; the physician decides. The picture on
  the ultrasound machine is an abstract drawing, and the dictated words never come from it.
- The case on screen is the mock demo case from the README (left-lobe nodule, 4 points, TR4,
  11.3 mm, follow-up), with no patient name. Never use real patient data.
- No hospital or third-party branding, no real faces, no recordings of real people. The
  people in the room are faceless drawings; the narrator is a synthetic voice.

## Assets and licences

| Asset | Source | Licence |
| --- | --- | --- |
| Be Vietnam Pro, Noto Serif | `ui/public/fonts` (Google Fonts) | SIL Open Font License 1.1 (`OFL-*.txt` next to the files) |
| Room illustration, icons, drawings | Drawn by hand as inline SVG in `src/intro.html` | Part of this repository |
| Music and sound effects | Synthesised by `audio.mjs` (no samples or recordings) | Part of this repository |
| Narration | Preset voice "Ngọc Huyền", VieNeu-TTS v3 Turbo (`vieneu` 3.8.4), generated locally | Apache-2.0; the model card states that the preset voices and the generated audio may be used commercially |

`puppeteer-core` (Apache-2.0) and `vieneu` (Apache-2.0) are build-time tools only; neither is
part of the UI bundle or of the app.
