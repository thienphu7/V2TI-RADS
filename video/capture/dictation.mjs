// Builds the fake-microphone recordings of the capture: video/out/dictation/<case>.wav, the lines
// of dictations.json read by VieNeu-TTS, each followed by a short pause, 48 kHz mono PCM.
// The WAVs are never committed (audio stays out of git).
import { spawnSync } from "node:child_process";
import { readFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const PAUSE_S = 0.9;
const here = path.dirname(fileURLToPath(import.meta.url));
const out = path.join(here, "..", "out", "dictation");
const run = (command, args) => {
  const done = spawnSync(command, args, { stdio: "inherit", env: { ...process.env, PYTHONIOENCODING: "utf-8" } });
  if (done.status !== 0) throw new Error(`${command} failed`);
};

run("uv", ["run", "--python", "3.11", "--no-project", "--with", "vieneu==3.8.4", "python", path.join(here, "dictate_tts.py")]);

const cases = JSON.parse(readFileSync(path.join(here, "dictations.json"), "utf8"));
for (const [name, spec] of Object.entries(cases).filter(([key]) => !key.startsWith("_"))) {
  const parts = spec.lines.map((_, i) => path.join(out, `${name}-${String(i + 1).padStart(2, "0")}.wav`));
  // each line gets its pause, then the lines are joined
  const filter = parts.map((_, i) => `[${i}]aresample=48000,aformat=channel_layouts=mono,apad=pad_dur=${PAUSE_S}[a${i}]`).join(";")
    + ";" + parts.map((_, i) => `[a${i}]`).join("") + `concat=n=${parts.length}:v=0:a=1`;
  run("ffmpeg", ["-hide_banner", "-loglevel", "error", "-y", ...parts.flatMap((p) => ["-i", p]),
    "-filter_complex", filter, "-c:a", "pcm_s16le", path.join(out, `${name}.wav`)]);
  console.log(`video/out/dictation/${name}.wav`);
}
