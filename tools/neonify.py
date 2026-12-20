"""Image filters that turn Doom art into neon art.

All functions take/return numpy arrays. RGBA inputs are uint8; outputs are
uint8 RGBA images plus an 8-bit brightmap (white = always fully lit in-game).
"""
import numpy as np

# ---------------------------------------------------------------- helpers


def _shift_stack(m, r):
    h, w = m.shape
    p = np.pad(m, r)
    for dy in range(-r, r + 1):
        for dx in range(-r, r + 1):
            yield p[r + dy:r + dy + h, r + dx:r + dx + w]


def dilate(m, r=1):
    out = np.zeros_like(m)
    for s in _shift_stack(m, r):
        out |= s
    return out


def erode(m, r=1):
    out = np.ones_like(m)
    for s in _shift_stack(m, r):
        out &= s
    return out


def blur(img, sigma, wrap=False):
    """Separable Gaussian blur of a 2-D float array."""
    if sigma <= 0:
        return img
    r = max(1, int(3 * sigma))
    k = np.exp(-0.5 * (np.arange(-r, r + 1) / sigma) ** 2)
    k /= k.sum()
    mode = "wrap" if wrap else "constant"
    out = img
    for axis in (0, 1):
        pad = [(0, 0), (0, 0)]
        pad[axis] = (r, r)
        p = np.pad(out, pad, mode=mode)
        acc = np.zeros_like(out)
        n = out.shape[axis]
        for i, kv in enumerate(k):
            sl = [slice(None), slice(None)]
            sl[axis] = slice(i, i + n)
            acc += kv * p[tuple(sl)]
        out = acc
    return out


def sobel(lum, wrap=False):
    p = np.pad(lum, 1, mode="wrap" if wrap else "edge")
    gx = (p[:-2, 2:] + 2 * p[1:-1, 2:] + p[2:, 2:]) - (p[:-2, :-2] + 2 * p[1:-1, :-2] + p[2:, :-2])
    gy = (p[2:, :-2] + 2 * p[2:, 1:-1] + p[2:, 2:]) - (p[:-2, :-2] + 2 * p[:-2, 1:-1] + p[:-2, 2:])
    return np.hypot(gx, gy) / 4.0


def luma(rgb):
    return rgb[..., 0] * 0.299 + rgb[..., 1] * 0.587 + rgb[..., 2] * 0.114


def color_field(h, w, top, bottom):
    t = np.linspace(0.0, 1.0, h)[:, None, None] if h > 1 else np.zeros((1, 1, 1))
    top, bottom = np.array(top), np.array(bottom)
    return np.broadcast_to(top * (1 - t) + bottom * t, (h, w, 3)).copy()


def _to_u8(rgb, alpha):
    out = np.empty(rgb.shape[:2] + (4,), dtype=np.uint8)
    out[..., :3] = np.clip(rgb * 255 + 0.5, 0, 255)
    out[..., 3] = np.clip(alpha * 255 + 0.5, 0, 255)
    return out


def _u8(gray):
    return np.clip(gray * 255 + 0.5, 0, 255).astype(np.uint8)


# ---------------------------------------------------------------- sprites


def neon_sprite(rgba, top, bottom, style="outline", pad=4, open_bottom=False):
    """Outline (silhouette) or energy (bright glow) treatment for a masked image.

    Returns (rgba_u8, brightmap_u8, pad). The canvas grows by `pad` on every
    side, so the caller must add `pad` to the left/top offsets.
    open_bottom: no rim along the image's bottom edge (HUD weapons are cut off
    by the screen edge there, so a glowing line would look wrong).
    """
    src = np.pad(rgba, ((pad, pad), (pad, pad), (0, 0))).astype(np.float64) / 255.0
    h, w = src.shape[:2]
    a = src[..., 3] > 0.5
    rgb = src[..., :3]
    lum = luma(rgb)
    col = color_field(h, w, top, bottom)

    inner = erode(a)
    if open_bottom:
        last = h - pad - 1  # last row of the original image
        inner[last - 1:] |= a[last - 1:] & erode(a | (np.arange(h) >= last)[:, None])[last - 1:]
        inner[last:] = a[last:]
    core = a & ~inner
    outer = dilate(a) & ~a if pad else np.zeros_like(a)
    if open_bottom:
        outer[h - pad:] = False

    if style == "energy":
        # Bright, colour-graded fill with white-hot highlights.
        level = np.clip(0.25 + lum * 1.5, 0, 1.6)
        fill = col * level[..., None]
        hot = np.clip(lum * 1.4 - 0.6, 0, 1)[..., None]
        fill = fill * (1 - hot) + hot
        out = np.where(a[..., None], fill, 0.0)
        glow = blur(a.astype(float) * (0.4 + lum), 2.0)
        bright = np.where(a, 1.0, 0.0)
    else:
        mag = sobel(lum)
        if inner.any():
            thr = max(0.10, float(np.percentile(mag[inner], 78)))
        else:
            thr = 1.0
        detail = (mag > thr) & inner
        fill = col * (0.07 + 0.20 * lum)[..., None]
        out = np.where(a[..., None], fill, 0.0)
        out = np.where(detail[..., None], col * 0.70 + 0.05, out)
        out = np.where(core[..., None], col * 0.45 + 0.55, out)  # white-hot rim
        out = np.where(outer[..., None], col, out)
        glow = blur((core | outer).astype(float) + detail * 0.4, 2.0)
        bright = np.where(core | outer, 1.0, np.where(detail, 0.85, 0.0))

    solid = a | outer
    # glow: additive tint inside, translucent halo outside
    out = out + col * (glow * 0.25)[..., None] * solid[..., None]
    halo_a = np.clip(glow * 0.9, 0, 0.85)
    if open_bottom:
        halo_a[h - pad:] = 0
    alpha = np.where(solid, 1.0, halo_a)
    out = np.where(solid[..., None], out, col)
    bright = np.where(solid, bright, np.clip(glow * 1.2, 0, 1))
    return _to_u8(np.clip(out, 0, 1), alpha), _u8(bright), pad


def tint_graphic(rgba, top, bottom):
    """Recolour small glyphs (fonts, numbers) without changing their size."""
    src = rgba.astype(np.float64) / 255.0
    h, w = src.shape[:2]
    lum = luma(src[..., :3])
    lum = lum / max(lum[src[..., 3] > 0.5].max(initial=0.0), 1e-3)
    col = color_field(h, w, top, bottom)
    hot = np.clip(lum * 1.5 - 0.9, 0, 1)[..., None]
    rgb = col * (0.30 + 0.9 * lum)[..., None]
    rgb = rgb * (1 - hot) + hot
    return _to_u8(np.clip(rgb, 0, 1), src[..., 3])


def _exterior(passable):
    """Pixels reachable from the image border through `passable` pixels (4-connected)."""
    ext = np.zeros_like(passable)
    ext[0, :], ext[-1, :], ext[:, 0], ext[:, -1] = passable[0, :], passable[-1, :], passable[:, 0], passable[:, -1]
    while True:
        grown = ext.copy()
        grown[1:] |= ext[:-1]
        grown[:-1] |= ext[1:]
        grown[:, 1:] |= ext[:, :-1]
        grown[:, :-1] |= ext[:, 1:]
        grown &= passable
        if (grown == ext).all():
            return ext
        ext = grown


def neon_glyph(rgba, top, bottom, scale=4, mode="tube"):
    """Neon version of a small glyph (digit, font letter, key icon) at `scale`x, crisp edges.

    mode "tube": the stroke gets a saturated rim and a white-hot centre; the
    original dark outline stays as a dark border and any drop shadow stays dim.
    mode "ramp": recolour by brightness (dark -> deep colour -> white), keeping
    every pixel's detail; for tiny icons such as keys.
    The canvas is exactly scale x the original and nothing is drawn outside the
    original pixels, so spacing and alignment don't change (hires/ scales it back).
    """
    src = rgba.astype(np.float64) / 255.0
    a = src[..., 3] > 0.5
    lum = luma(src[..., :3])
    rel = lum / max(lum[a].max(), 1e-3) if a.any() else lum

    def up(x):
        return np.repeat(np.repeat(x, scale, 0), scale, 1)

    h, w = a.shape[0] * scale, a.shape[1] * scale
    col = color_field(h, w, top, bottom)
    relu = up(rel)

    if mode == "ramp":
        lo = np.clip(relu / 0.5, 0, 1)[..., None]
        hi = np.clip((relu - 0.5) / 0.5, 0, 1)[..., None]
        rgb = col * (0.15 + 0.85 * lo) * (1 - 0.7 * hi) + 0.7 * hi
        return _to_u8(np.clip(rgb, 0, 1), up(a.astype(float)))

    outline = a & (rel < 0.42)
    body = a & ~outline & ~_exterior(~outline)        # enclosed by the outline
    if body.sum() < 0.2 * max(a.sum(), 1):            # glyph has no outline: use bright pixels
        outline = np.zeros_like(a)
        body = a & (rel >= 0.3) if (a & (rel >= 0.3)).any() else a
    shadow = a & ~body & ~outline

    B, O, Sh = up(body), up(outline), up(shadow)
    depth = blur(B.astype(float), 0.7 * scale)
    peak = depth[B].max() if B.any() else 1.0
    core = np.clip((depth / max(peak, 1e-3) - 0.55) / 0.45, 0, 1)[..., None] * 0.7
    stroke = col * (0.9 + 0.1 * relu)[..., None]
    stroke = stroke * (1 - core) + core
    rgb = np.where(B[..., None], stroke, np.where(O[..., None], col * 0.12, col * 0.3))
    alpha = np.where(B | O, 1.0, np.where(Sh, 0.75, 0.0))
    return _to_u8(np.clip(rgb, 0, 1), alpha)


# ---------------------------------------------------------------- surfaces

BASE_DARK = np.array([0.035, 0.015, 0.085])


def _edges(lum, scale, levels=3, strong_pct=93, wrap=True):
    """Neon line masks: (strong structural edges, faint luminance contours, norm luma)."""
    sm = blur(lum, 0.8 * scale, wrap=wrap)
    lo, hi = np.percentile(sm, 3), np.percentile(sm, 97)
    norm = np.clip((sm - lo) / max(hi - lo, 1e-3), 0, 1)
    q = np.floor(norm * levels).clip(0, levels - 1)
    if wrap:
        contour = (q != np.roll(q, 1, 0)) | (q != np.roll(q, 1, 1))
    else:
        contour = np.zeros_like(q, dtype=bool)
        contour[1:] |= q[1:] != q[:-1]
        contour[:, 1:] |= q[:, 1:] != q[:, :-1]
    mag = sobel(sm, wrap=wrap)
    strong = mag > max(0.05, float(np.percentile(mag, strong_pct)))
    # thin the strong mask: keep only local ridge pixels so lines stay crisp
    ridge = (mag >= np.roll(mag, 1, 0)) & (mag >= np.roll(mag, -1, 0)) | \
            (mag >= np.roll(mag, 1, 1)) & (mag >= np.roll(mag, -1, 1))
    strong &= ridge
    if scale > 1:  # thicken to ~2 px so lines survive downscaled mipmaps
        strong = strong | np.roll(strong, 1, 0) | np.roll(strong, 1, 1)
    return strong, contour & ~strong, norm


def neon_surface(rgba, color, scale=2, grid=None, liquid=False, wrap=True, accent=None):
    """Dark base with neon edge lines. For walls, flats and full-screen pictures.

    grid: (period_px_at_source_scale, color) to overlay a synthwave grid on flats.
    Returns (rgba_u8, brightmap_u8).
    """
    if scale > 1:
        rgba = np.repeat(np.repeat(rgba, scale, 0), scale, 1)
    src = rgba.astype(np.float64) / 255.0
    h, w = src.shape[:2]
    a = src[..., 3]
    lum = luma(src[..., :3])
    col = color_field(h, w, color, accent if accent is not None else color)
    edges, faint, norm = _edges(lum, scale, wrap=wrap)

    if liquid:
        base = col * (0.15 + 0.55 * norm)[..., None]
        line = col * 0.4 + 0.6
        faint_k = 0.8
    else:
        base = BASE_DARK + col * (0.08 * norm)[..., None]
        line = col
        faint_k = 0.28 if grid is None else 0.18
    out = np.where(edges[..., None], line, base)
    out = np.where(faint[..., None], base + col * faint_k, out)
    glow = blur(edges.astype(float), 1.6 * scale / 2, wrap=wrap)
    out = out + col * (glow * 0.35)[..., None]
    bright = np.where(edges, 1.0, np.where(faint, faint_k, np.clip(glow * 0.6, 0, 1)))

    if grid is not None:
        period, gcol = grid
        gcol = np.array(gcol)
        period *= scale
        yy, xx = np.mgrid[0:h, 0:w]
        major = ((yy % period) < scale // 2 + 1) | ((yy % period) >= period - scale // 2) | \
                ((xx % period) < scale // 2 + 1) | ((xx % period) >= period - scale // 2)
        half = period // 2
        minor = ~major & ((np.abs(yy % period - half) < max(1, scale // 2)) |
                          (np.abs(xx % period - half) < max(1, scale // 2)))
        gglow = blur(major.astype(float) + 0.4 * minor, 2.0 * scale / 2, wrap=True)
        out = out + gcol * (gglow * 0.5)[..., None]
        out = np.where(minor[..., None], out * 0.5 + gcol * 0.45, out)
        out = np.where(major[..., None], gcol * 0.5 + 0.5, out)
        bright = np.maximum(bright, np.where(major, 1.0, np.where(minor, 0.6, gglow * 0.7)))

    if liquid:
        bright = np.ones_like(bright)

    # keep transparency for masked mid-textures
    bright = np.where(a > 0.5, bright, 0.0)
    return _to_u8(np.clip(out, 0, 1), a), _u8(bright)
