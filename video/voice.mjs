// Generates the narration clips video/voice/NN.mp3 from src/narration.json with VieNeu-TTS
// (open model, runs locally on the CPU; the first run downloads it from Hugging Face). The
// clips are committed, so a normal render needs neither the model nor a network connection:
// run this only after changing the narration.
//
//   node voice.mjs            all lines
//   node voice.mjs 3 7        only lines 3 and 7 (1-based)
import { spawnSync } from "node:child_process";
import { mkdirSync, readdirSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const VIENEU = "vieneu==3.8.4";
const LEAD_S = 0.05;  // silence kept before the first word

const here = path.dirname(fileURLToPath(import.meta.url));
const run = (command, args) => {
  const done = spawnSync(command, args, { stdio: "inherit", env: { ...process.env, PYTHONIOENCODING: "utf-8" } });
  if (done.status !== 0) throw new Error(`${command} failed`);
};

run("uv", ["run", "--python", "3.11", "--no-project", "--with", VIENEU, "python", path.join(here, "voice_vieneu.py"), ...process.argv.slice(2)]);

// WAV 48 kHz -> MP3, with leading and trailing silence trimmed so cues stay tight
mkdirSync(path.join(here, "voice"), { recursive: true });
const trim = "silenceremove=start_periods=1:start_threshold=-50dB";
for (const file of readdirSync(path.join(here, "out", "voice")).filter((name) => name.endsWith(".wav"))) {
  const number = Number(path.basename(file, ".wav"));
  const only = process.argv.slice(2).map(Number);
  if (only.length && !only.includes(number)) continue;
  run("ffmpeg", ["-hide_banner", "-loglevel", "error", "-y", "-i", path.join(here, "out", "voice", file),
    "-af", `${trim},areverse,${trim},areverse,adelay=${LEAD_S * 1000}:all=1`, "-ac", "1", "-b:a", "128k",
    path.join(here, "voice", file.replace(".wav", ".mp3"))]);
}
