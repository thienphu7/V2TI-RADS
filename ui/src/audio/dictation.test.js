// "Đang nghe" is the physician's sign to speak: it must not show before audio really flows.
import assert from "node:assert/strict";
import { beforeEach, mock, test } from "node:test";
import { Dictation } from "./dictation.js";

let sockets;
let node;
let released;
class Socket {
  constructor() { this.sent = []; sockets.push(this); }
  send(x) { this.sent.push(typeof x === "string" ? JSON.parse(x).type : x.byteLength); }
  close() {}
  says(msg) { this.onmessage({ data: JSON.stringify(msg) }); }
  hello() { this.says({ type: "state", state: "listening", received: 0 }); }
}
const stub = (name, value) => Object.defineProperty(globalThis, name, { value, configurable: true });

beforeEach(() => {
  sockets = [];
  released = 0;
  mock.timers.reset();
  mock.timers.enable({ apis: ["setTimeout", "setInterval", "Date"] });
  const track = { stop() { released += 1; }, addEventListener() {} };
  const stream = { getTracks: () => [track], getAudioTracks: () => [track] };
  stub("navigator", { mediaDevices: { getUserMedia: async () => stream } });
  stub("location", { protocol: "http:", host: "test" });
  stub("WebSocket", Socket);
  stub("AudioContext", class {
    audioWorklet = { addModule: async () => {} };
    createMediaStreamSource() { return { connect() {} }; }
    async close() {}
  });
  stub("AudioWorkletNode", class { constructor() { this.port = {}; node = this; } });
});

async function start() {
  const seen = { states: [], errors: [] };
  const d = new Dictation("r1", { onState: (s) => seen.states.push(s), onError: (m) => seen.errors.push(m) });
  await d.start();
  return { d, seen };
}
/** 100 ms of audio from the microphone. */
const audio = () => node.port.onmessage({ data: { level: 0, pcm: new ArrayBuffer(3200) } });

test("a microphone slower than the server: listening from its first audio, which is sent", async () => {
  const { seen } = await start();
  sockets[0].hello();
  assert.deepEqual(seen.states, ["starting"]);
  audio();
  assert.deepEqual(seen.states, ["starting", "listening"]);
  assert.deepEqual(sockets[0].sent, [3200]);
});

test("a server slower than the microphone: listening from its answer", async () => {
  const { seen } = await start();
  audio();
  assert.deepEqual(seen.states, ["starting"]);
  sockets[0].hello();
  assert.deepEqual(seen.states, ["starting", "listening"]);
});

test("a microphone that never gives audio is reported and released", async () => {
  const { d, seen } = await start();
  sockets[0].hello();
  mock.timers.tick(10_000);
  assert.equal(d.state, "off");
  assert.equal(released, 1);
  assert.match(seen.errors[0], /^Micro không gửi âm thanh\./);
});

test("a microphone that works is never reported as silent", async () => {
  const { d, seen } = await start();
  sockets[0].hello();
  audio();
  mock.timers.tick(9_000);
  assert.equal(d.state, "listening");
  assert.deepEqual(seen.errors, []);
});
