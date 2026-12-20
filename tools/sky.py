"""Procedural synthwave sunset skies (seamless horizontally).

Images are 2048x256 and declared in TEXTURES with scale 2, giving a
1024x128 world-size sky: one full 360-degree wrap in GZDoom, one sun.
"""
import numpy as np

from neonify import blur

W, H = 2048, 256
HORIZON = 0.78  # Doom shows texture row ~100 of 128 at eye level

PALETTES = {
    # top, middle, horizon, sun top, sun bottom, mountain line, grid
    "SKY1": dict(top=(0.02, 0.01, 0.08), mid=(0.22, 0.04, 0.35), hor=(1.0, 0.25, 0.55),
                 sun_t=(1.0, 0.92, 0.30), sun_b=(1.0, 0.20, 0.55),
                 line=(0.0, 1.0, 0.94), grid=(1.0, 0.16, 0.80), seed=1),
    "SKY2": dict(top=(0.00, 0.02, 0.08), mid=(0.03, 0.12, 0.30), hor=(0.10, 0.85, 0.95),
                 sun_t=(1.0, 0.45, 0.85), sun_b=(0.55, 0.20, 1.00),
                 line=(1.0, 0.25, 0.75), grid=(0.0, 0.80, 1.00), seed=2),
    "SKY3": dict(top=(0.03, 0.00, 0.02), mid=(0.30, 0.02, 0.08), hor=(1.0, 0.45, 0.10),
                 sun_t=(1.0, 0.85, 0.25), sun_b=(1.0, 0.15, 0.15),
                 line=(1.0, 0.55, 0.15), grid=(1.0, 0.20, 0.30), seed=3),
    # DOOM 1 episode 4: cold cyan moon over acid-green ridges
    "SKY4": dict(top=(0.00, 0.00, 0.03), mid=(0.10, 0.02, 0.22), hor=(0.75, 0.10, 0.55),
                 sun_t=(0.70, 1.0, 0.95), sun_b=(0.15, 0.55, 1.00),
                 line=(0.70, 1.0, 0.15), grid=(0.60, 0.25, 1.00), seed=4),
}


def _lerp(a, b, t):
    return np.array(a) * (1 - t) + np.array(b) * t


def _ridge(x, seed, amp, base, octaves=5):
    """Seamless mountain height profile (sum of sines with integer periods)."""
    rng = np.random.default_rng(seed)
    y = np.zeros_like(x, dtype=float)
    for o in range(octaves):
        k = int(rng.integers(2, 5)) * (2 ** o)
        y += np.sin(2 * np.pi * k * x / W + rng.uniform(0, 2 * np.pi)) / (1.6 ** o)
    y = (y - y.min()) / (y.max() - y.min())
    return base - amp * y ** 1.4


def make_sky(name):
    p = PALETTES[name]
    hz = int(H * HORIZON)
    yy, xx = np.mgrid[0:H, 0:W].astype(float)
    img = np.zeros((H, W, 3))

    # sky gradient
    t = np.clip(yy / hz, 0, 1)[..., None]
    upper = _lerp(p["top"], p["mid"], np.clip(t * 1.6, 0, 1))
    img = np.where(t < 0.62, upper, _lerp(p["mid"], p["hor"], np.clip((t - 0.62) / 0.38, 0, 1) ** 1.5))

    # stars
    rng = np.random.default_rng(p["seed"])
    n = 260
    sx, sy = rng.integers(0, W, n), (rng.random(n) ** 1.8 * hz * 0.65).astype(int)
    stars = np.zeros((H, W))
    stars[sy, sx] = rng.uniform(0.4, 1.0, n)
    stars = np.maximum(stars, blur(stars, 1.0, wrap=True) * 2.5)
    img = img + stars[..., None] * (1 - t * 0.8)

    # sun with horizontal cut stripes
    cx, cy, r = W / 2, hz - 58, 80
    d = np.hypot(xx - cx, (yy - cy) * 1.0)
    sun = d < r
    rel = (yy - (cy - r)) / (2 * r)  # 0 top .. 1 bottom
    stripe_zone = rel > 0.45
    period = 14
    gap = np.clip((rel - 0.45) * 16, 0, 7)
    stripes = stripe_zone & (((yy - cy) % period) < gap)
    sun &= ~stripes
    suncol = _lerp(p["sun_t"], p["sun_b"], np.clip(rel, 0, 1)[..., None])
    halo = np.clip(1.2 - d / (r * 1.9), 0, 1) ** 2
    img = img + np.array(p["sun_b"]) * halo[..., None] * 0.45
    img = np.where(sun[..., None], suncol, img)

    # two layers of mountains: far (dim) and near (neon ridge)
    for layer, (amp, base, dim, seed) in enumerate([(70, hz - 4, 0.45, p["seed"] * 7),
                                                    (48, hz + 1, 1.0, p["seed"] * 13)]):
        ridge = _ridge(np.arange(W), seed, amp, base)[None, :]
        below = yy >= ridge
        fill = np.array(p["mid"]) * 0.18 * (1.5 - dim)
        img = np.where(below[..., None], fill, img)
        line = (np.abs(yy - ridge) < 1.6)
        # wireframe contour lines inside the mountain
        wire = below & (((ridge - yy) % 9 < 1.0) | ((ridge - yy) % 9 > 8.0)) & (yy < hz)
        glow = blur(line.astype(float), 2.5, wrap=True)
        lc = np.array(p["line"]) * dim
        img = img + lc * glow[..., None] * 0.8
        img = np.where(wire[..., None], img + lc * 0.22, img)
        img = np.where(line[..., None], lc * 0.6 + 0.4 * dim, img)

    # perspective floor grid below the horizon
    below = yy > hz
    depth = (yy - hz) / (H - hz)
    img = np.where(below[..., None], np.array(p["top"]) * 1.2, img)
    hlines = np.zeros((H, W), dtype=bool)
    for k in range(1, 12):
        row = hz + (H - hz) * (k / 11) ** 2.2
        hlines |= np.abs(yy - row) < 0.6 + depth * 1.2
    vlines = below & ((xx % 64) < 1.0 + depth * 3)
    grid = (hlines | vlines) & below
    gglow = blur(grid.astype(float), 2.0, wrap=True)
    img = img + np.array(p["grid"]) * (gglow * 0.6 * below)[..., None]
    img = np.where(grid[..., None], np.array(p["grid"]) * (0.5 + 0.5 * depth[..., None]), img)
    horizon_glow = np.exp(-((yy - hz) / 3.0) ** 2)
    img = img + np.array(p["hor"]) * horizon_glow[..., None] * 0.7

    rgba = np.empty((H, W, 4), dtype=np.uint8)
    rgba[..., :3] = np.clip(img * 255 + 0.5, 0, 255)
    rgba[..., 3] = 255
    return rgba


TEXTURES_TEMPLATE = """Texture "{name}", {w}, {h}
{{
\tXScale 2.0
\tYScale 2.0
\tPatch "N{name}", 0, 0
}}
"""


def textures_lump(names):
    return "\n".join(TEXTURES_TEMPLATE.format(name=n, w=W, h=H) for n in names)
