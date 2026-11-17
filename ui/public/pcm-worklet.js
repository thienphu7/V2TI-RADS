// Downsample microphone audio to 16 kHz mono PCM16 and post ~100 ms chunks plus a level.
const OUT_RATE = 16000;
const CHUNK = 1600; // 100 ms at 16 kHz
// Below the 8 kHz output Nyquist so the filter's transition band does not fold back into speech.
const CUTOFF_HZ = 7000;

/** Blackman-windowed sinc low-pass, normalized to unity DC gain. */
function lowPassTaps(rate) {
  // Taps grow with the decimation ratio to keep a ~4 kHz transition band at any input rate.
  const n = 2 * Math.ceil((10.5 * rate) / OUT_RATE) + 1;
  const mid = (n - 1) / 2;
  const fc = CUTOFF_HZ / rate;
  const taps = new Float32Array(n);
  let sum = 0;
  for (let k = 0; k < n; k++) {
    const t = k - mid;
    const sinc = t === 0 ? 2 * fc : Math.sin(2 * Math.PI * fc * t) / (Math.PI * t);
    const w = 0.42 - 0.5 * Math.cos((2 * Math.PI * k) / (n - 1)) + 0.08 * Math.cos((4 * Math.PI * k) / (n - 1));
    taps[k] = sinc * w;
    sum += taps[k];
  }
  for (let k = 0; k < n; k++) taps[k] /= sum;
  return taps;
}

class PcmDownsampler extends AudioWorkletProcessor {
  constructor() {
    super();
    this.ratio = sampleRate / OUT_RATE;
    // At 16 kHz (or below) nothing can alias, so samples pass through unfiltered.
    this.taps = this.ratio > 1 ? lowPassTaps(sampleRate) : null;
    // Input history written twice so the FIR reads it contiguously without a modulo.
    this.hist = this.taps ? new Float32Array(2 * this.taps.length) : null;
    this.w = 0;
    this.y = new Float32Array(128);
    // Next output position in input samples relative to the current block; -1 is `prev`,
    // the previous block's last sample, so interpolation stays correct across block edges.
    this.pos = 0;
    this.prev = 0;
    this.out = new Int16Array(CHUNK);
    this.n = 0;
    this.sumSq = 0;
  }

  filter(x) {
    const h = this.taps;
    if (!h) return x;
    const n = h.length;
    this.w = this.w === 0 ? n - 1 : this.w - 1;
    this.hist[this.w] = x;
    this.hist[this.w + n] = x;
    let acc = 0;
    for (let k = 0; k < n; k++) acc += h[k] * this.hist[this.w + k];
    return acc;
  }

  process(inputs) {
    const ch = inputs[0] && inputs[0][0];
    if (!ch || ch.length === 0) return true;
    const len = ch.length;
    if (this.y.length < len) this.y = new Float32Array(len);
    const y = this.y;
    for (let j = 0; j < len; j++) y[j] = this.filter(ch[j]);
    // linear interpolation at fractional positions in (-1, len - 1]
    while (this.pos <= len - 1) {
      const i = Math.floor(this.pos);
      const f = this.pos - i;
      const a = i < 0 ? this.prev : y[i];
      const s = f === 0 ? a : a * (1 - f) + y[i + 1] * f;
      const v = Math.max(-1, Math.min(1, s));
      this.out[this.n++] = v < 0 ? v * 0x8000 : v * 0x7fff;
      this.sumSq += v * v;
      if (this.n === this.out.length) {
        const level = Math.sqrt(this.sumSq / this.n);
        this.port.postMessage({ pcm: this.out.buffer, level }, [this.out.buffer]);
        this.out = new Int16Array(CHUNK);
        this.n = 0;
        this.sumSq = 0;
      }
      this.pos += this.ratio;
    }
    this.prev = y[len - 1];
    this.pos -= len;
    return true;
  }
}

registerProcessor("pcm-downsampler", PcmDownsampler);
