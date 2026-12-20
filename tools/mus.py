"""Parser for Doom's MUS music format -> list of notes with timing and instrument.

MUS is a compact MIDI variant: 16 channels (15 = percussion), 140 ticks per second,
controller 0 = instrument (General MIDI program) change.
"""
import struct
from dataclasses import dataclass, field

TICK_RATE = 140.0
PERCUSSION = 15


@dataclass
class Note:
    start: float        # seconds
    end: float          # seconds
    channel: int
    program: int        # General MIDI program (0-127); for percussion, the GM drum note
    pitch: int          # MIDI note number
    velocity: float     # 0..1, note velocity x channel volume
    pan: float          # -1 (left) .. 1 (right)
    bends: list = field(default_factory=list)  # [(time, semitones)] during the note


@dataclass
class Song:
    notes: list
    length: float       # seconds


def _read_delay(data, pos):
    value = 0
    while True:
        b = data[pos]
        pos += 1
        value = value * 128 + (b & 0x7F)
        if not b & 0x80:
            return value, pos


def parse(data):
    if data[:4] != b"MUS\x1a":
        raise ValueError("not a MUS lump")
    score_len, score_start = struct.unpack_from("<HH", data, 4)
    end_pos = min(len(data), score_start + score_len)

    program = [0] * 16
    volume = [100] * 16          # channel volume (controller 3)
    expression = [127] * 16      # controller 5
    pan = [64] * 16              # controller 4
    last_vel = [100] * 16        # MUS remembers the last note volume per channel
    bend = [0.0] * 16            # semitones
    active = {}                  # (channel, pitch) -> Note
    notes = []

    tick = 0
    pos = score_start
    while pos < end_pos:
        desc = data[pos]
        pos += 1
        ch = desc & 0x0F
        etype = (desc >> 4) & 0x07
        t = tick / TICK_RATE

        if etype == 0:  # release note
            pitch = data[pos] & 0x7F
            pos += 1
            n = active.pop((ch, pitch), None)
            if n:
                n.end = t
        elif etype == 1:  # play note
            b = data[pos]
            pos += 1
            pitch = b & 0x7F
            if b & 0x80:
                last_vel[ch] = data[pos] & 0x7F
                pos += 1
            old = active.pop((ch, pitch), None)
            if old:
                old.end = t
            vel = (last_vel[ch] / 127.0) * (volume[ch] / 127.0) * (expression[ch] / 127.0)
            n = Note(t, t, ch, pitch if ch == PERCUSSION else program[ch], pitch, vel,
                     (pan[ch] - 64) / 64.0, [(t, bend[ch])])
            active[(ch, pitch)] = n
            notes.append(n)
        elif etype == 2:  # pitch bend: 0..255, 128 = centre, +-2 semitones
            v = data[pos]
            pos += 1
            bend[ch] = (v - 128) / 128.0 * 2.0
            for (c, _), n in active.items():
                if c == ch:
                    n.bends.append((t, bend[ch]))
        elif etype == 3:  # system event (all notes off etc.)
            ctrl = data[pos]
            pos += 1
            if ctrl in (10, 11):  # all sounds off / all notes off
                for key in [k for k in active if k[0] == ch]:
                    active.pop(key).end = t
        elif etype == 4:  # controller
            ctrl, val = data[pos], data[pos + 1]
            pos += 2
            if ctrl == 0:
                program[ch] = val & 0x7F
            elif ctrl == 3:
                volume[ch] = val & 0x7F
            elif ctrl == 4:
                pan[ch] = val & 0x7F
            elif ctrl == 5:
                expression[ch] = val & 0x7F
        elif etype == 5:  # end of measure
            pass
        elif etype == 6:  # score end
            break
        else:
            raise ValueError(f"bad MUS event type {etype} at {pos - 1}")

        if desc & 0x80:
            delay, pos = _read_delay(data, pos)
            tick += delay

    length = tick / TICK_RATE
    for n in active.values():
        n.end = length
    for n in notes:
        if n.end <= n.start:
            n.end = n.start + 0.05
    return Song(notes, length)
