import assert from "node:assert/strict";
import test from "node:test";
import {
  ALL_SYSTEMS, listedRows, searchesAllSystems, shownSystem, startingSystem, statusCounts, systemChoices, systemOptions, systemPrefKey,
} from "./caselist.js";
import { liveSystems } from "./rads/index.js";

const tirads = (id, pid, status = "draft") => ({ id, form_id: "tirads-acr-2017", status, patient: { pid } });
const lung = (id, pid, status = "draft") => ({ id, form_id: "lungrads-2022", status, patient: { pid } });
const legacy = (id, pid) => ({ id, status: "draft", patient: { pid } }); // made before forms: TI-RADS
const BOTH = liveSystems([{ id: "tirads-acr-2017", ready: true }, { id: "lungrads-2022", ready: true }]);
const TIRADS_ONLY = liveSystems([{ id: "tirads-acr-2017", ready: true }, { id: "lungrads-2022", ready: false }]);
const status = (r) => r.status;

test("the system filter is offered only when the server runs more than one system", () => {
  assert.deepEqual(systemChoices(BOTH).map((s) => s.id), ["tirads", "lungrads"]);
  assert.deepEqual(systemChoices(TIRADS_ONLY), []);
});

test("the system box offers all systems, then each one with its exam and case count", () => {
  const options = systemOptions(systemChoices(BOTH), [tirads("a", 1), legacy("b", 2), lung("c", 3)]);
  assert.deepEqual(options.map((o) => [o.value, o.count]), [[ALL_SYSTEMS, 3], ["tirads", 2], ["lungrads", 1]]);
  assert.match(options[2].detail, /phổi/);
  assert.equal(systemOptions(systemChoices(BOTH), [])[1].count, 0);
});

test("the systems an account used last come right after 'all systems'", () => {
  const options = systemOptions(systemChoices(BOTH), [], ["lungrads"]);
  assert.deepEqual(options.map((o) => o.value), [ALL_SYSTEMS, "lungrads", "tirads"]);
});

test("each physician account remembers its own system", () => {
  assert.notEqual(systemPrefKey("bs_giap"), systemPrefKey("bs_phoi"));
  assert.match(systemPrefKey("bs_phoi"), /^v2r-/);
});

test("the list starts on the remembered system while the server still offers it, else on all systems", () => {
  assert.equal(startingSystem("lungrads", systemChoices(BOTH)), "lungrads");
  assert.equal(startingSystem("lungrads", systemChoices(TIRADS_ONLY)), ALL_SYSTEMS);
  assert.equal(startingSystem("", systemChoices(BOTH)), ALL_SYSTEMS);
  assert.equal(startingSystem("pirads", systemChoices(BOTH)), ALL_SYSTEMS);
});

test("a system shows its own cases; a report from before forms is TI-RADS", () => {
  const reports = [tirads("a", 1), lung("b", 2), legacy("c", 3)];
  const ids = (system) => listedRows(reports, { system, status: "all", query: "" }, status).map((r) => r.id);
  assert.deepEqual(ids("tirads"), ["a", "c"]);
  assert.deepEqual(ids("lungrads"), ["b"]);
  assert.deepEqual(ids(ALL_SYSTEMS), ["a", "b", "c"]);
});

test("a PID search finds the patient's cases in every system", () => {
  const reports = [tirads("a", 24010501), lung("b", 24010501), lung("c", 24010503)];
  const found = listedRows(reports, { system: "tirads", status: "all", query: "2401 0501" }, status);
  assert.deepEqual(found.map((r) => r.id), ["a", "b"]);
});

test("the status filter still applies, with or without a PID", () => {
  const reports = [tirads("a", 1, "draft"), tirads("b", 1, "printed"), lung("c", 1, "printed")];
  const rows = (opts) => listedRows(reports, opts, status).map((r) => r.id);
  assert.deepEqual(rows({ system: "tirads", status: "printed", query: "" }), ["b"]);
  assert.deepEqual(rows({ system: "tirads", status: "printed", query: "1" }), ["b", "c"]);
});

test("the status counts are those of the chosen system", () => {
  const reports = [tirads("a", 1, "draft"), lung("b", 2, "draft"), lung("c", 3, "printed")];
  assert.deepEqual(statusCounts(reports, "lungrads", status), { all: 2, draft: 1, ready: 0, printed: 1 });
  assert.deepEqual(statusCounts(reports, ALL_SYSTEMS, status), { all: 3, draft: 2, ready: 0, printed: 1 });
});

test("before GET /forms answers, the list already shows the remembered system", () => {
  assert.equal(shownSystem("lungrads", null), "lungrads");
  assert.equal(shownSystem("", null), ALL_SYSTEMS);
  assert.equal(shownSystem("lungrads", BOTH), "lungrads");
  assert.equal(shownSystem("lungrads", TIRADS_ONLY), ALL_SYSTEMS);
});

test("a PID search is a search across every system", () => {
  assert.equal(searchesAllSystems("2401 0501"), true);
  assert.equal(searchesAllSystems(""), false);
  assert.equal(searchesAllSystems("  "), false);
});
