// Generates the narration clips video/voice/NN.mp3 from src/narration.json with edge-tts
// (Microsoft Edge online neural voices, run through `uvx`). The clips are committed, so a
// normal render needs no network; run this only after changing the narration text.
//
//   node voice.mjs            all lines
//   node voice.mjs 3 7        only lines 3 and 7 (1-based)
import { spawnSync } from "node:child_process";
import { mkdirSync, readFileSync, statSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const VOICE = "vi-VN-HoaiMyNeural";
const RATE = "+18%";

const here = path.dirname(fileURLToPath(import.meta.url));
const lines = JSON.parse(readFileSync(path.join(here, "src", "narration.json"), "utf8"));
const only = process.argv.slice(2).map(Number);
mkdirSync(path.join(here, "voice"), { recursive: true });

lines.forEach((line, index) => {
  const number = index + 1;
  if (only.length && !only.includes(number)) return;
  const name = String(number).padStart(2, "0");
  const media = path.join(here, "voice", `${name}.mp3`);
  // The free endpoint answers "no audio received" for some requests, unpredictably. Retrying
  // with harmless punctuation variants of the same sentence gets through.
  const text = line.say ?? line.text;
  const variants = [text, text.replace(/[.?]$/, ""), `${text} `, text.replace(/: /g, ", "), text.replace(/, /g, " , ")];
  let done = false;
  for (let attempt = 0; attempt < 15 && !done; attempt += 1) {
    const run = spawnSync("uvx", ["edge-tts", "--voice", VOICE, `--rate=${RATE}`, "--text", variants[attempt % variants.length], "--write-media", media], { stdio: "ignore" });
    done = run.status === 0 && statSync(media).size > 0;
    if (!done) Atomics.wait(new Int32Array(new SharedArrayBuffer(4)), 0, 0, 2000);
  }
  if (!done) throw new Error(`edge-tts failed on line ${number}`);
  console.log(`voice/${name}.mp3  ${line.text}`);
});
