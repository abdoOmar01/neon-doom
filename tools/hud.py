"""Neon status bar, drawn from scratch (not traced) so it stays clean and readable.

The layout is the original Doom status bar's: boxes for ammo, health, arms, face,
armor, keys and the ammo table. Positions below were measured from the bevel
edges and label pixels of the original STBAR (320-wide layout; the 2024 re-release
centres it in a 426-wide bar with 53 px decorative wings on each side).
The original labels are copied pixel-for-pixel and recoloured, so they stay
legible and in place.
"""
import numpy as np

from neonify import BASE_DARK, blur, luma

S = 4  # drawing scale; GZDoom scales hires/ images back to the lump's size

CYAN = np.array([0.0, 1.0, 0.94])
MAGENTA = np.array([1.0, 0.16, 0.80])
PURPLE = np.array([0.67, 0.30, 1.00])
SUN_TOP = np.array([1.0, 0.92, 0.30])
SUN_BOTTOM = np.array([1.0, 0.20, 0.55])

# (name, x0, x1, colour) in 320-layout coordinates (add the wing offset for wide bars)
PANELS = [
    ("ammo", 0, 46, CYAN),
    ("health", 48, 104, MAGENTA),
    ("arms", 106, 141, CYAN),
    ("face", 142, 177, MAGENTA),
    ("armor", 178, 235, CYAN),
    ("keys", 237, 247, MAGENTA),
    ("table", 249, 320, CYAN),
]
# where the original bar has painted text: (x0, x1, y0, y1) in 320-layout coords
# The letters are embossed: rows of brightness 131-182 over a dark shadow row.
LABEL_BOXES = [
    (6, 40, 22, 29),     # AMMO
    (53, 97, 22, 29),    # HEALTH
    (108, 140, 22, 29),  # FRAG (shown in deathmatch; STARMS covers it in single player)
    (186, 226, 22, 29),  # ARMOR
    (251, 300, 2, 30),   # ammo table: BULL/SHEL/RCKT/CELL and the "/" separators
]
LABEL_LUMA = 125 / 255


def _canvas(w, h):
    """Dark glass: indigo with a faint vertical gradient and a soft top highlight."""
    t = np.linspace(0, 1, h * S)[:, None, None]
    top = BASE_DARK * 2.2
    bottom = BASE_DARK * 0.8
    img = top * (1 - t) + bottom * t
    return np.broadcast_to(img, (h * S, w * S, 3)).copy()


def _rect_mask(shape, x0, y0, x1, y1, thick):
    """Outline of a rectangle (pixel coords, inclusive-exclusive), `thick` px wide."""
    m = np.zeros(shape, dtype=bool)
    m[y0:y1, x0:x0 + thick] = True
    m[y0:y1, x1 - thick:x1] = True
    m[y0:y0 + thick, x0:x1] = True
    m[y1 - thick:y1, x0:x1] = True
    return m


def _add_glow(img, mask, color, core=0.55, glow=0.7, sigma=3.0):
    g = blur(mask.astype(float), sigma)
    img += color * (g * glow)[..., None]
    line = color * (1 - core) + core
    img[mask] = line
    return img


def _labels(orig, boxes, offset):
    """Bright label pixels of the original art inside the given boxes, upscaled."""
    lum = luma(orig[..., :3].astype(float) / 255)
    a = orig[..., 3] > 127
    m = np.zeros(lum.shape, dtype=bool)
    for x0, x1, y0, y1 in boxes:
        x0, x1 = max(0, x0 + offset), min(lum.shape[1], x1 + offset)
        m[y0:y1, x0:x1] = (lum[y0:y1, x0:x1] > LABEL_LUMA) & a[y0:y1, x0:x1]
    # drop stray bright stone pixels: keep pixels with at least one bright neighbour
    p = np.pad(m, 1)
    n = sum(np.roll(np.roll(p, dy, 0), dx, 1) for dy in (-1, 0, 1) for dx in (-1, 0, 1)
            if dy or dx)[1:-1, 1:-1]
    m &= n >= 1
    return np.repeat(np.repeat(m, S, 0), S, 1)


def _draw_labels(img, mask, color):
    g = blur(mask.astype(float), 2.5)
    img += color * (g * 0.9)[..., None]
    img[mask] = np.array([1.0, 1.0, 1.0]) * 0.82 + color * 0.18
    return img


def _sun(img, x0, x1, h):
    """Half sun with horizontal cut stripes, rising from the bottom of a wing."""
    H, _ = img.shape[:2]
    cx = (x0 + x1) / 2 * S
    cy = (h - 1) * S
    r = min((x1 - x0) * 0.36, h * 0.72) * S
    yy, xx = np.mgrid[0:H, x0 * S:x1 * S].astype(float)
    d = np.hypot(xx - cx, yy - cy)
    disc = d < r
    rel = np.clip((yy - (cy - r)) / r, 0, 1)            # 0 at the top of the sun, 1 at its centre line
    stripe = (rel > 0.42) & (((cy - yy) % (S * 4)) < (rel - 0.42) * S * 6)
    disc &= ~stripe
    col = SUN_TOP * (1 - rel[..., None]) + SUN_BOTTOM * rel[..., None]
    halo = np.clip(1.25 - d / (r * 1.6), 0, 1) ** 2
    region = img[:, x0 * S:x1 * S]
    region += SUN_BOTTOM * (halo * 0.35)[..., None]
    region[disc] = col[disc]
    return img


def _finish(img):
    out = np.empty(img.shape[:2] + (4,), dtype=np.uint8)
    out[..., :3] = np.clip(img * 255 + 0.5, 0, 255)
    out[..., 3] = 255
    return out


def _bar_base(w, h):
    """Background, panel frames, wings and horizon line (no labels), at S x."""
    off = max(0, (w - 320) // 2)
    img = _canvas(w, h)
    t = 3  # frame thickness in output pixels
    for _, x0, x1, color in PANELS:
        m = _rect_mask(img.shape[:2], (x0 + off) * S + 2, 2 * S, (x1 + off) * S - 2, h * S - S, t)
        img = _add_glow(img, m, color)
    if off >= 20:  # decorative wings on widescreen bars
        for x0, x1 in ((0, off - 3), (w - off + 1, w)):
            img = _sun(img, x0 + 2, x1 - 2, h)
            m = _rect_mask(img.shape[:2], x0 * S + 2, 2 * S, x1 * S - 2, h * S - S, t)
            img = _add_glow(img, m, PURPLE)
    top = np.zeros(img.shape[:2], dtype=bool)
    top[0:t, :] = True
    return _add_glow(img, top, MAGENTA, core=0.4, glow=0.9, sigma=4.0)


LABEL_COLORS = [CYAN, MAGENTA, CYAN, CYAN, CYAN]  # same order as LABEL_BOXES
ARMS_X = 104  # STARMS is drawn here (Doom's ST_ARMSBGX), in 320-layout coords


def make_stbar(orig):
    """orig: RGBA of the IWAD's STBAR (426x32 or 320x32). Returns RGBA at S x size."""
    h, w = orig.shape[:2]
    off = max(0, (w - 320) // 2)
    img = _bar_base(w, h)
    for box, color in zip(LABEL_BOXES, LABEL_COLORS):
        img = _draw_labels(img, _labels(orig, [box], off), color)
    return _finish(np.clip(img, 0, 1))


def make_starms(orig):
    """STARMS (40x32), drawn over the bar's FRAG box in single player: the same
    slice of the drawn bar, with the original's ARMS label instead of FRAG."""
    h, w = orig.shape[:2]
    img = _bar_base(320, h)[:, ARMS_X * S:(ARMS_X + w) * S].copy()
    img = _draw_labels(img, _labels(orig, [(4, w - 3, 22, 29)], 0), CYAN)
    return _finish(np.clip(img, 0, 1))


def textures_lump(w, h, patch):
    """TEXTURES entry for STBAR: the S x image shown at w x h, centred on the 320 layout."""
    off = max(0, (w - 320) // 2)
    return (f'Graphic "STBAR", {w * S}, {h * S}\n{{\n\tXScale {S}.0\n\tYScale {S}.0\n'
            f'\tOffset {off * S}, 0\n\tPatch "{patch}", 0, 0\n}}\n')
