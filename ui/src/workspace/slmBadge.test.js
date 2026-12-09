import test from "node:test";
import assert from "node:assert/strict";
import { slmBadge } from "./slmBadge.js";

test("no badge while the AI is off, reading or done", () => {
  for (const state of ["off", "idle", "queued", "running", "ready"]) {
    assert.equal(slmBadge({ state, duration_s: 3.7 }), null);
  }
  assert.equal(slmBadge(undefined), null);
});

test("an AI failure is shown, not hidden", () => {
  const b = slmBadge({ state: "error", error_code: "timeout" });
  assert.equal(b.tone, "err");
  assert.match(b.title, /timeout/);
});
