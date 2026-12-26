import assert from "node:assert/strict";
import test from "node:test";
import { recentKey, recentSystems, remember, startSystem, systemPicks } from "./pick.js";

const sys = (id, region, live = true) => ({ id, name: id.toUpperCase(), modality: "MRI", exam: "Vùng", region, live });
const MANY = ["a", "b", "c", "d", "e", "f", "g", "h", "i"].map((id, i) => sys(id, i % 2 ? "Ngực" : "Đầu cổ"));

test("only systems a case can be opened with are offered", () => {
  assert.deepEqual(systemPicks([sys("a", "Ngực"), sys("b", "Ngực", false)], []).map((o) => o.value), ["a"]);
});

test("a short list has no headings; the systems used recently come first", () => {
  const options = systemPicks(MANY.slice(0, 3), ["c"]);
  assert.deepEqual(options.map((o) => o.value), ["c", "a", "b"]);
  assert.ok(options.every((o) => !o.group));
});

test("a long list is headed: recent ones, then by body region; each system once", () => {
  const options = systemPicks(MANY, ["d", "a"]);
  assert.deepEqual(options.slice(0, 2).map((o) => [o.value, o.group]), [["d", "Dùng gần đây"], ["a", "Dùng gần đây"]]);
  assert.equal(options.length, MANY.length);
  assert.equal(new Set(options.map((o) => o.value)).size, MANY.length);
  // a region is never split in two
  const groups = options.map((o) => o.group);
  assert.deepEqual(groups.filter((g, i) => g !== groups[i - 1]), ["Dùng gần đây", "Đầu cổ", "Ngực"]);
});

test("a system without a region is listed last, under its own heading", () => {
  const options = systemPicks([sys("x", undefined), ...MANY], []);
  assert.deepEqual([options.at(-1).value, options.at(-1).group], ["x", "Khác"]);
});

test("the last three systems used are kept, newest first, unknown text ignored", () => {
  assert.deepEqual(recentSystems("a,b"), ["a", "b"]);
  assert.deepEqual(recentSystems(""), []);
  assert.equal(remember("a,b,c", "b"), "b,a,c");
  assert.equal(remember("a,b,c", "d"), "d,a,b");
  assert.notEqual(recentKey("bs_a"), recentKey("bs_b"));
});

test("a new case starts on the system the list shows, else the last one used, else none", () => {
  assert.equal(startSystem("a", ["b"], MANY), "a");
  assert.equal(startSystem(null, ["b"], MANY), "b");
  assert.equal(startSystem(null, ["gone", "c"], MANY), "c"); // no longer offered: the one before it
  assert.equal(startSystem(null, [], MANY), null);
  assert.equal(startSystem(null, ["b"], null), "b"); // the server has not answered yet
});
