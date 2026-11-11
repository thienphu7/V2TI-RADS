// Soundtrack of the film: background music and sound effects, synthesised here from sine waves
// and filtered noise (no samples, no third-party recordings), then mixed with the narration
// clips by ffmpeg at fixed gains. Deterministic: the same timeline gives the same file.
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

// ---- music: a slow pad in D major with a sparse plucked line; it grows with the three steps ----
const CHORDS = [
  [38, 57, 62, 66, 69, 73],  // Dmaj7
  [35, 54, 59, 62, 66, 69],  // Bm7
  [31, 55, 59, 62, 66, 71],  // Gmaj7
  [33, 52, 57, 61, 64, 69],  // A
  [30, 54, 57, 61, 64, 69],  // F#m7
  [35, 54, 59, 62, 66, 71],  // Bm9
  [31, 55, 59, 62, 67, 71],  // G
  [33, 52, 57, 62, 64, 69],  // Asus4
];
const CHORD_S = 5;

/** Music level over the film (0..1): quiet room, bloom on the title, rising with the steps. */
function intensity(toNew) {
  const points = [[0, 0.25], [13, 0.3], [17.4, 0.75], [22, 0.6], [33, 0.7], [47, 0.85], [66, 0.95], [75, 0.75], [86, 0.9], [93.5, 0.8]]
    .map(([old, level]) => [toNew(old), level]);
  return (t) => {
    let i = 1;
    while (i < points.length - 1 && t > points[i][0]) i += 1;
    const [t0, l0] = points[i - 1];
    const [t1, l1] = points[i];
    return l0 + Math.min(Math.max((t - t0) / (t1 - t0), 0), 1) * (l1 - l0);
  };
}

function music(seconds, toNew) {
  const pad = new Track(seconds);
  const pluck = new Track(seconds);
  const level = intensity(toNew);
  const pluckFrom = toNew(17.2);
  const count = Math.ceil(seconds / CHORD_S);
  for (let c = 0; c < count; c += 1) {
    // the film ends on the home chord, so it sounds resolved
    const chord = c >= count - 2 ? CHORDS[0] : CHORDS[c % CHORDS.length];
    const at = c * CHORD_S;
    const here = level(at + CHORD_S / 2);
    chord.forEach((note, voice) => {
      const frequency = hz(note);
      const gain = (voice === 0 ? 0.06 : 0.045) * here;
      pad.add(at - 1.2, CHORD_S + 2.4, (voice % 3 - 1) * 0.5, (t) => {
        const envelope = Math.min(1, t / 1.8) * Math.min(1, (CHORD_S + 2.4 - t) / 1.8);
        const drift = 1 + 0.0025 * Math.sin(TAU * 0.21 * t + voice);
        return gain * envelope * envelope * (Math.sin(TAU * frequency * drift * t) + 0.5 * Math.sin(TAU * frequency * 1.004 * t + 1) + (voice ? 0.12 * Math.sin(TAU * frequency * 2 * t) : 0));
      });
    });
    if (at < pluckFrom) continue;
    const tones = [chord[2], chord[4], chord[3], chord[5], chord[4]];
    tones.forEach((note, step) => {
      if ((c + step) % 4 === 3) return;  // leave holes, so it does not tick like a clock
      const frequency = hz(note + 12);
      pluck.add(at + step, 1.6, step % 2 ? 0.55 : -0.55, (t) => 0.05 * here * Math.exp(-t * 3.2) * Math.min(1, t / 0.004) * (Math.sin(TAU * frequency * t) + 0.25 * Math.sin(TAU * frequency * 2 * t)));
    });
  }
  pluck.echo(0.6);
  pad.mixIn(pluck, 1);
  return pad;
}

// ---- sound effects, placed at instants of the picture's own timeline (see src/intro.html) ----
function effects(seconds, toNew) {
  const fx = new Track(seconds);
  const noise = noiseSource(20261111);
  const at = (old) => toNew(old);
  const tone = (old, frequency, length, level, pan = 0) => fx.add(at(old), length, pan, (t) =>
    level * Math.exp(-t * (5 / length)) * Math.min(1, t / 0.003) * (Math.sin(TAU * frequency * t) + 0.3 * Math.sin(TAU * frequency * 2.76 * t) * Math.exp(-t * 14)));
  const tick = (old, level = 0.12, pan = 0) => { let last = 0; fx.add(at(old), 0.02, pan, (t) => { const n = noise(); const high = n - last; last = n; return level * high * Math.exp(-t * 320); }); };
  const typing = (old, keys = 9, pan = -0.4) => { for (let k = 0; k < keys; k += 1) tick(old + k * 0.1 + 0.025 * noise(), 0.07, pan); };
  const pop = (old, frequency = 520, pan = 0) => fx.add(at(old), 0.16, pan, (t) => 0.2 * Math.exp(-t * 28) * Math.sin(TAU * frequency * (0.6 + 0.4 * Math.exp(-t * 40)) * t));
  const click = (old) => { tick(old, 0.2); tick(old + 0.07, 0.12); fx.add(at(old), 0.05, 0, (t) => 0.16 * Math.exp(-t * 90) * Math.sin(TAU * 190 * t)); };
  const chime = (old, notes, level = 0.13) => notes.forEach((note, i) => tone(old + i * 0.09, hz(note), 1.1, level, i % 2 ? 0.35 : -0.35));
  const whoosh = (old, length = 0.9, level = 0.1) => { let low = 0; fx.add(at(old) - length / 2, length, 0, (t) => {
    const phase = t / length; const cutoff = 0.02 + 0.22 * Math.sin(Math.PI * phase) ** 2; low += cutoff * (noise() - low);
    return level * Math.sin(Math.PI * phase) ** 2 * low * 3; }); };
  const thud = (old, level = 0.3) => fx.add(at(old), 0.22, 0, (t) => level * Math.exp(-t * 18) * Math.sin(TAU * (60 + 60 * Math.exp(-t * 30)) * t));
  const chapter = (old, note) => { whoosh(old + 0.1, 0.8, 0.12); thud(old + 0.2, 0.22); chime(old + 0.3, [note, note + 7], 0.12); };

  // H: the room. A low room tone, the machine's soft pings, the secretary's keyboard
  { const end = at(17.4); let low = 0; fx.add(0, end, 0, (t) => { low += 0.004 * (noise() - low); const fade = Math.min(1, t / 1.5) * Math.min(1, (end - t) / 1.2); return (0.45 * low + 0.01 * Math.sin(TAU * 55 * t)) * fade; }); }
  tone(0.6, 880, 1.4, 0.05, 0.5); tone(2.0, 880, 1.4, 0.045, 0.5);
  whoosh(2.3, 1.2, 0.07); whoosh(4.8, 1.0, 0.07);
  typing(6.0); typing(6.6); typing(7.2, 6);
  pop(7.8, 640, -0.3);
  pop(10.0, 420, -0.5); pop(11.0, 470, -0.3);
  whoosh(13.4, 1.0, 0.08);
  chime(13.9, [69, 76], 0.11);
  [15.0, 15.5, 16.0].forEach((t, i) => pop(t, 520 + i * 50, 0.4));
  whoosh(16.4, 1.2, 0.1);
  // T: title
  chime(17.6, [62, 69, 74, 78], 0.11);
  // chapter cards
  chapter(22, 62); chapter(33, 64); chapter(66, 66);
  // C: microphone on, words arriving, template switch, mode switch
  tone(24.3, 587, 0.25, 0.1); tone(24.42, 880, 0.3, 0.1);
  typing(24.6, 9, 0.3); typing(29.0, 8, 0.3); typing(30.0, 8, 0.3); typing(31.0, 8, 0.3);
  whoosh(28.4, 0.8, 0.08); chime(28.3, [69, 76], 0.12);
  click(31.8);
  // D: each finding lands; the AI value; the physician's confirmation
  [35.6, 36.1, 36.6, 37.1, 37.6].forEach((t, i) => pop(t, 440 + i * 45, 0.3));
  whoosh(38.5, 0.8, 0.07); whoosh(40.0, 0.8, 0.07);
  [84, 88, 91].forEach((note, i) => tone(40.05 + i * 0.07, hz(note), 0.5, 0.07, 0.4));
  click(43.3); chime(43.5, [74, 81], 0.12);
  // E: points add up, the level lights, the recommendation
  [47.6, 48.0, 48.4, 48.8, 49.2].forEach((t, i) => pop(t, 392 + i * 50, -0.3 + i * 0.15));
  chime(49.8, [62, 66], 0.1); chime(50.7, [62, 69, 74], 0.15); pop(52.4, 620); chime(53.3, [69, 74], 0.1);
  // R: reminders, the block and its release
  tone(55.8, 440, 0.35, 0.12); tone(55.97, 370, 0.45, 0.12);
  [56.3, 56.8, 57.3].forEach((t, i) => pop(t, 380 + i * 30, 0.3));
  thud(57.7); whoosh(58.5, 0.8, 0.07);
  chime(61.7, [69, 73, 76], 0.12); tone(62.4, 784, 0.4, 0.1);
  // confirm, preview, print
  click(69.0); chime(69.2, [74], 0.1); click(70.4); chime(70.5, [76], 0.1); click(71.7);
  { let low = 0; fx.add(at(71.8), 1.1, 0, (t) => { low += 0.18 * (noise() - low); const fade = Math.min(1, (1.1 - t) / 0.2); return (0.09 * low * (0.5 + 0.5 * Math.sign(Math.sin(TAU * 9 * t))) + 0.03 * Math.sin(TAU * 120 * t)) * fade; }); }
  chime(72.9, [74, 78, 81], 0.12);
  // S: who it helps; P: the lock
  whoosh(75.0); pop(75.4, 440, -0.4); pop(76.6, 520, 0.4);
  whoosh(81.0); click(81.5); thud(81.56);
  // Z: three steps, then home
  whoosh(86.0);
  [87, 87.6, 88.2].forEach((t, i) => tone(t, hz([62, 66, 69][i]), 0.6, 0.11, -0.4 + i * 0.4));
  fx.echo(0.35);
  return fx;
}

// ---- mix ----
const VOICE_LUFS = -15.5;    // narration, measured and set with a fixed gain
const MUSIC_GAIN = 0.65;    // music between narration (title bloom, last seconds)
const MUSIC_DUCK = 0.24;    // music while someone speaks: about 20 dB under the voice
const EFFECTS_GAIN = 0.7;
const HOLD_S = 1.6;         // pauses shorter than this do not let the music come back up

function ffmpeg(args, capture = false) {
  const run = spawnSync("ffmpeg", ["-hide_banner", "-nostats", "-y", ...args], { encoding: "utf8", stdio: capture ? "pipe" : ["ignore", "inherit", "inherit"] });
  if (run.status !== 0) throw new Error(`ffmpeg failed: ${run.stderr ?? ""}`);
  return run.stderr ?? "";
}

/** Integrated loudness of a file in LUFS (EBU R128). */
export function loudness(file, filter = "anull") {
  const log = ffmpeg(["-i", file, "-af", `${filter},ebur128`, "-f", "null", "-"], true);
  return Number(log.slice(log.lastIndexOf("Integrated loudness")).match(/I:\s+(-?[\d.]+) LUFS/)[1]);
}

/** Gain of the music over time: down while a line is spoken, with slow ramps and no pumping. */
function duck(track, lines) {
  const spans = [];
  for (const line of lines) {
    const start = line.startsAt - 0.5;
    const end = line.startsAt + line.seconds + 0.4;
    if (spans.length && start - spans.at(-1)[1] < HOLD_S) spans.at(-1)[1] = end;
    else spans.push([start, end]);
  }
  const ramp = 0.9;
  for (let i = 0; i < track.length; i += 1) {
    const t = i / RATE;
    let down = 0;
    for (const [start, end] of spans) down = Math.max(down, Math.min(1, (t - start) / ramp + 1, (end - t) / ramp + 1));
    const smooth = Math.max(0, Math.min(1, down));
    const gain = MUSIC_GAIN + (MUSIC_DUCK - MUSIC_GAIN) * smooth * smooth * (3 - 2 * smooth);
    track.left[i] *= gain; track.right[i] *= gain;
  }
}

/** Writes the stems to `dir` and the final mix to `outFile`. No dynamic normalisation: every
 *  level is a fixed gain, so the music cannot swell between two sentences. */
export function buildSoundtrack({ lines, toNew, duration }, dir, outFile) {
  const musicTrack = music(duration, toNew);
  duck(musicTrack, lines);
  musicTrack.fade(2.6, duration);
  musicTrack.writeWav(`${dir}/stem-music.wav`);
  const fx = effects(duration, toNew);
  fx.fade(1.5, duration);
  fx.writeWav(`${dir}/stem-effects.wav`);

  const inputs = lines.flatMap((line) => ["-i", line.file]);
  const delayed = lines.map((line, i) => `[${i}:a]aresample=${RATE},adelay=${Math.round(line.startsAt * 1000)}:all=1[v${i}]`).join(";");
  const voiceRaw = `${dir}/stem-voice-raw.wav`;
  ffmpeg(["-loglevel", "error", ...inputs, "-filter_complex",
    `${delayed};${lines.map((_, i) => `[v${i}]`).join("")}amix=inputs=${lines.length}:normalize=0,highpass=f=70,acompressor=threshold=0.12:ratio=2:attack=8:release=160,apad,atrim=0:${duration.toFixed(3)}[out]`,
    "-map", "[out]", "-ar", String(RATE), "-ac", "2", voiceRaw]);
  const voiceGain = 10 ** ((VOICE_LUFS - loudness(voiceRaw)) / 20);
  const voice = `${dir}/stem-voice.wav`;
  ffmpeg(["-loglevel", "error", "-i", voiceRaw, "-af", `volume=${voiceGain.toFixed(4)}`, voice]);
  ffmpeg(["-loglevel", "error", "-i", voice, "-i", `${dir}/stem-music.wav`, "-i", `${dir}/stem-effects.wav`, "-filter_complex",
    `[2:a]volume=${EFFECTS_GAIN}[fx];[0:a][1:a][fx]amix=inputs=3:normalize=0,alimiter=limit=0.84:attack=3:release=60:level=disabled[out]`,
    "-map", "[out]", "-ar", String(RATE), "-ac", "2", outFile]);
}
