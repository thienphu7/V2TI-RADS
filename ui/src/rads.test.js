import assert from "node:assert/strict";
import test from "node:test";
import { DEFAULT_RADS, RADS_SYSTEMS, radsOf } from "./rads.js";

test("only TI-RADS can be used today, and it is the default", () => {
  assert.deepEqual(RADS_SYSTEMS.filter((s) => s.live).map((s) => s.id), [DEFAULT_RADS]);
  assert.equal(DEFAULT_RADS, "tirads");
});

test("a report without a system is TI-RADS", () => {
  assert.equal(radsOf({ id: 1 }).id, "tirads");
  assert.equal(radsOf(undefined).id, "tirads");
  assert.equal(radsOf({ form_id: "unknown" }).id, "tirads");
});

test("a known id or report system is found", () => {
  assert.equal(radsOf("pirads").name, "PI-RADS");
  assert.equal(radsOf({ form_id: "lungrads" }).name, "Lung-RADS");
});

test("every system says what it is", () => {
  for (const s of RADS_SYSTEMS) {
    for (const key of ["id", "name", "standard", "version", "modality", "exam", "scores", "example"]) {
      assert.ok(s[key], `${s.id} has ${key}`);
    }
  }
});
