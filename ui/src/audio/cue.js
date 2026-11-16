// Short tones that answer a voice command: the physician is looking at the ultrasound screen,
// not at this one. Each tone is 100 ms, too short for the dictation VAD to open an utterance on.
// On/off and loudness are a personal choice kept in this browser, like the microphone.
const KEY = "v2t-cue";
const TONES = { ok: [660, 880], waiting: [880], unknown: [330, 330] };
const MAX_GAIN = 0.4; // at volume 1; the default 0.3 is the level the cues were first tuned at
const DEFAULTS = { on: true, volume: 0.3 };

let prefs = read();
let ctx;

function read() {
  try {
    const saved = JSON.parse(localStorage.getItem(KEY) || "{}");
    const volume = Number(saved.volume);
    return { on: saved.on !== false, volume: volume > 0 && volume <= 1 ? volume : DEFAULTS.volume };
  } catch {
    return { ...DEFAULTS };
  }
}

export function getCuePrefs() {
  return prefs;
}

/** Change on/off or volume (0–1]; kept until the page reloads when the browser refuses storage. */
export function setCuePrefs(change) {
  prefs = { ...prefs, ...change };
  try { localStorage.setItem(KEY, JSON.stringify(prefs)); } catch { /* this page only */ }
}

export function playCue(kind) {
  if (!prefs.on) return;
  try {
    ctx ||= new AudioContext();
    const t0 = ctx.currentTime;
    const peak = MAX_GAIN * prefs.volume;
    TONES[kind].forEach((hz, i) => {
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      const at = t0 + i * 0.13;
      osc.frequency.value = hz;
      gain.gain.setValueAtTime(0.0001, at);
      gain.gain.exponentialRampToValueAtTime(peak, at + 0.01);
      gain.gain.exponentialRampToValueAtTime(0.0001, at + 0.1);
      osc.connect(gain).connect(ctx.destination);
      osc.start(at);
      osc.stop(at + 0.11);
    });
  } catch { /* no audio output: the note on screen still shows */ }
}
