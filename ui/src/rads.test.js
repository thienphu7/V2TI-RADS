import assert from "node:assert/strict";
import test from "node:test";
import { DEFAULT_RADS, PLANNED_SYSTEMS, RADS_SYSTEMS, formOf, radsOf, templatesOf } from "./rads.js";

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
  assert.equal(radsOf({ form_id: "lungrads-2022" }).name, "Lung-RADS");
  assert.equal(radsOf({ form_id: "tirads-acr-2017" }).id, "tirads");
});

test("a report's form id is the backend form pack id, not the short system id", () => {
  // Reports store data/forms/<form_id> (ADR 0012): one id per standard version.
  assert.deepEqual(radsOf("tirads").forms, ["tirads-acr-2017"]);
  assert.deepEqual(radsOf("lungrads").forms, ["lungrads-2022"]);
  assert.equal(radsOf({ form_id: "lungrads" }).id, DEFAULT_RADS);
  const forms = RADS_SYSTEMS.flatMap((s) => s.forms);
  assert.equal(new Set(forms).size, forms.length);
});

test("every system says what it is", () => {
  for (const s of RADS_SYSTEMS) {
    for (const key of ["id", "name", "standard", "version", "modality", "exam", "scores", "example"]) {
      assert.ok(s[key], `${s.id} has ${key}`);
    }
  }
});

test("planned systems are never live and never a report's system", () => {
  for (const s of PLANNED_SYSTEMS) {
    assert.ok(s.planned && !s.live, s.id);
    for (const key of ["id", "name", "standard", "version", "modality", "exam", "scores"]) {
      assert.ok(s[key], `${s.id} has ${key}`);
    }
    assert.equal(radsOf(s.id).id, DEFAULT_RADS);
  }
  const ids = [...RADS_SYSTEMS, ...PLANNED_SYSTEMS].map((s) => s.id);
  assert.equal(new Set(ids).size, ids.length);
});

test("a new case is opened with the system's form and only its templates", () => {
  const tirads = radsOf("tirads");
  assert.equal(formOf(tirads), "tirads-acr-2017");
  assert.equal(formOf(radsOf("pirads")), undefined);
  const templates = [
    { id: "nodule", form_id: "tirads-acr-2017" },
    { id: "lung", form_id: "lungrads-2022" },
    { id: "old" }, // a template from before forms is TI-RADS
  ];
  assert.deepEqual(templatesOf(templates, tirads).map((t) => t.id), ["nodule", "old"]);
  assert.deepEqual(templatesOf(templates, radsOf("lungrads")).map((t) => t.id), ["lung"]);
});
