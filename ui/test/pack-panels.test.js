// The exam bar of a system made from a form pack, drawn and clicked. No such system is in the list yet, so the
// panels are given their data directly.
import assert from "node:assert/strict";
import { after, test } from "node:test";
import { fileURLToPath } from "node:url";
import { Window } from "happy-dom";
import { act, createElement } from "react";
import { createServer } from "vite";

const window = new Window({ url: "http://localhost/" });
const { document } = window;
Object.assign(globalThis, { window, document, location: window.location, localStorage: window.localStorage, IS_REACT_ACT_ENVIRONMENT: true });
const vite = await createServer({
  root: fileURLToPath(new URL("../", import.meta.url)), server: { middlewareMode: true, hmr: false, ws: false, watch: null },
});
after(async () => {
  await vite.close();
  await window.close();
});
const { createRoot } = await import("react-dom/client");
const { ExamHead, LesionScore } = await vite.ssrLoadModule("/src/rads/pack/panels.jsx");

const defs = {
  fields: { "nodule.physician_category": { label: "X-RADS" }, "exam.protocol": { label: "Kỹ thuật chụp" } }, layout: { sections: [] },
  result: {
    name: "X-RADS", exam_category: true, category_path: "impression.category", texts: {},
    categories: ["1", "2", "3"].map((code) => ({ code, label: `Nhãn ${code}`, management: "" })),
  },
};
const result = { applicable: true, category: "2", computed_category: "1", category_source: "physician", management: "Theo dõi.", missing: ["exam.protocol"] };

test("the bar sets, clears and asks; the lesion says its category", async () => {
  const sent = [];
  const h = { setValue: (path, v) => sent.push(["set", path, v]), revert: (path) => sent.push(["clear", path]) };
  const report = { form_id: "x", result, fields: {}, nodules: [] };
  const host = document.body.appendChild(document.createElement("div"));
  const root = createRoot(host);
  await act(async () => root.render(createElement("div", null,
    createElement(ExamHead, { report, defs, h, onFocus: (path) => sent.push(["go", path]) }),
    createElement(LesionScore, { report, defs, n: { id: 1, result: { category: "3", complete: true } } }))));
  const cells = [...host.querySelectorAll("li button")];
  assert.deepEqual(cells.map((b) => b.textContent), ["1", "2", "3"]);
  assert.equal(cells[1].getAttribute("aria-pressed"), "true");
  for (const button of [cells[2], cells[1], host.querySelector(".go")]) await act(async () => button.click());
  assert.deepEqual(sent, [["set", "impression.category", "3"], ["clear", "impression.category"], ["go", "exam.protocol"]]);
  assert.match(host.textContent, /X-RADS 2.*Nhãn 2.*Theo dõi\..*X-RADS cần: Kỹ thuật chụp.*X-RADS: 3/s);
  await act(async () => root.unmount());
});
