"""Tiny numpy synth toolkit used for sound effects and music."""
import wave

import numpy as np

SR = 44100


def samples(dur, sr=SR):
    return max(1, int(round(dur * sr)))


def time_axis(dur, sr=SR):
    return np.arange(samples(dur, sr)) / sr


def glide(f0, f1, dur, curve=1.0, sr=SR):
    """Exponential pitch glide f0 -> f1; curve > 1 makes it fall faster at the start."""
    x = np.linspace(0, 1, samples(dur, sr)) ** curve
    return f0 * (f1 / f0) ** x


def phase_of(freq, n=None, sr=SR):
    freq = np.broadcast_to(np.asarray(freq, dtype=float), (n,) if n else np.shape(freq))
    return np.cumsum(freq) / sr  # cycles


def _polyblep(t, dt):
    """PolyBLEP residual to soften aliasing on saw/square discontinuities."""
    out = np.zeros_like(t)
    m = t < dt
    x = t[m] / dt[m]
    out[m] = x + x - x * x - 1.0
    m = t > 1.0 - dt
    x = (t[m] - 1.0) / dt[m]
    out[m] = x * x + x + x + 1.0
    return out


def osc(kind, freq, n=None, duty=0.5, sr=SR, phase0=0.0):
    """kind: sine, saw, square, tri. freq: scalar (needs n) or per-sample array."""
    freq = np.asarray(freq, dtype=float)
    if freq.ndim == 0:
        freq = np.full(n, float(freq))
    ph = (np.cumsum(freq) / sr + phase0) % 1.0
    dt = np.clip(freq / sr, 1e-6, 0.5)
    if kind == "sine":
        return np.sin(2 * np.pi * ph)
    if kind == "saw":
        return 2 * ph - 1 - _polyblep(ph, dt)
    if kind == "square":
        sq = np.where(ph < duty, 1.0, -1.0)
        return sq + _polyblep(ph, dt) - _polyblep((ph + 1 - duty) % 1.0, dt)
    if kind == "tri":
        return 4 * np.abs(ph - 0.5) - 1
    raise ValueError(kind)


def supersaw(freq, n, voices=5, detune=0.012, rng=None, sr=SR):
    rng = rng or np.random.default_rng(0)
    freq = np.asarray(freq, dtype=float)
    out = np.zeros(n)
    for i in range(voices):
        d = 1 + detune * (i - (voices - 1) / 2) / max(1, (voices - 1) / 2)
        out += osc("saw", freq * d, n, sr=sr, phase0=rng.random())
    return out / np.sqrt(voices)


def noise(n, rng=None):
    rng = rng or np.random.default_rng(0)
    return rng.uniform(-1, 1, n)


def env_exp(n, decay, sr=SR, attack=0.002):
    t = np.arange(n) / sr
    e = np.exp(-t / max(decay, 1e-4))
    a = samples(attack, sr)
    if a > 1:
        e[:a] *= np.linspace(0, 1, a)
    return e


def adsr(n, a, d, s, r, sr=SR):
    a_, d_, r_ = samples(a, sr), samples(d, sr), samples(r, sr)
    sus = max(0, n - a_ - d_ - r_)
    e = np.concatenate([np.linspace(0, 1, a_, endpoint=False),
                        np.linspace(1, s, d_, endpoint=False),
                        np.full(sus, s),
                        np.linspace(s, 0, r_)])
    if len(e) < n:
        e = np.pad(e, (0, n - len(e)))
    return e[:n]


# ------------------------------------------------------------------ filters

def svf(x, cutoff, q=0.7, mode="lp", sr=SR):
    """Chamberlin state-variable filter; cutoff may be a per-sample array.
    Pure-python loop: fine for short sound effects, too slow for long music stems."""
    cutoff = np.broadcast_to(np.asarray(cutoff, dtype=float), x.shape)
    f = 2 * np.sin(np.pi * np.clip(cutoff, 20, sr / 6) / sr)
    damp = 1.0 / max(q, 0.5)
    lp = bp = 0.0
    out = np.empty_like(x)
    xs, fs = x.tolist(), f.tolist()
    for i in range(len(xs)):
        fi = fs[i]
        hp = xs[i] - lp - damp * bp
        bp += fi * hp
        lp += fi * bp
        out[i] = lp if mode == "lp" else (bp if mode == "bp" else hp)
    return out


def fft_filter(x, lo=None, hi=None, order=2, sr=SR):
    """Static zero-phase low/high/band-pass via FFT (Butterworth-like magnitude)."""
    n = len(x)
    nfft = 1 << (n - 1).bit_length()
    spec = np.fft.rfft(x, nfft)
    f = np.fft.rfftfreq(nfft, 1 / sr)
    g = np.ones_like(f)
    if hi is not None:
        g /= np.sqrt(1 + (f / hi) ** (2 * order))
    if lo is not None:
        with np.errstate(divide="ignore"):
            g /= np.sqrt(1 + (lo / np.maximum(f, 1e-9)) ** (2 * order))
    return np.fft.irfft(spec * g, nfft)[:n]


def fft_convolve(x, ir):
    n = len(x) + len(ir) - 1
    nfft = 1 << (n - 1).bit_length()
    return np.fft.irfft(np.fft.rfft(x, nfft) * np.fft.rfft(ir, nfft), nfft)[:n]


# ------------------------------------------------------------------ effects

def drive(x, amount):
    return np.tanh(x * amount) / np.tanh(amount)


def bitcrush(x, bits=8, hold=1):
    if hold > 1:
        x = np.repeat(x[::hold], hold)[:len(x)]
    q = 2 ** (bits - 1)
    return np.round(x * q) / q


def delay(x, t, fb=0.35, mix=0.3, sr=SR, tail=True):
    d = samples(t, sr)
    reps = int(np.ceil(np.log(0.01) / np.log(max(fb, 1e-3)))) if fb > 0 else 1
    out = np.pad(x, (0, d * reps if tail else 0))
    wet = np.zeros_like(out)
    g = 1.0
    for k in range(1, reps + 1):
        g *= fb if k > 1 else 1.0
        wet[d * k:d * k + len(x)] += x[:len(out) - d * k] * g
    return out * (1 - mix) + wet * mix


def reverb_ir(seconds, sr=SR, rng=None, bright=6000, stereo=False):
    rng = rng or np.random.default_rng(7)
    n = samples(seconds, sr)
    t = np.arange(n) / sr
    env = np.exp(-6.9 * t / seconds)
    chans = []
    for _ in range(2 if stereo else 1):
        ir = rng.standard_normal(n) * env
        ir = fft_filter(ir, hi=bright, sr=sr)
        ir[: samples(0.004, sr)] *= np.linspace(0, 1, samples(0.004, sr))
        chans.append(ir / np.sqrt(np.sum(ir ** 2)))
    return chans if stereo else chans[0]


def reverb(x, seconds=1.2, mix=0.25, sr=SR, rng=None):
    wet = fft_convolve(x, reverb_ir(seconds, sr, rng))
    out = np.pad(x, (0, len(wet) - len(x)))
    return out * (1 - mix) + wet * mix


def fade_tail(x, ms=8, sr=SR):
    n = min(len(x), samples(ms / 1000, sr))
    x = x.copy()
    x[-n:] *= np.linspace(1, 0, n)
    return x


def trim_silence(x, thresh=1e-3):
    idx = np.nonzero(np.abs(x) > thresh)[0]
    return x[: idx[-1] + 1] if len(idx) else x[:1]


def normalize(x, peak=0.9):
    m = np.max(np.abs(x))
    return x * (peak / m) if m > 0 else x


def write_wav(path, x, sr=SR):
    """x: mono (n,) or stereo (n, 2) float in [-1, 1]."""
    x = np.clip(x, -1, 1)
    pcm = (x * 32767).astype("<i2")
    with wave.open(path, "wb") as w:
        w.setnchannels(1 if x.ndim == 1 else x.shape[1])
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm.tobytes())
