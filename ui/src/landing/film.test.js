import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { filmLabel, systemNames } from "./film.js";

test("the live systems are named in order, the others left out", () => {
  const systems = [{ name: "TI-RADS", live: true }, { name: "PI-RADS", live: false }, { name: "Lung-RADS", live: true }];
  assert.equal(systemNames(systems), "TI-RADS · Lung-RADS");
});

test("many live systems are cut to three names and a count", () => {
  const systems = ["A", "B", "C", "D", "E"].map((name) => ({ name, live: true }));
  assert.equal(systemNames(systems), "A · B · C và 2 hệ khác");
  assert.equal(systemNames(systems.slice(0, 3)), "A · B · C");
});

test("the film's label gives its length in minutes and seconds", () => {
  assert.match(filmLabel(62.4), /1 phút 2 giây/);
  assert.match(filmLabel(58), /58 giây/);
  assert.doesNotMatch(filmLabel(58), /phút/);
  assert.match(filmLabel(62.4), /TI-RADS và Lung-RADS/);
});

test("no page writes the scope as a wildcard", () => {
  for (const file of ["../views/Landing.jsx", "../views/Auth.jsx"]) {
    assert.doesNotMatch(readFileSync(new URL(file, import.meta.url), "utf8"), /\*-RADS/, file);
  }
});
