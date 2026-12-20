"""Synthwave replacements for every Doom sound effect (DS* lumps).

Each lump name maps to a recipe. Names not listed fall back to a recipe
picked from the name (SIT = sight, ACT = active, PN/PAIN = pain, DTH = death).
"""
import os
import zlib

import numpy as np

from synth import (SR, adsr, bitcrush, delay, drive, env_exp, fade_tail, fft_filter, glide,
                   noise, normalize, osc, reverb, samples, supersaw, svf, time_axis,
                   trim_silence, write_wav)


def mix(*parts):
    """Sum signals of different lengths (zero-padded to the longest)."""
    n = max(len(p) for p in parts)
    out = np.zeros(n)
    for p in parts:
        out[:len(p)] += p
    return out


def _rng(name):
    return np.random.default_rng(zlib.crc32(name.encode()))


# ------------------------------------------------------------------ building blocks

def zap(f0, f1, dur, kind="saw", curve=0.6, decay=None, q=2.0, cut=(6000, 900)):
    n = samples(dur)
    f = glide(f0, f1, dur, curve)
    x = osc(kind, f, n) + 0.5 * osc("square", f * 1.01, n, duty=0.3)
    x = svf(x, glide(cut[0], cut[1], dur, 0.7), q=q)
    return x * env_exp(n, decay or dur / 3)


def fm_laser(f0, f1, dur, index=(6, 0.5), ratio=1.5):
    n = samples(dur)
    f = glide(f0, f1, dur, 0.5)
    idx = np.linspace(index[0], index[1], n)
    mod = osc("sine", f * ratio, n) * idx * f
    return osc("sine", f + mod, n) * env_exp(n, dur / 2.5)


def blast(dur, rng, tone=70, bright=5000, thump=1.0):
    n = samples(dur)
    nz = noise(n, rng)
    nz = svf(nz, glide(bright, 300, dur, 0.5), q=0.8)
    body = osc("sine", glide(tone * 2.5, tone * 0.6, dur, 0.4), n) * env_exp(n, dur / 4) * thump
    click = osc("square", glide(1800, 200, 0.03), samples(0.03))
    click = np.pad(click * env_exp(len(click), 0.008), (0, n - len(click)))
    return drive(nz * env_exp(n, dur / 4) * 1.4 + body + click * 0.5, 2.5)


def explosion(dur, rng, big=1.0):
    n = samples(dur)
    nz = noise(n, rng)
    nz = svf(nz, glide(4000 * big, 120, dur, 0.4), q=0.9)
    rumble = osc("sine", glide(110, 32, dur, 0.5), n) * env_exp(n, dur / 2.5)
    crackle = bitcrush(noise(n, rng), 4, 30) * env_exp(n, dur / 6) * 0.3
    x = drive((nz * 1.6 + rumble * 1.2 + crackle) * env_exp(n, dur / 3, attack=0.004), 3.0)
    return reverb(x, 0.9, 0.25, rng=rng)


def whoosh(dur, rng, f0, f1, q=3.0, shape=None):
    n = samples(dur)
    x = svf(noise(n, rng), glide(f0, f1, dur, 1.0), q=q, mode="bp")
    e = shape if shape is not None else adsr(n, dur * 0.2, dur * 0.3, 0.6, dur * 0.4)
    return x * e * 2.5


def motor(dur, f, rng, wobble=0.15, rate=18, bright=2500):
    n = samples(dur)
    t = time_axis(dur)
    freq = f * (1 + wobble * np.sin(2 * np.pi * rate * t))
    x = osc("saw", freq, n) + 0.6 * osc("square", freq * 0.5, n, duty=0.25)
    x = fft_filter(x + 0.3 * noise(n, rng), hi=bright)
    return drive(x * 1.5, 2.0) * adsr(n, 0.01, 0.05, 0.9, 0.04)


def arp(notes, step, dur_each=None, kind="square", tail=0.15, echo=True):
    dur_each = dur_each or step * 1.5
    total = step * len(notes) + dur_each + tail
    out = np.zeros(samples(total))
    for i, f in enumerate(notes):
        n = samples(dur_each)
        tone = osc(kind, f, n, duty=0.25) * 0.6 + osc("sine", f * 2, n) * 0.4
        s = samples(step * i)
        out[s:s + n] += tone * env_exp(n, dur_each / 3)
    if echo:
        out = delay(out, step * 1.5, 0.35, 0.35)
    return out


def thud(dur, f=90):
    n = samples(dur)
    return osc("sine", glide(f * 2, f * 0.5, dur, 0.4), n) * env_exp(n, dur / 3)


def clank(dur, rng, base=300):
    n = samples(dur)
    x = sum(osc("sine", base * r, n) / (k + 1) for k, r in enumerate((1.0, 2.76, 5.40, 8.93)))
    return (x * env_exp(n, dur / 5) + 0.3 * noise(n, rng) * env_exp(n, 0.01)) * 0.8


def voice(base, dur, rng, contour=(1.0, 1.3, 0.8), rough=2.5, formants=(600, 1400), crush=True):
    """Growly synth 'vocal': detuned saws through two swept band-passes."""
    n = samples(dur)
    t = time_axis(dur)
    pts = np.linspace(0, 1, len(contour))
    shape = np.interp(np.linspace(0, 1, n), pts, contour)
    vib = 1 + 0.04 * np.sin(2 * np.pi * rng.uniform(5, 9) * t) + 0.02 * rng.standard_normal() * t
    f = base * shape * vib
    src = osc("saw", f, n) + 0.7 * osc("saw", f * 1.007, n) + 0.5 * osc("square", f * 0.5, n)
    sweep = np.interp(np.linspace(0, 1, n), pts, np.array(contour) / max(contour))
    f1 = svf(src, formants[0] * (0.6 + 0.8 * sweep), q=4, mode="bp")
    f2 = svf(src, formants[1] * (0.7 + 0.6 * sweep), q=5, mode="bp")
    x = drive((f1 + 0.7 * f2) * 2.0, rough)
    if crush:
        x = bitcrush(x, 7, 2)
    return x * adsr(n, 0.02, dur * 0.3, 0.75, dur * 0.35)


def shimmer(dur, f0, f1, rng):
    n = samples(dur)
    f = glide(f0, f1, dur, 1.0)
    x = supersaw(f, n, voices=5, detune=0.02, rng=rng)
    x = fft_filter(x, lo=300, hi=9000)
    x = x * adsr(n, dur * 0.3, dur * 0.2, 0.7, dur * 0.4)
    return delay(x, 0.09, 0.45, 0.4)


# ------------------------------------------------------------------ monster voice table
# base pitch (Hz) and formants by the sound name's monster prefix
MONSTERS = {
    "POS": (160, (700, 1500)), "BG": (230, (800, 1800)), "SGT": (85, (450, 1100)),
    "CAC": (110, (500, 1200)), "BRS": (70, (400, 900)), "KNT": (82, (420, 1000)),
    "SKL": (420, (1200, 2600)), "SKE": (260, (900, 2200)), "MAN": (58, (350, 800)),
    "SPI": (55, (330, 760)), "BSP": (140, (600, 1600)), "CYB": (45, (300, 700)),
    "PE": (150, (550, 1300)), "VIL": (180, (700, 1900)), "SS": (170, (700, 1600)),
    "KEEN": (320, (1000, 2400)), "BOS": (40, (260, 640)), "PL": (200, (700, 1700)),
    "DM": (120, (500, 1200)), "PO": (160, (700, 1500)), "VI": (180, (700, 1900)),
    "MN": (60, (350, 800)), "P": (200, (700, 1700)),
}

KINDS = {
    "sight": dict(dur=1.0, contour=(0.9, 1.35, 1.1, 0.7)),
    "active": dict(dur=0.6, contour=(1.0, 0.85, 1.0, 0.8)),
    "pain": dict(dur=0.4, contour=(1.2, 1.6, 0.9)),
    "death": dict(dur=1.2, contour=(1.3, 1.0, 0.6, 0.35)),
}


def monster_key(stem):
    for pre in sorted(MONSTERS, key=len, reverse=True):
        if stem.startswith(pre):
            return pre
    return None


def kind_of(stem):
    if "SIT" in stem:
        return "sight"
    if "ACT" in stem:
        return "active"
    if "PAIN" in stem or stem.endswith(("PN", "PAI")):
        return "pain"
    if "DTH" in stem or "DETH" in stem or "DIE" in stem or stem.endswith("DT"):
        return "death"
    return None


def monster_voice(stem, rng):
    kind = kind_of(stem) or "active"
    key = monster_key(stem) or "POS"
    base, formants = MONSTERS[key]
    spec = KINDS[kind]
    jitter = rng.uniform(0.9, 1.1)
    x = voice(base * jitter, spec["dur"] * rng.uniform(0.9, 1.15), rng, spec["contour"],
              formants=formants)
    if kind == "death":
        x = reverb(x, 1.4, 0.3, rng=rng)
    elif kind == "sight":
        x = delay(x, 0.12, 0.3, 0.25)
    return x


# ------------------------------------------------------------------ named recipes

def R(name):
    rng = _rng(name)
    s = name[2:]  # strip DS
    r = {
        # weapons
        "PISTOL": lambda: mix(zap(1900, 260, 0.22, curve=0.4), 0.4 * blast(0.12, rng, thump=0.3)),
        "SHOTGN": lambda: mix(blast(0.55, rng, tone=65), 0.5 * zap(900, 120, 0.3)),
        "DSHTGN": lambda: mix(blast(0.75, rng, tone=50, bright=7000) * 1.2, 0.6 * zap(700, 60, 0.45)),
        "SGCOCK": lambda: arp([520, 390], 0.12, 0.05, kind="square", echo=False),
        "DBOPN": lambda: arp([300, 450], 0.08, 0.05, echo=False),
        "DBLOAD": lambda: arp([450, 600, 750], 0.06, 0.04, echo=False),
        "DBCLS": lambda: arp([600, 300], 0.07, 0.05, echo=False),
        "PLASMA": lambda: fm_laser(1400, 500, 0.28),
        "BFG": lambda: _bfg(rng),
        "RLAUNC": lambda: mix(whoosh(0.6, rng, 300, 2500, q=2), 0.6 * zap(400, 70, 0.45, kind="square")),
        "RXPLOD": lambda: explosion(1.3, rng),
        "BAREXP": lambda: explosion(1.5, rng, big=1.2),
        "FIRSHT": lambda: mix(zap(800, 150, 0.45, kind="square", q=3), 0.5 * whoosh(0.4, rng, 2000, 400)),
        "FIRXPL": lambda: explosion(0.6, rng, big=0.7),
        "SAWUP": lambda: motor(0.75, 55, rng) * np.linspace(0.6, 1, samples(0.75)),
        "SAWIDL": lambda: motor(0.35, 55, rng, wobble=0.25, rate=12),
        "SAWFUL": lambda: motor(0.35, 85, rng, bright=4500),
        "SAWHIT": lambda: mix(motor(0.35, 90, rng, bright=5500), 0.6 * blast(0.25, rng, thump=0.4)),
        "PUNCH": lambda: mix(thud(0.22, 110), 0.4 * blast(0.1, rng, thump=0)),
        # world
        "PSTART": lambda: mix(whoosh(0.5, rng, 200, 1200), 0.5 * thud(0.25, 70)),
        "PSTOP": lambda: mix(thud(0.3, 60), 0.5 * clank(0.3, rng, 220)),
        "STNMOV": lambda: motor(0.3, 40, rng, wobble=0.05, rate=6, bright=800),
        "DOROPN": lambda: mix(whoosh(0.9, rng, 250, 3000, q=4), 0.3 * motor(0.9, 45, rng, 0.03, 4, 700)),
        "DORCLS": lambda: mix(whoosh(0.9, rng, 3000, 250, q=4), 0.3 * motor(0.9, 45, rng, 0.03, 4, 700)),
        "BDOPN": lambda: whoosh(0.5, rng, 300, 4000, q=4),
        "BDCLS": lambda: whoosh(0.5, rng, 4000, 300, q=4),
        "SWTCHN": lambda: arp([880, 1320], 0.05, 0.08, echo=False),
        "SWTCHX": lambda: arp([1320, 880], 0.05, 0.08, echo=False),
        "ITEMUP": lambda: arp([1047, 1319, 1568], 0.045, 0.09),
        "WPNUP": lambda: arp([523, 659, 784, 1047], 0.07, 0.14),
        "GETPOW": lambda: mix(arp([523, 659, 784, 1047, 1319, 1568], 0.06, 0.25), 0.4 * shimmer(1.0, 400, 1600, rng)),
        "ITMBK": lambda: shimmer(0.7, 600, 1800, rng),
        "TELEPT": lambda: mix(shimmer(1.0, 150, 2400, rng), 0.5 * whoosh(1.0, rng, 200, 6000, q=2)),
        "OOF": lambda: mix(thud(0.25, 85), 0.3 * voice(120, 0.2, rng, (1, 0.7))),
        "NOWAY": lambda: osc("square", 110, samples(0.3), duty=0.4) * adsr(samples(0.3), 0.005, 0.05, 0.6, 0.05) * 0.6,
        "SLOP": lambda: bitcrush(svf(noise(samples(0.5), rng), glide(3000, 150, 0.5), q=2), 5, 8) * env_exp(samples(0.5), 0.15),
        "RADIO": lambda: arp([1760, 1760], 0.08, 0.04, kind="sine", echo=False),
        "TINK": lambda: arp([2093], 0.05, 0.1, kind="sine"),
        # player
        "PLPAIN": lambda: voice(210, 0.35, rng, (1.2, 1.5, 0.9), formants=(700, 1700)),
        "PLDETH": lambda: reverb(voice(200, 1.0, rng, (1.3, 1.0, 0.5), formants=(700, 1700)), 1.2, 0.3, rng=rng),
        "PDIEHI": lambda: reverb(voice(260, 0.9, rng, (1.6, 1.2, 0.6), formants=(800, 2000)), 1.2, 0.3, rng=rng),
        # attacks
        "SKLATK": lambda: mix(zap(1600, 500, 0.5, kind="saw", curve=1.4, q=4), 0.4 * voice(420, 0.5, rng, (1, 1.4))),
        "SGTATK": lambda: blast(0.25, rng, tone=90, thump=0.8),
        "CLAW": lambda: whoosh(0.3, rng, 4500, 900, q=2, shape=env_exp(samples(0.3), 0.08)),
        "SKESWG": lambda: whoosh(0.35, rng, 800, 3500, q=2),
        "SKEPCH": lambda: mix(thud(0.3, 75), 0.5 * blast(0.15, rng, thump=0)),
        "SKEATK": lambda: mix(zap(300, 1500, 0.45, curve=1.0, q=3), 0.5 * whoosh(0.45, rng, 500, 3000)),
        "MANATK": lambda: mix(blast(0.6, rng, tone=50), 0.6 * zap(500, 80, 0.5, kind="square")),
        "VILATK": lambda: explosion(1.4, rng, big=1.4),
        "FLAME": lambda: bitcrush(svf(noise(samples(0.6), rng), 1800, q=1.5, mode="bp"), 5, 4) * adsr(samples(0.6), 0.05, 0.1, 0.7, 0.2) * 2,
        "FLAMST": lambda: mix(whoosh(0.5, rng, 400, 3000, q=1.5), 0.3 * shimmer(0.5, 300, 900, rng)),
        "BSPWLK": lambda: mix(clank(0.25, rng, 180), 0.5 * thud(0.2, 60)),
        "METAL": lambda: mix(clank(0.5, rng, 140), 0.6 * thud(0.4, 45)),
        "HOOF": lambda: mix(thud(0.3, 50), 0.3 * clank(0.25, rng, 90)),
        "BOSPIT": lambda: mix(whoosh(0.8, rng, 200, 1500, q=2), 0.5 * zap(150, 600, 0.8, curve=1.0)),
        "BOSCUB": lambda: shimmer(1.0, 800, 200, rng),
    }
    return r.get(s)


def _bfg(rng):
    charge = shimmer(0.75, 150, 1800, rng)[: samples(0.75)]
    burst = mix(fm_laser(900, 120, 0.6, index=(9, 1), ratio=2.01), 0.6 * explosion(0.6, rng, 0.6))
    return np.concatenate([charge * 0.8, burst])


def make_sound(name):
    rng = _rng(name)
    fn = R(name)
    if fn is not None:
        x = fn()
    elif kind_of(name[2:]) or monster_key(name[2:]):
        x = monster_voice(name[2:], rng)
    else:  # unknown: short neutral blip so nothing stays vanilla
        x = arp([660 * rng.uniform(0.8, 1.3), 990 * rng.uniform(0.8, 1.3)], 0.06, 0.08)
    x = fft_filter(x, lo=35)  # remove DC / sub rumble below audibility
    x = trim_silence(normalize(x, 0.9), 2e-3)
    return fade_tail(normalize(x, 0.89))


SFX_OGG_QUALITY = "4"  # libvorbis -q:a; short effects, so keep it clean


def write_sound(name, base):
    """Write `base`.ogg (via ffmpeg, about 6x smaller than WAV) or `base`.wav without it."""
    import shutil
    import subprocess
    import tempfile
    os.makedirs(os.path.dirname(base), exist_ok=True)
    audio = make_sound(name)
    ff = shutil.which("ffmpeg")
    if not ff:
        write_wav(base + ".wav", audio, SR)
        return base + ".wav"
    fd, wav = tempfile.mkstemp(suffix=".wav")
    os.close(fd)
    try:
        write_wav(wav, audio, SR)
        r = subprocess.run([ff, "-y", "-loglevel", "error", "-i", wav, "-c:a", "libvorbis",
                            "-q:a", SFX_OGG_QUALITY, base + ".ogg"], capture_output=True, text=True)
        if r.returncode != 0:
            raise RuntimeError(r.stderr[:300])
    finally:
        os.remove(wav)
    return base + ".ogg"
