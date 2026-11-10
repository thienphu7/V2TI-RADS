// Soundtrack of the film: background music and sound effects, synthesised here from sine waves
// and filtered noise (no samples, no third-party recordings), then mixed with the narration
// clips by ffmpeg. Deterministic: the same timeline gives the same file.
import { spawnSync } from "node:child_process";
import { writeFileSync } from "node:fs";

const RATE = 48000;
const TAU = Math.PI * 2;
const hz = (midi) => 440 * 2 ** ((midi - 69) / 12);

/** Small deterministic noise source, so every render gives the same samples. */
function noiseSource(seed) {
  let state = seed >>> 0;
  return () => {
    state = (state + 0x6d2b79f5) >>> 0;
    let x = Math.imul(state ^ (state >>> 15), 1 | state);
    x = (x + Math.imul(x ^ (x >>> 7), 61 | x)) ^ x;
    return (((x ^ (x >>> 14)) >>> 0) / 4294967296) * 2 - 1;
  };
}

class Track {
  constructor(seconds) {
    this.length = Math.ceil(seconds * RATE);
    this.left = new Float32Array(this.length);
    this.right = new Float32Array(this.length);
  }

  /** Adds `seconds` of sound at `at`; `sample(t, i)` gives the mono value, `pan` is -1..1. */
  add(at, seconds, pan, sample) {
    const start = Math.round(at * RATE);
    const count = Math.round(seconds * RATE);
    const gainLeft = Math.cos((pan + 1) * Math.PI / 4);
    const gainRight = Math.sin((pan + 1) * Math.PI / 4);
    for (let i = 0; i < count; i += 1) {
      const index = start + i;
      if (index < 0 || index >= this.length) continue;
      const value = sample(i / RATE, i);
      this.left[index] += value * gainLeft;
      this.right[index] += value * gainRight;
    }
  }

  /** Two feedback delays, as a cheap sense of room. */
  echo(mix) {
    for (const [channel, delaySeconds] of [[this.left, 0.31], [this.right, 0.43]]) {
      const delay = Math.round(delaySeconds * RATE);
      const wet = new Float32Array(this.length);
      for (let i = delay; i < this.length; i += 1) wet[i] = (channel[i - delay] + wet[i - delay] * 0.5) * 0.5;
      for (let i = 0; i < this.length; i += 1) channel[i] += wet[i] * mix;
    }
  }

  mixIn(other, gain) {
    for (let i = 0; i < this.length; i += 1) { this.left[i] += other.left[i] * gain; this.right[i] += other.right[i] * gain; }
  }

  fade(seconds, total) {
    const count = Math.round(seconds * RATE);
    const end = Math.min(this.length, Math.round(total * RATE));
    for (let i = 0; i < this.length; i += 1) {
      const gain = i >= end ? 0 : Math.min(1, (end - i) / count);
      this.left[i] *= gain; this.right[i] *= gain;
    }
  }

  writeWav(file) {
    const data = Buffer.alloc(this.length * 4);
    for (let i = 0; i < this.length; i += 1) {
      data.writeInt16LE(Math.round(Math.max(-1, Math.min(1, this.left[i])) * 32767), i * 4);
      data.writeInt16LE(Math.round(Math.max(-1, Math.min(1, this.right[i])) * 32767), i * 4 + 2);
    }
    const header = Buffer.alloc(44);
    header.write("RIFF", 0); header.writeUInt32LE(36 + data.length, 4); header.write("WAVEfmt ", 8);
    header.writeUInt32LE(16, 16); header.writeUInt16LE(1, 20); header.writeUInt16LE(2, 22);
    header.writeUInt32LE(RATE, 24); header.writeUInt32LE(RATE * 4, 28); header.writeUInt16LE(4, 32); header.writeUInt16LE(16, 34);
    header.write("data", 36); header.writeUInt32LE(data.length, 40);
    writeFileSync(file, Buffer.concat([header, data]));
  }
}

// ---- music: a slow four-chord pad in D major with a sparse plucked line over it ----
const CHORDS = [
  [38, 57, 62, 66, 69, 73],  // Dmaj7
  [35, 54, 59, 62, 66, 69],  // Bm7
  [31, 55, 59, 62, 66, 71],  // Gmaj7
  [33, 52, 57, 61, 64, 69],  // A
];
const CHORD_S = 6;

function music(seconds, startsAt) {
  const pad = new Track(seconds);
  const pluck = new Track(seconds);
  const count = Math.ceil((seconds - startsAt) / CHORD_S);
  for (let c = 0; c < count; c += 1) {
    // the last chord is the home chord, so the film ends resolved
    const chord = c === count - 1 ? CHORDS[0] : CHORDS[c % CHORDS.length];
    const at = startsAt + c * CHORD_S;
    chord.forEach((note, voice) => {
      const frequency = hz(note);
      const level = voice === 0 ? 0.06 : 0.045;
      pad.add(at - 1.2, CHORD_S + 2.4, (voice % 3 - 1) * 0.5, (t) => {
        const envelope = Math.min(1, t / 1.8) * Math.min(1, (CHORD_S + 2.4 - t) / 1.8);
        const drift = 1 + 0.0025 * Math.sin(TAU * 0.21 * t + voice);
        return level * envelope * envelope * (Math.sin(TAU * frequency * drift * t) + 0.5 * Math.sin(TAU * frequency * 1.004 * t + 1) + (voice ? 0.12 * Math.sin(TAU * frequency * 2 * t) : 0));
      });
    });
    const tones = [chord[2], chord[4], chord[3], chord[5], chord[4], chord[3]];
    tones.forEach((note, step) => {
      if ((c + step) % 5 === 4) return;  // leave holes, so it does not tick like a clock
      const frequency = hz(note + 12);
      pluck.add(at + step, 1.6, step % 2 ? 0.55 : -0.55, (t) => 0.05 * Math.exp(-t * 3.2) * Math.min(1, t / 0.004) * (Math.sin(TAU * frequency * t) + 0.25 * Math.sin(TAU * frequency * 2 * t)));
    });
  }
  pluck.echo(0.6);
  pad.mixIn(pluck, 1);
  return pad;
}

// ---- sound effects ----
function effects(seconds, toNew) {
  const fx = new Track(seconds);
  const noise = noiseSource(20261110);
  const at = (old) => toNew(old);
  const tone = (old, frequency, length, level, pan = 0, bend = 1) => fx.add(at(old), length, pan, (t) => {
    const f = frequency * (bend + (1 - bend) * Math.exp(-t * 30));
    return level * Math.exp(-t * (5 / length)) * Math.min(1, t / 0.003) * (Math.sin(TAU * f * t) + 0.3 * Math.sin(TAU * f * 2.76 * t) * Math.exp(-t * 14));
  });
  const tick = (old, level = 0.12, pan = 0) => { let last = 0; fx.add(at(old), 0.02, pan, (t) => { const n = noise(); const high = n - last; last = n; return level * high * Math.exp(-t * 320); }); };
  const pop = (old, frequency = 520, pan = 0) => fx.add(at(old), 0.16, pan, (t) => 0.2 * Math.exp(-t * 28) * Math.sin(TAU * frequency * (0.6 + 0.4 * Math.exp(-t * 40)) * t));
  const click = (old) => { tick(old, 0.2); tick(old + 0.07, 0.12); fx.add(at(old), 0.05, 0, (t) => 0.16 * Math.exp(-t * 90) * Math.sin(TAU * 190 * t)); };
  const chime = (old, notes, level = 0.13) => notes.forEach((note, i) => tone(old + i * 0.09, hz(note), 1.1, level, i % 2 ? 0.35 : -0.35));
  const whoosh = (old, length = 0.9, level = 0.11) => { let low = 0; fx.add(at(old) - length / 2, length, 0, (t) => {
    const phase = t / length; const cutoff = 0.02 + 0.22 * Math.sin(Math.PI * phase) ** 2; low += cutoff * (noise() - low);
    return level * Math.sin(Math.PI * phase) ** 2 * low * 3; }); };
  const thud = (old) => fx.add(at(old), 0.22, 0, (t) => 0.3 * Math.exp(-t * 18) * Math.sin(TAU * (60 + 60 * Math.exp(-t * 30)) * t));

  // A: a dim room and two sonar-like pings
  { let low = 0; fx.add(0, at(5.2), 0, (t) => { low += 0.004 * (noise() - low); return 0.5 * low * Math.min(1, t / 1.5) * Math.min(1, (at(5.2) - t) / 1.2) + 0.012 * Math.sin(TAU * 55 * t) * Math.min(1, t / 1.5) * Math.min(1, (at(5.2) - t) / 1.2); }); }
  tone(0.4, 880, 1.4, 0.07, -0.4); tone(1.5, 880, 1.4, 0.06, 0.4); tone(2.8, 660, 1.6, 0.07, 0);
  // scene changes
  for (const cut of [5, 10, 23, 36, 44, 68, 74]) whoosh(cut);
  // B: title
  chime(5.5, [62, 69, 74, 78], 0.1);
  // C: microphone on, words arriving, template switch, mode switch
  tone(10.3, 587, 0.25, 0.12); tone(10.42, 880, 0.3, 0.12);
  for (const line of [11.2, 13.8, 16.2, 18.2]) for (let k = 0; k < 16; k += 1) tick(line + k * 0.105 + 0.02 * noise(), 0.05, 0.3);
  chime(13.0, [69, 76], 0.12);
  click(19.6);
  // D: each finding lands; the AI value; the physician's confirmation
  [24, 25, 26, 27, 28].forEach((t, i) => pop(t, 440 + i * 45, 0.3));
  [84, 88, 91].forEach((note, i) => tone(29.7 + i * 0.07, hz(note), 0.5, 0.07, 0.4));
  click(32.75); chime(33.05, [74, 81], 0.12);
  // E: points add up, the level lights, the recommendation
  [36.6, 37, 37.4, 37.8, 38.2].forEach((t, i) => pop(t, 392 + i * 50, -0.3 + i * 0.15));
  chime(38.8, [62, 66], 0.11); chime(39.7, [62, 69, 74], 0.16); pop(41.4, 620); chime(42.3, [69, 74], 0.1);
  // R: paper, reminders, the block and its release, print
  whoosh(44.4, 0.5, 0.08);
  [46.3, 47.8, 48.8].forEach((t) => tick(t, 0.14, 0.3));
  tone(51.7, 440, 0.35, 0.13); tone(51.87, 370, 0.45, 0.13);
  [52.3, 52.9, 53.5].forEach((t, i) => pop(t, 380 + i * 30, 0.3));
  thud(54.1);
  chime(57.6, [69, 73, 76], 0.12); tone(58.2, 784, 0.4, 0.1);
  click(63.2); chime(63.4, [74], 0.1); click(64.6); chime(64.7, [76], 0.1); click(65.9);
  { let low = 0; fx.add(at(66.0), 1.1, 0, (t) => { low += 0.18 * (noise() - low); return 0.09 * low * (0.5 + 0.5 * Math.sign(Math.sin(TAU * 9 * t))) * Math.min(1, (1.1 - t) / 0.2) + 0.03 * Math.sin(TAU * 120 * t) * Math.min(1, (1.1 - t) / 0.2); }); }
  chime(67.0, [74, 78, 81], 0.12);
  // P: the lock
  click(68.5); thud(68.56);
  // Z: three steps, then home
  [75, 75.6, 76.2].forEach((t, i) => tone(t, hz([62, 66, 69][i]), 0.6, 0.11, -0.4 + i * 0.4));
  fx.echo(0.35);
  return fx;
}

/** Writes music + effects to `bedFile`, then mixes the narration over it into `outFile`. */
export function buildSoundtrack({ lines, toNew, duration }, bedFile, outFile) {
  const bed = music(duration, toNew(4.6));
  bed.mixIn(effects(duration, toNew), 1);
  bed.fade(2.4, duration);
  bed.writeWav(bedFile);

  const inputs = lines.flatMap((line) => ["-i", line.file]);
  const delayed = lines.map((line, i) => `[${i + 1}:a]aresample=${RATE},adelay=${Math.round(line.startsAt * 1000)}:all=1[v${i}]`).join(";");
  const graph = [
    delayed,
    `${lines.map((_, i) => `[v${i}]`).join("")}amix=inputs=${lines.length}:normalize=0,highpass=f=70,acompressor=threshold=0.1:ratio=2.5:attack=8:release=160:makeup=1.6,asplit[voice][key]`,
    // the music steps back while someone is speaking
    "[0:a][key]sidechaincompress=threshold=0.02:ratio=5:attack=60:release=700[bed]",
    `[bed][voice]amix=inputs=2:normalize=0,loudnorm=I=-16:TP=-1.5:LRA=11,apad,atrim=0:${duration.toFixed(3)}[out]`,
  ].join(";");
  const run = spawnSync("ffmpeg", ["-hide_banner", "-loglevel", "error", "-y", "-i", bedFile, ...inputs, "-filter_complex", graph, "-map", "[out]", "-ar", String(RATE), "-ac", "2", outFile], { stdio: "inherit" });
  if (run.status !== 0) throw new Error("ffmpeg could not mix the soundtrack");
}
