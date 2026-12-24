import assert from "node:assert/strict";
import test from "node:test";
import { yesNoOptions } from "./flagOptions.js";

test("a flag whose no is a finding offers both answers", () => {
  assert.deepEqual(yesNoOptions({ kind: "flag", yes_no: true }), [
    { value: true, label: "Có" }, { value: false, label: "Không" },
  ]);
});

test("any other field keeps its own control", () => {
  assert.equal(yesNoOptions({ kind: "flag" }), null);
  assert.equal(yesNoOptions({ kind: "choice", yes_no: true }), null);
  assert.equal(yesNoOptions(undefined), null);
});
