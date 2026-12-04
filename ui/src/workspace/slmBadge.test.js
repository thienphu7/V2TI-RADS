import test from "node:test";
import assert from "node:assert/strict";
import { slmBadge } from "./slmBadge.js";

test("no badge when the AI is off or there is nothing to read", () => {
  assert.equal(slmBadge({ state: "off" }, "off"), null);
  assert.equal(slmBadge({ state: "idle" }, "off"), null);
  assert.equal(slmBadge(undefined, "off"), null);
});

test("while dictating, the AI waits for the end of the dictation", () => {
  const b = slmBadge({ state: "queued" }, "listening");
  assert.equal(b.tone, "wait");
  assert.match(b.label, /chờ/);
  assert.equal(b.busy, false);
});

test("queued or running after dictation: the AI is reading", () => {
  for (const state of ["queued", "running"]) {
    const b = slmBadge({ state }, "off");
    assert.equal(b.tone, "busy");
    assert.equal(b.busy, true);
    assert.match(b.label, /đang đọc/);
  }
});

test("ready says it is done and how long it took", () => {
  const b = slmBadge({ state: "ready", duration_s: 3.72, filled: 7 }, "off");
  assert.equal(b.tone, "ok");
  assert.match(b.label, /đã đọc xong/);
  assert.match(b.title, /3,7 giây/);
});

test("error is shown, not hidden", () => {
  const b = slmBadge({ state: "error", error_code: "timeout" }, "off");
  assert.equal(b.tone, "err");
  assert.match(b.title, /timeout/);
});
