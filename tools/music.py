"""Procedural synthwave tracks: gated-reverb drums, driving bass, arps, pads, lead.

Each track is a seamless loop (reverb/delay tails wrap around to the start).
Output: OGG via ffmpeg when available, otherwise WAV.
"""
import os
import shutil
import subprocess
import tempfile

import numpy as np

from synth import (adsr, drive, env_exp, fft_convolve, fft_filter, noise, osc, reverb_ir,
                   samples, supersaw, write_wav)

SR = 32000
MINOR = [0, 2, 3, 5, 7, 8, 10]

TRACKS = [
    # name, bpm, root midi, progression (scale degrees), seed, energy (0..1)
    dict(name="NEON1", bpm=110, root=45, prog=[0, 5, 2, 6], seed=11, energy=1.0),   # A minor drive
    dict(name="NEON2", bpm=100, root=42, prog=[0, 3, 5, 4], seed=22, energy=0.8),   # F# minor
    dict(name="NEON3", bpm=118, root=40, prog=[0, 6, 5, 6], seed=33, energy=1.0),   # E minor, fast
    dict(name="NEON4", bpm=104, root=38, prog=[5, 6, 0, 0], seed=44, energy=0.9),   # D minor
    dict(name="NEON5", bpm=112, root=37, prog=[0, 2, 5, 6], seed=55, energy=1.0),   # C# minor
    dict(name="NEON6", bpm=92, root=43, prog=[0, 5, 3, 6], seed=66, energy=0.35),   # G minor, calm
]
CALM_TRACK = "NEON6"  # used for intermission / text screens
TITLE_TRACK = "NEON1"

# bars per section; (pads, arp, drums, bass, lead)
SECTIONS = [
    (4, dict(pads=1, arp=1, drums=0, bass=0, lead=0)),
    (8, dict(pads=1, arp=1, drums=1, bass=1, lead=0)),
    (8, dict(pads=1, arp=1, drums=1, bass=1, lead=1)),
    (4, dict(pads=1, arp=1, drums=0.5, bass=0, lead=0)),
    (8, dict(pads=1, arp=1, drums=1, bass=1, lead=2)),
]


def mtof(m):
    return 440.0 * 2 ** ((m - 69) / 12)


def chord(root, degree, size=3):
    out = []
    for k in range(size):
        d = degree + 2 * k
        out.append(root + MINOR[d % 7] + 12 * (d // 7))
    return out


def scale_note(root, degree):
    return root + MINOR[degree % 7] + 12 * (degree // 7)


class Track:
    def __init__(self, spec):
        self.s = spec
        self.rng = np.random.default_rng(spec["seed"])
        self.step = 60.0 / spec["bpm"] / 4  # 16th note in seconds
        self.bars = sum(b for b, _ in SECTIONS)
        self.length = samples(self.bars * 16 * self.step, SR)
        self.tail = samples(4.0, SR)
        n = self.length + self.tail
        self.stems = {k: np.zeros((n, 2)) for k in ("drums", "bass", "arp", "pads", "lead", "send")}
        self.kicks = []
        self.cache = {}

    def at(self, bar, step16):
        return samples((bar * 16 + step16) * self.step, SR)

    def place(self, stem, x, pos, pan=0.0, gain=1.0):
        buf = self.stems[stem]
        if x.ndim == 1:
            l, r = np.cos((pan + 1) * np.pi / 4), np.sin((pan + 1) * np.pi / 4)
            x = np.stack([x * l * 1.414, x * r * 1.414], 1)
        end = min(pos + len(x), len(buf))
        if end > pos:
            buf[pos:end] += x[: end - pos] * gain

    # -------------------------------------------------------------- instruments
    def kick(self):
        if "kick" not in self.cache:
            d = 0.35
            n = samples(d, SR)
            f = 45 + 110 * np.exp(-np.arange(n) / SR / 0.035)
            x = osc("sine", f, n, sr=SR) * env_exp(n, 0.16, SR, attack=0.001)
            click = noise(n, self.rng) * env_exp(n, 0.003, SR)
            self.cache["kick"] = drive(x * 1.2 + click * 0.3, 1.8)
        return self.cache["kick"]

    def snare(self):
        if "snare" not in self.cache:
            d = 0.25
            n = samples(d, SR)
            body = osc("tri", 190 * (1 + 0.6 * np.exp(-np.arange(n) / SR / 0.01)), n, sr=SR) * env_exp(n, 0.06, SR)
            nz = fft_filter(noise(n, self.rng), lo=900, hi=9000, sr=SR) * env_exp(n, 0.09, SR)
            dry = body * 0.7 + nz
            # the gated reverb: big room, chopped at ~280 ms
            irl, irr = reverb_ir(1.6, SR, self.rng, bright=7000, stereo=True)
            wl, wr = fft_convolve(dry, irl), fft_convolve(dry, irr)
            g = samples(0.28, SR)
            gate = np.ones(len(wl))
            gate[g:g + samples(0.03, SR)] = np.linspace(1, 0, samples(0.03, SR))
            gate[g + samples(0.03, SR):] = 0
            wet = np.stack([wl * gate, wr * gate], 1)[: g + samples(0.03, SR)] * 1.1
            out = wet.copy()
            out[:n] += dry[:, None]
            self.cache["snare"] = out
        return self.cache["snare"]

    def hat(self, open_=False):
        key = "ohat" if open_ else "hat"
        if key not in self.cache:
            d = 0.25 if open_ else 0.06
            n = samples(d, SR)
            x = fft_filter(noise(n, self.rng), lo=7000, sr=SR)
            self.cache[key] = x * env_exp(n, 0.08 if open_ else 0.015, SR, attack=0.0005)
        return self.cache[key]

    def bass_note(self, m, dur):
        key = ("bass", m, round(dur, 4))
        if key not in self.cache:
            n = samples(dur, SR)
            f = mtof(m)
            x = osc("saw", f, n, sr=SR) + 0.8 * osc("square", f / 2, n, sr=SR, duty=0.5)
            bright = fft_filter(x, hi=1400, sr=SR)
            dark = fft_filter(x, hi=350, sr=SR)
            e = env_exp(n, dur * 0.5, SR, attack=0.002)
            y = dark + (bright - dark) * e  # quick "filter envelope"
            self.cache[key] = drive(y * 0.9, 1.5) * adsr(n, 0.003, 0.05, 0.85, 0.02, SR)
        return self.cache[key]

    def pluck(self, m, dur):
        key = ("pluck", m, round(dur, 4))
        if key not in self.cache:
            n = samples(dur, SR)
            f = mtof(m)
            x = osc("square", f, n, sr=SR, duty=0.3) * 0.6 + osc("saw", f * 1.003, n, sr=SR) * 0.5
            x = fft_filter(x, hi=3500, sr=SR)
            self.cache[key] = x * env_exp(n, 0.09, SR, attack=0.002)
        return self.cache[key]

    def pad_chord(self, notes, dur):
        key = ("pad", tuple(notes), round(dur, 4))
        if key not in self.cache:
            n = samples(dur, SR)
            out = []
            for side in range(2):
                x = np.zeros(n)
                for m in notes:
                    x += supersaw(np.full(n, mtof(m)), n, voices=5, detune=0.014,
                                  rng=np.random.default_rng(m * 7 + side), sr=SR)
                x = fft_filter(x, hi=1800, sr=SR) / len(notes)
                out.append(x * adsr(n, dur * 0.25, dur * 0.2, 0.8, dur * 0.3, SR))
            self.cache[key] = np.stack(out, 1)
        return self.cache[key]

    def lead_note(self, m, dur):
        key = ("lead", m, round(dur, 4))
        if key not in self.cache:
            n = samples(dur, SR)
            t = np.arange(n) / SR
            vib = 1 + 0.008 * np.sin(2 * np.pi * 5.5 * t) * np.clip(t / 0.25, 0, 1)
            f = mtof(m) * vib
            x = osc("saw", f, n, sr=SR) * 0.6 + osc("square", f * 1.004, n, sr=SR, duty=0.45) * 0.4
            x = fft_filter(x, hi=4200, sr=SR)
            self.cache[key] = x * adsr(n, 0.01, 0.1, 0.75, min(0.12, dur * 0.4), SR)
        return self.cache[key]

    # -------------------------------------------------------------- arrangement
    def compose(self):
        s, rng = self.s, self.rng
        root = s["root"]
        energy = s["energy"]
        melody_cache = {}
        bar = 0
        for bars, parts in SECTIONS:
            for b in range(bars):
                deg = s["prog"][(bar + b) % len(s["prog"])]
                tones = chord(root + 12, deg)
                cbar = bar + b
                # pads: one chord per bar (+ 7th for colour)
                if parts["pads"]:
                    self.place("pads", self.pad_chord(chord(root + 12, deg, 4), 16 * self.step * 1.05),
                               self.at(cbar, 0), gain=0.55)
                # arp: 16ths up two octaves through the chord
                if parts["arp"]:
                    seq = tones + [t + 12 for t in tones]
                    for i in range(16):
                        m = seq[[0, 1, 2, 3, 4, 5, 4, 3][i % 8]]
                        self.place("arp", self.pluck(m + 12, self.step * 1.6), self.at(cbar, i),
                                   pan=-0.35 if i % 2 else 0.35, gain=0.32)
                # drums
                dr = parts["drums"] * (1 if energy > 0.5 else 0.5)
                if dr:
                    for q in range(4):
                        if dr >= 1 or q == 0:
                            self.place("drums", self.kick(), self.at(cbar, q * 4), gain=0.9)
                            self.kicks.append(self.at(cbar, q * 4))
                    if dr >= 1:
                        for q in (1, 3):
                            self.place("drums", self.snare(), self.at(cbar, q * 4), gain=0.55)
                    for i in range(16):
                        if i % 2 == 0 or (energy > 0.8 and dr >= 1):
                            open_ = (i % 4 == 2) and dr >= 1
                            self.place("drums", self.hat(open_), self.at(cbar, i),
                                       pan=0.25, gain=0.16 if i % 4 == 2 else 0.1)
                # bass: driving 8ths with octave pops
                if parts["bass"]:
                    r = root + MINOR[deg % 7] - (12 if MINOR[deg % 7] > 6 else 0)
                    for i in range(8):
                        m = r + (12 if i in (3, 7) else 0)
                        self.place("bass", self.bass_note(m, self.step * 1.9), self.at(cbar, i * 2), gain=0.5)
                # lead: phrase per 2 bars, reused on repeat for a hook
                if parts["lead"]:
                    key = (cbar % 8) // 2, parts["lead"]
                    if key not in melody_cache:
                        melody_cache[key] = self.phrase(deg, variation=parts["lead"])
                    for st, d16, m in melody_cache[key]:
                        if (cbar % 2) * 16 <= st < (cbar % 2 + 1) * 16:
                            self.place("lead", self.lead_note(m + 12, d16 * self.step),
                                       self.at(cbar, st - (cbar % 2) * 16), gain=0.33)
            bar += bars

    def phrase(self, deg, variation=1):
        """Two-bar melody: list of (start16, len16, midi). Chord tones on strong beats."""
        rng = self.rng
        root = self.s["root"] + 12
        rhythms = [
            [(0, 4), (4, 2), (6, 2), (8, 6), (14, 2), (16, 4), (20, 4), (24, 8)],
            [(0, 3), (3, 3), (6, 2), (8, 8), (16, 3), (19, 3), (22, 2), (24, 8)],
            [(0, 2), (2, 2), (4, 4), (8, 4), (12, 4), (16, 6), (22, 2), (24, 8)],
        ]
        rh = rhythms[rng.integers(len(rhythms))]
        cur = deg + 7 + int(rng.integers(0, 3)) * 2
        out = []
        for i, (st, ln) in enumerate(rh):
            strong = st % 8 == 0
            if strong:
                options = [deg + 7, deg + 9, deg + 11, deg + 14]
                cur = min(options, key=lambda d: abs(d - cur) + rng.random() * 2)
            else:
                cur += int(rng.choice([-2, -1, 1, 2, 0]))
            cur = int(np.clip(cur, 5, 16))
            m = scale_note(root, cur) + (12 if variation == 2 and i % 4 == 3 else 0)
            out.append((st, ln, m))
        return out

    # -------------------------------------------------------------- mixdown
    def render(self):
        self.compose()
        n = len(self.stems["drums"])
        # sidechain pump from the kicks
        pump = np.ones(n)
        k = np.arange(samples(0.3, SR))
        shape = 1 - 0.55 * np.exp(-k / SR / 0.09)
        for p in self.kicks:
            end = min(p + len(shape), n)
            pump[p:end] = np.minimum(pump[p:end], shape[: end - p])
        pump = pump[:, None]

        st = self.stems
        # stereo ping-pong delay on the arp (dotted 8th)
        d = samples(self.step * 3, SR)
        arp = st["arp"].copy()
        echo = np.zeros_like(arp)
        g = 0.45
        src = arp.mean(1)
        for i in range(1, 6):
            sh = d * i
            if sh >= n:
                break
            echo[sh:, i % 2] += src[: n - sh] * (g ** i)
        arp = arp + echo

        # shared reverb send
        send = st["lead"] * 0.6 + arp * 0.35 + st["pads"] * 0.2
        irl, irr = reverb_ir(2.8, SR, np.random.default_rng(5), bright=5000, stereo=True)
        rev = np.stack([fft_convolve(send[:, 0], irl)[:n], fft_convolve(send[:, 1], irr)[:n]], 1)

        mix = (st["drums"] + st["bass"] * pump + arp * (0.6 + 0.4 * pump) +
               st["pads"] * pump + st["lead"] + rev * 0.45)
        # wrap the tail into the start so the loop is seamless
        L = self.length
        mix[: n - L] += mix[L:]
        mix = mix[:L]
        mix = np.stack([fft_filter(mix[:, c], lo=25, sr=SR) for c in range(2)], 1)
        mix = np.tanh(mix / max(np.percentile(np.abs(mix), 99.9), 1e-6) * 0.9)
        return mix * 0.92


def encode(wav_path, out_base):
    ff = shutil.which("ffmpeg")
    if ff:
        ogg = out_base + ".ogg"
        r = subprocess.run([ff, "-y", "-loglevel", "error", "-i", wav_path, "-c:a", "libvorbis",
                            "-q:a", "5", ogg], capture_output=True, text=True)
        if r.returncode == 0:
            return ogg
        print("  ffmpeg failed, keeping WAV:", r.stderr.strip()[:200])
    dst = out_base + ".wav"
    shutil.copyfile(wav_path, dst)
    return dst


def build_all(out_dir, d_lumps, sndinfo_path, only=None):
    os.makedirs(out_dir, exist_ok=True)
    tmp = tempfile.mkdtemp(prefix="neonmusic_")
    try:
        for spec in TRACKS:
            if only and spec["name"] not in only:
                continue
            audio = Track(spec).render()
            wav = os.path.join(tmp, spec["name"] + ".wav")
            write_wav(wav, audio, SR)
            out = encode(wav, os.path.join(out_dir, spec["name"]))
            secs = len(audio) / SR
            print(f"  music: {os.path.basename(out)}  {secs:.0f}s  {os.path.getsize(out) / 1e6:.1f} MB")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    # alias every original music lump to a neon track
    names = [t["name"] for t in TRACKS if t["name"] != CALM_TRACK]
    lines = ["// generated: map every original music lump to a neon track"]
    i = 0
    for lump in d_lumps:
        if lump in ("D_DM2INT", "D_READ_M", "D_INTER", "D_VICTOR"):
            target = CALM_TRACK
        elif lump in ("D_DM2TTL", "D_INTRO", "D_INTROA"):
            target = TITLE_TRACK
        else:
            target = names[i % len(names)]
            i += 1
        lines.append(f"$musicalias {lump} {target}")
    with open(sndinfo_path, "w", encoding="ascii") as f:
        f.write("\n".join(lines) + "\n")
