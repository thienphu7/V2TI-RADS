import { test } from "node:test";
import assert from "node:assert/strict";
import { contactLine } from "./header.js";

test("contact line lists only the numbers the hospital gives, in print order", () => {
  assert.equal(contactLine({ tel: "", fax: "", hotline: "024 3974 3556", emergency: "" }), "Hotline: 024 3974 3556");
  assert.equal(contactLine({ tel: "1", fax: "2", hotline: "3", emergency: "4" }), "Tel: 1 · Fax: 2 · Hotline: 3 · EMERGENCY: 4");
});

test("no numbers, no line", () => {
  assert.equal(contactLine({ tel: " ", fax: "" }), "");
  assert.equal(contactLine({}), "");
});
