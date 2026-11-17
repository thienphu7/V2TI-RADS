// The microphone worklet (public/pcm-worklet.js) must deliver clean 16 kHz PCM16 to dictation
// and voice enrollment. Run with `npm test` (node --test, no extra dependency).
// Signals are synthetic tones; the worklet runs in a node:vm context with stubbed audio globals.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import vm from "node:vm";

const SOURCE = readFileSync(new URL("../../public/pcm-worklet.js", import.meta.url), "utf8");
const BLOCK = 128; // render quantum size of the Web Audio API
const OUT_RATE = 16000;
const CHUNK = 1600;

/** Feed `seconds` of a sine (Hz, amplitude) at `rate` through the worklet; return what it posts. */
function runWorklet(rate, { freq, amp = 0.5, seconds = 1.05 }) {
  const posts = [];
  let consumed = 0;
  let Processor = null;
  class AudioWorkletProcessor {
    constructor() {
      this.port = { postMessage: (msg) => posts.push({ ...msg, consumed }) };
    }
  }
  const context = vm.createContext({
    AudioWorkletProcessor,
    sampleRate: rate,
    registerProcessor: (name, cls) => {
      assert.equal(name, "pcm-downsampler");
      Processor = cls;
    },
  });
  vm.runInContext(SOURCE, context);
  const proc = new Processor();
  const blocks = Math.ceil((seconds * rate) / BLOCK);
  for (let b = 0; b < blocks; b++) {
    const ch = new Float32Array(BLOCK);
    for (let j = 0; j < BLOCK; j++) ch[j] = amp * Math.sin((2 * Math.PI * freq * (b * BLOCK + j)) / rate);
    consumed += BLOCK;
    assert.equal(proc.process([[ch]]), true);
  }
  const pcm = new Float32Array(posts.length * CHUNK);
  posts.forEach((p, k) => {
    // The vm realm has its own ArrayBuffer, so `instanceof` cannot be used here.
    assert.equal(Object.prototype.toString.call(p.pcm), "[object ArrayBuffer]");
    const ints = new Int16Array(p.pcm);
    assert.equal(ints.length, CHUNK);
    for (let j = 0; j < CHUNK; j++) pcm[k * CHUNK + j] = ints[j] / 32768;
  });
  return { posts, pcm };
}

/** Largest deviation of `y[start..start+n)` from its least-squares sine at `freq` (n = whole periods). */
function sineResidual(y, freq, start, n) {
  const w = (2 * Math.PI * freq) / OUT_RATE;
  let a = 0;
  let b = 0;
  for (let k = start; k < start + n; k++) {
    a += y[k] * Math.cos(w * k);
    b += y[k] * Math.sin(w * k);
  }
  a = (2 * a) / n;
  b = (2 * b) / n;
  let worst = 0;
  for (let k = start; k < start + n; k++) {
    worst = Math.max(worst, Math.abs(y[k] - (a * Math.cos(w * k) + b * Math.sin(w * k))));
  }
  return { worst, amplitude: Math.hypot(a, b) };
}

function rms(y, start) {
  let sum = 0;
  for (let k = start; k < y.length; k++) sum += y[k] * y[k];
  return Math.sqrt(sum / (y.length - start));
}

const SKIP = 800; // first 50 ms of output: filter warm-up

for (const rate of [48000, 44100]) {
  test(`a 300 Hz tone at ${rate} Hz comes out as a clean 16 kHz sine without dropped samples`, () => {
    const { posts, pcm } = runWorklet(rate, { freq: 300 });
    assert.equal(posts.length, 10, "1.05 s of input yields ten full 100 ms chunks");
    const n = Math.floor((pcm.length - SKIP) / 160) * 160; // 160 samples = 3 periods of 300 Hz
    const { worst, amplitude } = sineResidual(pcm, 300, SKIP, n);
    assert.ok(Math.abs(amplitude - 0.5) < 0.01, `amplitude ${amplitude}`);
    assert.ok(worst < 0.005, `largest deviation from the sine is ${worst}`);
  });

  test(`every chunk at ${rate} Hz has a finite level and arrives every 100 ms`, () => {
    const { posts } = runWorklet(rate, { freq: 300 });
    const ratio = rate / OUT_RATE;
    posts.forEach((p, k) => {
      assert.equal(typeof p.level, "number");
      assert.ok(Number.isFinite(p.level), `chunk ${k} level ${p.level}`);
      assert.ok(Math.abs(p.level - 0.5 / Math.SQRT2) < 0.01, `chunk ${k} level ${p.level}`);
      const expected = (k + 1) * CHUNK * ratio;
      assert.ok(Math.abs(p.consumed - expected) <= BLOCK + ratio, `chunk ${k} after ${p.consumed} input samples`);
    });
  });

  test(`a 1 kHz tone at ${rate} Hz passes with near-unity gain`, () => {
    const { pcm } = runWorklet(rate, { freq: 1000 });
    const gain = rms(pcm, SKIP) / (0.5 / Math.SQRT2);
    assert.ok(Math.abs(gain - 1) < 0.02, `gain ${gain}`);
  });
}

for (const [rate, freq] of [[48000, 12000], [48000, 9500], [44100, 12000], [44100, 10000]]) {
  test(`a ${freq} Hz tone at ${rate} Hz is filtered out instead of aliasing into speech`, () => {
    const { pcm } = runWorklet(rate, { freq });
    const gain = rms(pcm, SKIP) / (0.5 / Math.SQRT2);
    assert.ok(gain < 0.01, `stopband gain ${gain}`);
  });
}

test("16 kHz input passes through unchanged", () => {
  const { posts, pcm } = runWorklet(OUT_RATE, { freq: 1000 });
  assert.equal(posts.length, 10);
  for (let k = 0; k < pcm.length; k++) {
    const x = 0.5 * Math.sin((2 * Math.PI * 1000 * k) / OUT_RATE);
    assert.ok(Math.abs(pcm[k] - x) < 1e-4, `sample ${k}: ${pcm[k]} vs ${x}`);
  }
});
