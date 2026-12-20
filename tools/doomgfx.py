"""Decoders for Doom graphics formats: palette, pictures (patches), flats, composite textures."""
import struct

import numpy as np


def palette(wad):
    raw = wad.get("PLAYPAL")
    return np.frombuffer(raw[:768], dtype=np.uint8).reshape(256, 3).copy()


def is_picture(data):
    """Heuristic check that a lump is in Doom picture format."""
    if len(data) < 8:
        return False
    w, h, _, _ = struct.unpack_from("<hhhh", data, 0)
    if not (0 < w <= 4096 and 0 < h <= 4096) or len(data) < 8 + 4 * w:
        return False
    cols = struct.unpack_from(f"<{w}I", data, 8)
    return all(8 + 4 * w <= c < len(data) for c in cols)


def decode_picture(data, pal):
    """Doom picture -> (RGBA uint8 array HxWx4, left_offset, top_offset)."""
    w, h, left, top = struct.unpack_from("<hhhh", data, 0)
    cols = struct.unpack_from(f"<{w}I", data, 8)
    idx = np.zeros((h, w), dtype=np.uint8)
    alpha = np.zeros((h, w), dtype=np.uint8)
    n = len(data)
    for x, off in enumerate(cols):
        pos, prev_top = off, -1
        while pos < n:
            topdelta = data[pos]
            if topdelta == 0xFF:
                break
            # "Tall patch" convention: a topdelta <= previous one is relative.
            row = prev_top + topdelta if topdelta <= prev_top else topdelta
            prev_top = row
            length = data[pos + 1]
            pix = data[pos + 3:pos + 3 + length]
            y0, y1 = row, min(row + len(pix), h)
            if y1 > y0:
                idx[y0:y1, x] = np.frombuffer(pix[:y1 - y0], dtype=np.uint8)
                alpha[y0:y1, x] = 255
            pos += length + 4
    rgba = np.zeros((h, w, 4), dtype=np.uint8)
    rgba[..., :3] = pal[idx]
    rgba[..., 3] = alpha
    return rgba, left, top


def decode_flat(data, pal):
    side = int(round(len(data) ** 0.5))
    if side * side != len(data):
        # Doom flats are 4096 bytes; tolerate trailing junk.
        side = 64
        data = data[:4096]
    idx = np.frombuffer(data, dtype=np.uint8).reshape(side, side)
    rgba = np.empty((side, side, 4), dtype=np.uint8)
    rgba[..., :3] = pal[idx]
    rgba[..., 3] = 255
    return rgba


def pnames(wad):
    raw = wad.get("PNAMES")
    (count,) = struct.unpack_from("<i", raw, 0)
    return [raw[4 + 8 * i:12 + 8 * i].split(b"\0", 1)[0].decode("ascii", "replace").upper()
            for i in range(count)]


def texture_defs(wad):
    """Parse TEXTURE1/TEXTURE2 -> {name: (width, height, [(x, y, patchname), ...])}."""
    names = pnames(wad)
    defs = {}
    for lumpname in ("TEXTURE1", "TEXTURE2"):
        raw = wad.get(lumpname)
        if raw is None:
            continue
        (count,) = struct.unpack_from("<i", raw, 0)
        offsets = struct.unpack_from(f"<{count}i", raw, 4)
        for off in offsets:
            name = raw[off:off + 8].split(b"\0", 1)[0].decode("ascii", "replace").upper()
            _masked, w, h, _coldir, npatch = struct.unpack_from("<ihhih", raw, off + 8)
            patches = []
            for p in range(npatch):
                x, y, pi, _sd, _cm = struct.unpack_from("<hhhhh", raw, off + 22 + 10 * p)
                if 0 <= pi < len(names):
                    patches.append((x, y, names[pi]))
            defs[name] = (w, h, patches)
    return defs


class PatchCache:
    def __init__(self, wad, pal):
        self.wad, self.pal, self.cache = wad, pal, {}
        # Prefer lumps inside P_START/P_END, fall back to any lump of that name.
        self.patch_lumps = {l.name: l for l in wad.namespace("patches")}

    def get(self, name):
        if name not in self.cache:
            lump = self.patch_lumps.get(name)
            data = self.wad.read(lump) if lump else self.wad.get(name)
            self.cache[name] = decode_picture(data, self.pal)[0] if data and is_picture(data) else None
        return self.cache[name]


def composite_texture(tdef, patches):
    w, h, plist = tdef
    out = np.zeros((h, w, 4), dtype=np.uint8)
    for px, py, pname in plist:
        img = patches.get(pname)
        if img is None:
            continue
        ph, pw = img.shape[:2]
        x0, y0 = max(px, 0), max(py, 0)
        x1, y1 = min(px + pw, w), min(py + ph, h)
        if x1 <= x0 or y1 <= y0:
            continue
        src = img[y0 - py:y1 - py, x0 - px:x1 - px]
        m = src[..., 3] > 0
        region = out[y0:y1, x0:x1]
        region[m] = src[m]
    return out
