// Checks the captured app stills before the film uses them: every shot the film needs is there,
// each PNG has the size its manifest entry says (CSS px × scale), every target sits inside its
// shot, and nothing in the manifest names a URL or host.
//
//   node capture/check-screens.mjs      checks video/screens/, exits 1 on any error
import { readFile, readdir } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";

/** Shots the film uses (video/src/intro.html refers to them by name). */
export const SHOTS = [
  "case-list", "new-case", "ws-empty", "ws-recording", "ws-transcribing", "ws-filled", "ws-scale",
  "ws-reminders", "ws-confirmed", "lung-filled", "lung-category", "a4-preview", "case-printed",
];

const URLISH = /https?:|localhost|127\.0\.0\.1/i;

/** Errors of a manifest; `sizes` maps a PNG file name to its pixel size. Empty when all is well. */
export function checkManifest(manifest, sizes) {
  const errors = [];
  const scale = manifest.viewport?.scale ?? 1;
  if (URLISH.test(JSON.stringify(manifest))) errors.push("manifest names a URL or host");
  for (const name of SHOTS) {
    const shot = manifest.shots?.[name];
    if (!shot) { errors.push(`missing shot ${name}`); continue; }
    const size = sizes[shot.file];
    if (!size) errors.push(`${name}: file ${shot.file} not found`);
    else if (size.width !== shot.width * scale || size.height !== shot.height * scale) {
      errors.push(`${name}: PNG is ${size.width}×${size.height}, expected ${shot.width * scale}×${shot.height * scale}`);
    }
    for (const [target, r] of Object.entries(shot.targets ?? {})) {
      if (r.x < 0 || r.y < 0 || r.x + r.w > shot.width || r.y + r.h > shot.height) errors.push(`${name}: target ${target} lies outside the shot`);
    }
  }
  return errors;
}

/** The identifiers from `pii` that can be read in `text`, whatever the letter case (reports print names in capitals). */
export function findPii(text, pii) {
  const upper = text.toLocaleUpperCase("vi");
  return pii.filter((value) => value && upper.includes(value.toLocaleUpperCase("vi")));
}

/** Width and height of a PNG, from its IHDR chunk. */
export function pngSize(buffer) {
  return { width: buffer.readUInt32BE(16), height: buffer.readUInt32BE(20) };
}

async function main() {
  const dir = path.join(path.dirname(fileURLToPath(import.meta.url)), "..", "screens");
  const manifest = JSON.parse(await readFile(path.join(dir, "screens.json"), "utf8"));
  const sizes = {};
  for (const file of (await readdir(dir)).filter((f) => f.endsWith(".png"))) sizes[file] = pngSize(await readFile(path.join(dir, file)));
  const errors = checkManifest(manifest, sizes);
  if (errors.length) { console.error(errors.join("\n")); process.exit(1); }
  console.log("ok");
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) await main();
