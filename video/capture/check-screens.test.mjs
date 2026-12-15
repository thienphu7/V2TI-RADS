import assert from "node:assert/strict";
import { test } from "node:test";
import { SHOTS, checkManifest, findPii } from "./check-screens.mjs";

const valid = () => ({
  viewport: { width: 1600, height: 900, scale: 2 },
  shots: Object.fromEntries(SHOTS.map((name) => [name, {
    file: `${name}.png`, width: 1600, height: 900, targets: { a: { x: 10, y: 10, w: 100, h: 40 } },
  }])),
});
const sizesOf = (manifest) => Object.fromEntries(Object.values(manifest.shots).map((s) => [s.file, { width: s.width * 2, height: s.height * 2 }]));

test("a complete manifest has no errors", () => {
  const m = valid();
  assert.deepEqual(checkManifest(m, sizesOf(m)), []);
});

test("a missing shot is named", () => {
  const m = valid();
  delete m.shots["a4-preview"];
  assert.match(checkManifest(m, sizesOf(m)).join("\n"), /a4-preview/);
});

test("a PNG of the wrong size is named", () => {
  const m = valid();
  const sizes = sizesOf(m);
  sizes["ws-filled.png"] = { width: 1600, height: 900 };
  assert.match(checkManifest(m, sizes).join("\n"), /ws-filled/);
});

test("a target outside its shot is named", () => {
  const m = valid();
  m.shots["ws-scale"].targets.tr4 = { x: 1590, y: 10, w: 40, h: 20 };
  assert.match(checkManifest(m, sizesOf(m)).join("\n"), /ws-scale.*tr4/);
});

test("a URL anywhere in the manifest is an error", () => {
  for (const url of ["http://x/y", "localhost:8000", "127.0.0.1"]) {
    const m = valid();
    m.shots["case-list"].note = `seen at ${url}`;
    assert.match(checkManifest(m, sizesOf(m)).join("\n"), /URL/);
  }
});

test("readable patient identifiers are found", () => {
  const pii = ["Nguyễn Thị Lan", "24010501", "14/03/1979"];
  assert.deepEqual(findPii("Bệnh nhân Nguyễn Thị Lan PID 24010501", pii), ["Nguyễn Thị Lan", "24010501"]);
  assert.deepEqual(findPii("Ngày sinh 14/03/1979", pii), ["14/03/1979"]);
  assert.deepEqual(findPii("Nốt 1 TR4", pii), []);
});

test("identifiers printed in capitals are found too", () => {
  assert.deepEqual(findPii("Bệnh nhân: NGUYỄN THỊ LAN", ["Nguyễn Thị Lan"]), ["Nguyễn Thị Lan"]);
});
