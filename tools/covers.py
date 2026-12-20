"""Synthwave covers of the original Doom music.

Reads each MUS lump, plays its notes on synthwave instruments (chosen by the
General MIDI program of each channel), adds sidechain pumping and reverb, and
writes music/D_XXXX.ogg so each song replaces its original lump by name.
"""
import os
import shutil
import subprocess
import tempfile
import time
import zlib
from concurrent.futures import ProcessPoolExecutor

import numpy as np

import mus
from synth import (drive, env_exp, fft_convolve, fft_filter, noise, osc, reverb_ir, samples,
                   supersaw, write_wav)

SR = 32000
OGG_QUALITY = "0"   # libvorbis -q:a (about 64 kbps; synth loops hold up well, keeps the pk3 small)

# ------------------------------------------------------------------ instrument choice

def voice_for_program(p):
    if p <= 7:
        return "epiano"
    if p <= 15:
        return "bell"
    if p <= 23:
        return "organ"
    if p == 28:
        return "mute"
    if p in (29, 30):
        return "powersaw"
    if p == 31:
        return "bell"
    if p <= 27:
        return "pluck"
    if p <= 39:
        return "bass"
    if p in (45, 46):
        return "pluck"
    if p == 47:
        return "tom"
    if p <= 55:
        return "pad"
    if p <= 63:
        return "brass"
    if p <= 79:
        return "softlead"
    if p <= 87:
        return "lead"
    if p <= 95:
        return "pad"
    if p <= 103:
        return "shimmer"
    if p <= 111:
        return "pluck"
    if p <= 119:
        return "tom"
    return "swell"


# level, reverb send, sidechain amount
MIX = {
    "epiano": (0.50, 0.30, 0.3), "bell": (0.35, 0.40, 0.2), "organ": (0.24, 0.20, 0.5),
    "mute": (0.55, 0.10, 0.3), "powersaw": (0.42, 0.15, 0.5), "pluck": (0.40, 0.30, 0.3),
    "bass": (0.60, 0.00, 0.6), "tom": (0.55, 0.25, 0.0), "pad": (0.28, 0.35, 0.6),
    "brass": (0.35, 0.25, 0.4), "softlead": (0.38, 0.35, 0.2), "lead": (0.38, 0.35, 0.2),
    "shimmer": (0.22, 0.45, 0.5), "swell": (0.20, 0.40, 0.3),
}
RELEASE = {"pad": 0.35, "shimmer": 0.6, "swell": 0.3, "organ": 0.05, "bass": 0.05,
           "powersaw": 0.10, "lead": 0.12, "softlead": 0.12, "brass": 0.12, "epiano": 0.25,
           "bell": 0.6, "pluck": 0.25, "mute": 0.06, "tom": 0.4}


def mtof(m):
    return 440.0 * 2 ** ((np.asarray(m, dtype=float) - 69) / 12)


def gate_env(n, gate, a, d, s, r):
    """ADSR where the release starts at sample `gate` (note-off)."""
    t = np.arange(n) / SR
    a = max(a, 1e-3)
    env = np.where(t < a, t / a, s + (1 - s) * np.exp(-(t - a) / max(d, 1e-3)))
    if gate < n:
        lvl = env[max(gate - 1, 0)]
        rt = (np.arange(n - gate)) / SR
        env[gate:] = lvl * np.exp(-rt / max(r / 4, 1e-3))
    return env


def lowpass_env(x, lo, hi, env):
    """Cheap filter envelope: crossfade a dark and a bright copy."""
    dark = fft_filter(x, hi=lo, sr=SR)
    bright = fft_filter(x, hi=hi, sr=SR)
    return dark + (bright - dark) * env


def render_voice(kind, f, dur, rng):
    """f: frequency, scalar or per-sample array (len >= note length incl. release)."""
    rel = RELEASE.get(kind, 0.1)
    n = samples(dur + rel, SR)
    gate = samples(dur, SR)
    if np.ndim(f) == 0:
        f = np.full(n, float(f))
    else:
        f = np.concatenate([f, np.full(max(0, n - len(f)), f[-1])])[:n]

    if kind == "pluck":
        x = osc("saw", f, n, sr=SR) * 0.5 + osc("square", f * 1.003, n, duty=0.3, sr=SR) * 0.5
        e = env_exp(n, 0.22, SR, attack=0.002)
        x = lowpass_env(x, 700, 5000, env_exp(n, 0.08, SR))
        return x * e * gate_env(n, gate, 0.002, 10, 1, rel)
    if kind == "mute":
        x = osc("saw", f, n, sr=SR) + osc("square", f / 2, n, sr=SR) * 0.6
        x = lowpass_env(x, 400, 2600, env_exp(n, 0.05, SR))
        return drive(x, 1.8) * env_exp(n, 0.09, SR, attack=0.002) * gate_env(n, gate, 0.002, 10, 1, rel)
    if kind == "powersaw":
        x = supersaw(f, n, voices=3, detune=0.010, rng=rng, sr=SR) + 0.5 * osc("square", f / 2, n, sr=SR)
        x = fft_filter(drive(x * 1.5, 2.5), hi=3800, sr=SR)
        return x * gate_env(n, gate, 0.004, 0.25, 0.75, rel)
    if kind == "bass":
        x = osc("saw", f, n, sr=SR) + 0.8 * osc("square", f / 2, n, sr=SR)
        x = lowpass_env(x, 300, 1600, env_exp(n, 0.12, SR))
        return drive(x, 1.4) * gate_env(n, gate, 0.003, 0.2, 0.85, rel)
    if kind == "pad":
        x = supersaw(f, n, voices=5, detune=0.014, rng=rng, sr=SR)
        x = fft_filter(x, hi=2200, sr=SR)
        return x * gate_env(n, gate, min(0.08, dur * 0.3), 0.4, 0.8, rel)
    if kind == "shimmer":
        x = supersaw(f * 2, n, voices=4, detune=0.02, rng=rng, sr=SR)
        x = fft_filter(x, lo=400, hi=7000, sr=SR)
        trem = 1 + 0.25 * np.sin(2 * np.pi * 5 * np.arange(n) / SR)
        return x * trem * gate_env(n, gate, 0.25, 0.5, 0.8, rel)
    if kind == "brass":
        x = osc("saw", f, n, sr=SR) + osc("saw", f * 1.006, n, sr=SR)
        swell = 1 - np.exp(-np.arange(n) / SR / 0.08)
        x = lowpass_env(x, 500, 3500, swell)
        return drive(x, 1.5) * gate_env(n, gate, 0.02, 0.3, 0.8, rel)
    if kind in ("lead", "softlead"):
        t = np.arange(n) / SR
        vib = 1 + 0.007 * np.sin(2 * np.pi * 5.5 * t) * np.clip((t - 0.15) / 0.2, 0, 1)
        if kind == "lead":
            x = osc("saw", f * vib, n, sr=SR) * 0.6 + osc("square", f * vib * 1.004, n, sr=SR) * 0.4
            x = fft_filter(x, hi=4500, sr=SR)
        else:
            x = osc("square", f * vib, n, sr=SR) * 0.5 + osc("tri", f * vib, n, sr=SR) * 0.7
            x = fft_filter(x, hi=3000, sr=SR)
        return x * gate_env(n, gate, 0.01, 0.3, 0.8, rel)
    if kind == "epiano":
        idx = 1.8 * np.exp(-np.arange(n) / SR / 0.3) + 0.3
        mod = osc("sine", f, n, sr=SR) * idx * f
        x = osc("sine", f + mod, n, sr=SR) + 0.4 * osc("sine", f * 2, n, sr=SR)
        return x * gate_env(n, gate, 0.003, 0.8, 0.35, rel)
    if kind == "bell":
        idx = 3.0 * np.exp(-np.arange(n) / SR / 0.25) + 0.5
        mod = osc("sine", f * 3.5, n, sr=SR) * idx * f
        x = osc("sine", f + mod, n, sr=SR)
        return x * env_exp(n, 0.5, SR, attack=0.002) * gate_env(n, gate, 0.002, 10, 1, rel)
    if kind == "organ":
        x = osc("square", f, n, sr=SR) * 0.5 + osc("square", f * 2, n, sr=SR) * 0.25 + osc("sine", f / 2, n, sr=SR) * 0.4
        x = fft_filter(x, hi=2500, sr=SR)
        return x * gate_env(n, gate, 0.01, 1, 1, rel)
    if kind == "tom":
        sweep = f * (1 + np.exp(-np.arange(n) / SR / 0.04))
        x = osc("sine", sweep, n, sr=SR) + 0.15 * noise(n, rng) * env_exp(n, 0.01, SR)
        return x * env_exp(n, 0.3, SR, attack=0.001)
    if kind == "swell":
        x = fft_filter(noise(n, rng), lo=max(80, f[0] * 0.7), hi=f[0] * 3 + 500, sr=SR)
        return x * gate_env(n, gate, 0.2, 1, 1, rel) * 1.5
    raise ValueError(kind)


# ------------------------------------------------------------------ drums

DRUM_GAIN = {35: 0.85, 36: 0.85}
TOM_PITCH = {41: 78, 43: 92, 45: 108, 47: 126, 48: 148, 50: 172}
METAL = [205.3, 304.4, 369.6, 522.7, 540.0, 800.0]  # 808-style cymbal oscillators


def _metal(n, rng, lo=6500):
    x = sum(osc("square", f, n, sr=SR, phase0=rng.random()) for f in METAL)
    return fft_filter(x + 0.6 * noise(n, rng), lo=lo, hi=14000, sr=SR)


def drum_sample(note, rng):
    """Mono or stereo sample for a GM drum note."""
    if note in (35, 36):
        n = samples(0.35, SR)
        f = 45 + 110 * np.exp(-np.arange(n) / SR / 0.035)
        x = osc("sine", f, n, sr=SR) * env_exp(n, 0.16, SR, attack=0.001)
        return drive(x * 1.2 + noise(n, rng) * env_exp(n, 0.003, SR) * 0.3, 1.8)
    if note in (38, 40):
        n = samples(0.25, SR)
        tone = osc("tri", 190 * (1 + 0.6 * np.exp(-np.arange(n) / SR / 0.01)), n, sr=SR) * env_exp(n, 0.06, SR)
        dry = tone * 0.7 + fft_filter(noise(n, rng), lo=900, hi=9000, sr=SR) * env_exp(n, 0.09, SR)
        irl, irr = reverb_ir(1.6, SR, rng, bright=7000, stereo=True)
        g, fade = samples(0.28, SR), samples(0.03, SR)
        wet = np.stack([fft_convolve(dry, irl)[: g + fade], fft_convolve(dry, irr)[: g + fade]], 1)
        wet[g:] *= np.linspace(1, 0, fade)[:, None]
        wet[:n] += dry[:, None] / 1.1
        return wet * 1.1
    if note in (37, 39):  # rim / clap
        n = samples(0.2, SR)
        nz = fft_filter(noise(n, rng), lo=1100, hi=5000, sr=SR)
        e = np.zeros(n)
        for k, off in enumerate((0, 0.011, 0.022)):
            s = samples(off, SR)
            e[s:] += np.exp(-np.arange(n - s) / SR / (0.008 if k < 2 else 0.06))
        return nz * e * 0.8
    if note in (42, 44):
        n = samples(0.06, SR)
        return _metal(n, rng, 7000) * env_exp(n, 0.015, SR, attack=0.0005) * 0.5
    if note == 46:
        n = samples(0.35, SR)
        return _metal(n, rng, 7000) * env_exp(n, 0.1, SR, attack=0.0005) * 0.45
    if note in (49, 52, 55, 57):
        n = samples(1.6, SR)
        return _metal(n, rng, 4500) * env_exp(n, 0.5, SR, attack=0.001) * 0.45
    if note in (51, 53, 59):
        n = samples(0.4, SR)
        return _metal(n, rng, 5000) * env_exp(n, 0.15, SR, attack=0.0005) * 0.3
    if note in TOM_PITCH:
        return render_voice("tom", TOM_PITCH[note], 0.35, rng) * 0.8
    if note in (54, 69, 70, 82):  # shakers / tambourine / cabasa
        n = samples(0.08, SR)
        return fft_filter(noise(n, rng), lo=6000, sr=SR) * env_exp(n, 0.025, SR, attack=0.008) * 0.35
    if note in (73, 74, 75, 76, 77, 85):  # guiro, claves, blocks, castanets -> blips
        n = samples(0.06, SR)
        f = {75: 2500, 76: 1800, 77: 1400, 85: 3000}.get(note, 2000)
        return osc("square", f, n, sr=SR, duty=0.3) * env_exp(n, 0.015, SR) * 0.25
    n = samples(0.1, SR)
    return fft_filter(noise(n, rng), lo=2000, sr=SR) * env_exp(n, 0.03, SR) * 0.3


# ------------------------------------------------------------------ song rendering

def _bend_curve(note, n):
    """Per-sample pitch multiplier for a note with pitch-bend events."""
    times = np.array([b[0] for b in note.bends]) - note.start
    semis = np.array([b[1] for b in note.bends])
    t = np.arange(n) / SR
    idx = np.clip(np.searchsorted(times, t, side="right") - 1, 0, len(semis) - 1)
    return 2 ** (semis[idx] / 12)


def _place(buf, x, pos, pan=0.0, gain=1.0):
    if pos >= len(buf):
        return
    if x.ndim == 1:
        l, r = np.cos((pan + 1) * np.pi / 4) * 1.414, np.sin((pan + 1) * np.pi / 4) * 1.414
        end = min(pos + len(x), len(buf))
        seg = x[: end - pos] * gain
        buf[pos:end, 0] += seg * l
        buf[pos:end, 1] += seg * r
    else:
        end = min(pos + len(x), len(buf))
        buf[pos:end] += x[: end - pos] * gain


def render_song(song, seed=0):
    rng = np.random.default_rng(seed)
    tail = samples(3.0, SR)
    L = max(samples(song.length, SR), 1)
    n = L + tail
    drums = np.zeros((n, 2), dtype=np.float32)
    music = np.zeros((n, 2), dtype=np.float32)
    send = np.zeros((n, 2), dtype=np.float32)
    sc = np.zeros((n, 2), dtype=np.float32)  # sidechain-able part of `music`
    cache = {}
    drum_cache = {}
    kicks = []

    for note in song.notes:
        pos = samples(note.start, SR)
        if note.channel == mus.PERCUSSION:
            key = note.pitch
            if key not in drum_cache:
                drum_cache[key] = drum_sample(key, rng)
            x = drum_cache[key]
            _place(drums, x, pos, note.pan * 0.6, note.velocity * DRUM_GAIN.get(key, 1.0))
            if key in (35, 36):
                kicks.append(pos)
            if key in TOM_PITCH:
                _place(send, x, pos, note.pan, note.velocity * 0.25)
            continue

        kind = voice_for_program(note.program)
        dur = max(0.03, note.end - note.start)
        level, rev, side = MIX[kind]
        bent = len(note.bends) > 1 or abs(note.bends[0][1]) > 1e-3
        if bent:
            nn = samples(dur + RELEASE.get(kind, 0.1), SR)
            f = mtof(note.pitch) * _bend_curve(note, nn)
            x = render_voice(kind, f, dur, rng)
        else:
            key = (kind, note.pitch, round(dur, 2))
            if key not in cache:
                cache[key] = render_voice(kind, float(mtof(note.pitch)), round(dur, 2), rng).astype(np.float32)
            x = cache[key]
        g = note.velocity * level
        _place(sc if side > 0.3 else music, x, pos, note.pan * 0.8, g)
        if rev:
            _place(send, x, pos, note.pan, g * rev)

    # sidechain pump: duck the sustained parts on each kick (ignoring fast double-kick runs)
    pump = np.ones(n, dtype=np.float32)
    shape = 1 - 0.4 * np.exp(-np.arange(samples(0.25, SR)) / SR / 0.08)
    last = -10 ** 9
    for p in sorted(kicks):
        if p - last < samples(0.18, SR):
            continue
        last = p
        end = min(p + len(shape), n)
        pump[p:end] = np.minimum(pump[p:end], shape[: end - p])

    irl, irr = reverb_ir(2.4, SR, np.random.default_rng(5), bright=5500, stereo=True)
    rev = np.stack([fft_convolve(send[:, 0], irl)[:n], fft_convolve(send[:, 1], irr)[:n]], 1)

    mix = drums + music + sc * pump[:, None] + rev.astype(np.float32) * 0.5
    del drums, music, sc, send, rev
    # loop: wrap the tail around to the start
    mix[: n - L] += mix[L:]
    mix = mix[:L].astype(np.float64)
    mix = np.stack([fft_filter(mix[:, c], lo=28, sr=SR) for c in range(2)], 1)
    ref = max(float(np.percentile(np.abs(mix), 99.95)), 1e-6)
    return np.tanh(mix / ref * 0.95) * 0.93


# ------------------------------------------------------------------ batch

def _job(args):
    name, data, out_dir = args
    t = time.time()
    song = mus.parse(data)
    audio = render_song(song, seed=zlib.crc32(name.encode()))
    tmp = tempfile.mkdtemp(prefix="neoncover_")
    try:
        wav = os.path.join(tmp, name + ".wav")
        write_wav(wav, audio, SR)
        ff = shutil.which("ffmpeg")
        if ff:
            out = os.path.join(out_dir, name + ".ogg")
            r = subprocess.run([ff, "-y", "-loglevel", "error", "-i", wav, "-c:a", "libvorbis",
                                "-q:a", OGG_QUALITY, out], capture_output=True, text=True)
            if r.returncode != 0:
                raise RuntimeError(r.stderr[:300])
        else:
            out = os.path.join(out_dir, name + ".wav")
            shutil.copyfile(wav, out)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return name, song.length, len(song.notes), os.path.getsize(out), time.time() - t


def build_all(out_dir, lumps, workers=None):
    """lumps: [(name, mus_bytes)]."""
    os.makedirs(out_dir, exist_ok=True)
    workers = workers or max(1, min(4, (os.cpu_count() or 2) - 1))
    jobs = [(name, data, out_dir) for name, data in lumps]
    total = 0
    with ProcessPoolExecutor(max_workers=workers) as ex:
        for name, length, notes, size, secs in ex.map(_job, jobs):
            total += size
            print(f"  {name:9s} {length:5.0f}s  {notes:5d} notes  {size / 1e6:4.1f} MB  ({secs:.0f}s)")
    print(f"  covers: {len(jobs)} songs, {total / 1e6:.1f} MB")
