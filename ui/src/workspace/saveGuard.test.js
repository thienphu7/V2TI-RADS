// Two screens on one case: a change lands on what was seen, or says that it did not.
import assert from "node:assert/strict";
import { test } from "node:test";
import { StaleEditError, rests, saveOnSeen } from "./saveGuard.js";

const field = (path, value, status = "suggested") => [path, { path, value, status }];
const view = (version, over = {}) => ({
  version,
  status: "draft",
  nodules: [{ id: 1, anchor: "a1" }],
  fields: Object.fromEntries([field("nodules.1.margin", "smooth"), field("gland.echotexture", null, "missing")]),
  transcript: [{ id: "s1", text: "bờ đều" }],
  patient: { history: {} },
  report: { defaults_in_use: ["lymph"], sections: [{ key: "conclusion", lines: [{ indent: 1, spans: [{ text: "TR4" }] }] }] },
  ...over,
});

/** A server that holds `stored` and refuses other versions; `then` replaces it before a reload. */
function server(stored) {
  const sent = [];
  return {
    sent,
    send: (version) => {
      sent.push(version);
      if (version !== stored.version) return Promise.reject(Object.assign(new Error("changed"), { code: "REPORT_CHANGED" }));
      return Promise.resolve("saved");
    },
    reload: () => Promise.resolve(stored),
  };
}

const save = (shown, stored, read) => {
  const s = server(stored);
  return { s, done: saveOnSeen({ current: () => shown, reload: s.reload, read, was: read(shown), send: s.send }) };
};

test("a newer version with the same field is no conflict", async () => {
  const { s, done } = save(view(3), view(5), rests.field("nodules.1.margin"));
  assert.equal(await done, "saved");
  assert.deepEqual(s.sent, [3, 5]);
});

test("a field changed elsewhere is not overwritten", async () => {
  const other = view(5, { fields: Object.fromEntries([field("nodules.1.margin", "irregular", "confirmed")]) });
  const { s, done } = save(view(3), other, rests.field("nodules.1.margin"));
  await assert.rejects(done, (err) => err instanceof StaleEditError && err.latest === other);
  assert.deepEqual(s.sent, [3]);
});

test("the same number standing for another nodule is a conflict", async () => {
  const { done } = save(view(3), view(4, { nodules: [{ id: 1, anchor: "b7" }] }), rests.field("nodules.1.margin"));
  await assert.rejects(done, StaleEditError);
});

test("signing never moves on to a version that was not read", async () => {
  const { s, done } = save(view(3), view(4), rests.all);
  await assert.rejects(done, StaleEditError);
  assert.deepEqual(s.sent, [3]);
});

test("a screen that already moved on since the change began sends nothing", async () => {
  const s = server(view(4));
  const done = saveOnSeen({ current: () => view(4), reload: s.reload, read: rests.all, was: 3, send: s.send });
  await assert.rejects(done, StaleEditError);
  assert.deepEqual(s.sent, []);
});

test("formatting changed elsewhere is not overwritten", async () => {
  const other = view(5);
  other.report.sections[0].lines[0].spans[0].marks = ["bold"];
  const { s, done } = save(view(3), other, rests.section("conclusion"));
  await assert.rejects(done, StaleEditError);
  assert.deepEqual(s.sent, [3]);
});

test("accepting suggestions covers only those that were shown", async () => {
  const more = view(4);
  more.fields["nodules.1.shape"] = { path: "nodules.1.shape", value: "taller", status: "suggested" };
  await assert.rejects(save(view(3), more, rests.suggestions).done, StaleEditError);
});

test("a case signed elsewhere is a conflict for every change", async () => {
  const signed = view(4, { status: "finalized" });
  for (const read of [rests.field("gland.echotexture"), rests.section("conclusion"), rests.defaults, rests.history,
    rests.template, rests.nodule(1), rests.segment("s1"), rests.signatory("doctor_name")]) {
    await assert.rejects(save(view(3), signed, read).done, StaleEditError);
  }
});

test("other errors pass through", async () => {
  const boom = Object.assign(new Error("x"), { code: "INVALID_FIELD" });
  await assert.rejects(saveOnSeen({ current: () => view(1), reload: async () => view(1), read: rests.all, was: 1,
    send: () => Promise.reject(boom) }), (err) => err === boom);
});

test("a case that never stands still gives up instead of trying forever", async () => {
  let v = 1;
  let sent = 0;
  const done = saveOnSeen({ current: () => view(v), reload: async () => view(++v), read: rests.history, was: rests.history(view(1)),
    send: () => { sent += 1; return Promise.reject(Object.assign(new Error("c"), { code: "REPORT_CHANGED" })); } });
  await assert.rejects(done, StaleEditError);
  assert.equal(sent, 4);
});
