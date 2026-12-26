import assert from "node:assert/strict";
import { beforeEach, mock, test } from "node:test";
import { DictationLink } from "./link.js";

const S = 32000; // bytes of one second
let sockets;
class Socket {
  constructor(url) { this.url = url; this.sent = []; this.readyState = 0; sockets.push(this); }
  send(x) { this.sent.push(typeof x === "string" ? JSON.parse(x).type : x.byteLength); }
  close() { this.readyState = 3; }
  // what the server does
  says(msg) { this.readyState = 1; this.onmessage({ data: JSON.stringify(msg) }); }
  hello(received = 0) { this.says({ type: "state", state: "listening", received }); }
  drops() { this.readyState = 3; this.onclose({}); }
}
const last = () => sockets.at(-1);

function link() {
  const seen = { links: [], messages: [], failed: [] };
  const l = new DictationLink({
    url: (q) => q, WebSocket: Socket,
    onMessage: (m) => seen.messages.push(m), onLink: (s) => seen.links.push(s), onFail: (f) => seen.failed.push(f),
  });
  l.open();
  return { l, seen };
}
const second = () => new ArrayBuffer(S);

beforeEach(() => {
  sockets = [];
  mock.timers.reset();
  mock.timers.enable({ apis: ["setTimeout", "setInterval", "Date"] });
});

test("after a drop the audio is sent again from where the server asks", () => {
  const { l, seen } = link();
  last().hello();
  for (let i = 0; i < 3; i += 1) l.push(second());
  last().says({ type: "ack", stored: S });
  last().drops();
  l.push(second()); // still recording
  assert.deepEqual(seen.links, ["open", "lost"]);
  mock.timers.tick(1000);
  assert.deepEqual({ offset: last().url.offset, captured: last().url.captured }, { offset: S, captured: 4 * S });
  assert.equal(last().url.session, sockets[0].url.session);
  assert.deepEqual(last().sent, []); // nothing before the server says where to start
  last().hello(1.5 * S);
  assert.deepEqual(last().sent, [S / 2, S, S]);
  assert.deepEqual(seen.links, ["open", "lost", "open"]);
});

test("a pause made offline reaches the server between the right words", () => {
  const { l } = link();
  last().hello();
  last().drops();
  l.push(second());
  l.control("pause");
  l.control("resume");
  l.push(second());
  mock.timers.tick(1000);
  last().hello();
  assert.deepEqual(last().sent, [S, "pause", "resume", S]);
});

test("the end is delivered after a drop, and only then is the dictation over", async () => {
  const { l } = link();
  last().hello();
  last().drops();
  l.push(second());
  let over = false;
  const done = l.finish().then(() => { over = true; });
  mock.timers.tick(1000);
  await Promise.resolve();
  assert.equal(over, false);
  last().hello();
  assert.deepEqual(last().sent, [S, "stop"]);
  last().says({ type: "state", state: "stopped", stored: S });
  await done;
  assert.equal(l.pending, 0);
});

test("a connection lost while the pass is transcribed is followed up", async () => {
  const { l } = link();
  last().hello();
  l.push(second());
  const done = l.finish();
  last().says({ type: "state", state: "transcribing" });
  last().drops();
  mock.timers.tick(1000);
  last().hello(S);
  assert.deepEqual(last().sent, ["stop"]);
  last().says({ type: "state", state: "stopped", stored: S });
  await done;
});

test("a server that takes the audio but no longer answers counts as gone", () => {
  const { l, seen } = link();
  last().hello();
  for (let i = 0; i < 12; i += 1) { l.push(second()); mock.timers.tick(1000); }
  assert.equal(seen.links.at(-1), "lost");
  assert.ok(sockets.length > 1);
});

test("silence from the server is normal while nothing is sent", () => {
  const { seen } = link();
  last().hello();
  mock.timers.tick(300_000);
  assert.deepEqual(seen.links, ["open"]);
});

test("a server still loading its model is asked again; one that refuses is not", () => {
  const { seen } = link();
  last().hello();
  last().drops();
  mock.timers.tick(1000);
  last().says({ type: "error", code: "MODEL_NOT_READY", message: "x" });
  last().drops();
  const tries = sockets.length;
  mock.timers.tick(6000);
  assert.ok(sockets.length > tries);
  last().says({ type: "error", code: "NOT_AUTHENTICATED", message: "Phiên đã hết" });
  last().drops();
  assert.equal(seen.failed[0].code, "NOT_AUTHENTICATED");
  const after = sockets.length;
  mock.timers.tick(60_000);
  assert.equal(sockets.length, after);
});

test("a first connection that fails is reported at once", () => {
  const { seen } = link();
  last().drops();
  assert.equal(seen.failed.length, 1);
  assert.equal(sockets.length, 1);
});

test("after ten minutes without a server it gives up and says how much is missing", async () => {
  const { l, seen } = link();
  last().hello();
  l.push(second()); l.push(second());
  last().says({ type: "ack", stored: S });
  last().drops();
  const done = l.finish();
  for (let i = 0; i < 700; i += 1) { mock.timers.tick(1000); if (last().readyState === 0) last().drops(); }
  await done;
  assert.deepEqual(seen.failed, [{ seconds: 1 }]);
});

test("speech muted by voice stays muted until the resume the server has dealt with", () => {
  const { l } = link();
  last().hello();
  l.push(second());
  last().says({ type: "state", state: "muted", stored: S });
  l.push(second());
  l.control("resume");
  last().drops();
  mock.timers.tick(1000);
  assert.equal(last().url.muted, true); // the second before "resume" must not reach the report
  last().hello(S);
  assert.deepEqual(last().sent, [S, "resume"]);
  l.push(second());
  last().says({ type: "ack", stored: 2.5 * S });
  last().drops();
  mock.timers.tick(1000);
  assert.equal(last().url.muted, false);
});

test("the page is told only of states the physician did not set", () => {
  const { l, seen } = link();
  last().hello();
  l.control("pause");
  last().says({ type: "state", state: "paused" });
  last().drops();
  mock.timers.tick(1000);
  last().hello();
  assert.deepEqual(seen.messages.map((m) => m.state), ["listening"]);
});
