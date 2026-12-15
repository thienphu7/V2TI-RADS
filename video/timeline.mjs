// Fits the film to its narration. The picture is authored on its own ("old") timeline in
// src/intro.html; each narration line starts at a cue on that timeline. Where a line is longer
// than the gap to the next cue, that stretch of the film is slowed down just enough, giving the
// final ("new") timeline; where a line is much shorter, the stretch is tightened a little.
// Picture, sound effects and voice all go through the same mapping.
import { spawnSync } from "node:child_process";
import { readFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

export const PICTURE_END_S = 71;    // length of the picture before fitting

/** The film's chapters: the three steps, at their chapter cards on the picture's own timeline (src/intro.html). */
export const CHAPTER_MARKS = [["Đọc kết quả", 17], ["Xem lại", 29.3], ["Xác nhận và in", 46]];
const GAP_S = 0.4;                // breath between two narration lines
const TAIL_S = 1.3;               // the end card holds this long after the last word
const TIGHTEN = 0.88;              // a stretch is never played faster than 1 / TIGHTEN

const here = path.dirname(fileURLToPath(import.meta.url));

function clipSeconds(file) {
  const run = spawnSync("ffprobe", ["-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", file], { encoding: "utf8" });
  const seconds = Number(run.stdout.trim());
  if (run.status !== 0 || !(seconds > 0)) throw new Error(`Cannot read ${file}; run "npm run voice" first.`);
  return seconds;
}

/** Returns the narration lines with their clips and the old <-> new time mapping. */
export function loadTimeline() {
  const lines = JSON.parse(readFileSync(path.join(here, "src", "narration.json"), "utf8")).map((line, index) => {
    const file = path.join(here, "voice", `${String(index + 1).padStart(2, "0")}.mp3`);
    return { ...line, file, seconds: clipSeconds(file) };
  });
  const oldPoints = [0];
  const newPoints = [0];
  lines.forEach((line, index) => {
    const end = index + 1 < lines.length ? lines[index + 1].at : PICTURE_END_S;
    if (index === 0) { oldPoints.push(line.at); newPoints.push(line.at); }
    const needed = line.seconds + (index + 1 < lines.length ? GAP_S : TAIL_S);
    oldPoints.push(end);
    newPoints.push(newPoints.at(-1) + Math.max((end - line.at) * TIGHTEN, needed));
  });
  const map = (from, to) => (t) => {
    let i = 1;
    while (i < from.length - 1 && t > from[i]) i += 1;
    const ratio = (t - from[i - 1]) / (from[i] - from[i - 1]);
    return to[i - 1] + Math.min(Math.max(ratio, 0), 1) * (to[i] - to[i - 1]);
  };
  const toNew = map(oldPoints, newPoints);
  lines.forEach((line) => { line.startsAt = toNew(line.at); });
  return { lines, oldPoints, newPoints, toNew, toOld: map(newPoints, oldPoints), duration: newPoints.at(-1) };
}

/** The chapters on the final timeline, for the landing page (seconds to a tenth). */
export function chapters(timeline, marks = CHAPTER_MARKS) {
  const tenth = (s) => Math.round(s * 10) / 10;
  return { duration: tenth(timeline.duration), chapters: marks.map(([title, at]) => ({ title, start: tenth(timeline.toNew(at)) })) };
}
