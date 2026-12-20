"""Contact sheets of the converted art for review without launching the game.

    python tools/preview.py                -> build/preview-doom2/*.png
    python tools/preview.py --game doom    -> build/preview-doom/*.png
"""
import os
import sys

from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STAGE = OUT = None  # set in main()
BG = (10, 4, 20, 255)


def sheet(paths, out, max_w=1600, scale=1, pad=6, label=None):
    if not paths:
        return
    ims = [Image.open(p).convert("RGBA") for p in paths]
    if scale != 1:
        ims = [im.resize((im.width * scale, im.height * scale), Image.NEAREST) for im in ims]
    rows, row, x = [], [], 0
    for im in ims:
        if row and x + im.width > max_w:
            rows.append(row)
            row, x = [], 0
        row.append(im)
        x += im.width + pad
    rows.append(row)
    w = max(sum(i.width + pad for i in r) for r in rows) + pad
    h = sum(max(i.height for i in r) + pad for r in rows) + pad
    can = Image.new("RGBA", (w, h), BG)
    y = pad
    for r in rows:
        rh = max(i.height for i in r)
        x = pad
        for im in r:
            can.alpha_composite(im, (x, y + rh - im.height))
            x += im.width + pad
        y += rh + pad
    can.save(out)
    print(f"{out}  ({len(paths)} images)")


def pick(folder, prefixes=None, suffix=None, limit=None):
    d = os.path.join(STAGE, folder)
    if not os.path.isdir(d):
        return []
    names = sorted(os.listdir(d))
    if prefixes:
        names = [n for n in names if n.upper().startswith(tuple(prefixes))]
    if suffix:
        names = [n for n in names if os.path.splitext(n)[0].upper().endswith(suffix)]
    return [os.path.join(d, n) for n in names[:limit]]


def _load(folder, name, scale=4):
    """A staged image at `scale`x: hires/ files already are; others are upscaled."""
    path = os.path.join(STAGE, folder, name + ".png")
    if not os.path.exists(path):
        return None
    im = Image.open(path).convert("RGBA")
    if folder != "hires" and scale != 1:
        im = im.resize((im.width * scale, im.height * scale), Image.NEAREST)
    return im


def hud_mock(out, S=4):
    """The status bar as the game composes it (Doom's st_stuff.c positions), at S x."""
    bar = _load("graphics", "NSTBAR", scale=1)
    if bar is None:
        return
    off = (bar.width // S - 320) // 2
    can = Image.new("RGBA", (bar.width, bar.height + 40 * S), BG)
    can.alpha_composite(bar, (0, 0))

    def put(im, x, y):
        if im is not None:
            can.alpha_composite(im, ((x + off) * S, y * S))

    def number(value, right_x, y, prefix, width):
        for i, ch in enumerate(reversed(str(value))):
            put(_load("hires", prefix + ch), right_x - (i + 1) * width, y)

    put(_load("hires", "STARMS"), 104, 0)
    number(50, 44, 3, "STTNUM", 14)                            # ammo
    number(100, 90, 3, "STTNUM", 14)                           # health
    put(_load("hires", "STTPRCNT"), 90, 3)
    number(200, 221, 3, "STTNUM", 14)                          # armor
    put(_load("hires", "STTPRCNT"), 221, 3)
    for i in range(6):                                         # arms 2-7, owned: 2,3,4,6
        num = _load("hires", ("STYSNUM" if i in (0, 1, 2, 4) else "STGNUM") + str(i + 2))
        put(num, 111 + (i % 3) * 12, 4 + (i // 3) * 10)
    face = os.path.join(STAGE, "graphics", "STFST01.png")
    if os.path.exists(face):
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from build import read_grab
        gx, gy = read_grab(face) or (0, 0)
        put(_load("graphics", "STFST01"), 143 - gx, 0 - gy)
    for k, y in ((3, 3), (4, 13), (5, 23)):                    # skull keys in all three slots
        put(_load("hires", f"STKEYS{k}"), 239, y)
    for row, (have, most) in enumerate(((50, 200), (8, 50), (2, 50), (300, 300))):
        number(have, 288, 5 + row * 6, "STYSNUM", 4)
        number(most, 314, 5 + row * 6, "STYSNUM", 4)

    # a message in the small font, as at the top of the screen
    x, y = 8 * S, bar.height + 10 * S
    for ch in "PICKED UP THE MEGAARMOR! 0123456789":
        g = _load("graphics", f"STCFN{ord(ch):03d}") if ch != " " else None
        if g is None:
            x += 4 * S
            continue
        can.alpha_composite(g, (x, y))
        x += g.width
    keys = [_load("hires", f"STKEYS{k}") for k in range(6)]
    x = 8 * S
    for k in keys:
        if k is not None:
            can.alpha_composite(k, (x, bar.height + 26 * S))
            x += k.width + 4 * S
    can.save(out)
    print(out)


def main():
    global STAGE, OUT
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--game", default="doom2", help="IWAD name without .wad (doom2, doom, ...)")
    args = ap.parse_args()
    STAGE = os.path.join(ROOT, "build", f"pk3-{args.game}")
    OUT = os.path.join(ROOT, "build", f"preview-{args.game}")
    os.makedirs(OUT, exist_ok=True)
    monsters = ["POSS", "SPOS", "CPOS", "SSWV", "TROO", "SARG", "HEAD", "SKUL", "BOSS", "BOS2",
                "SKEL", "FATT", "BSPI", "SPID", "CYBR", "PAIN", "VILE", "KEEN"]
    # front-facing first frame of each monster
    sheet([p for m in monsters for p in pick("sprites", [m + "A1", m + "A0"])][:40],
          os.path.join(OUT, "monsters.png"), scale=2, max_w=2000)
    sheet(pick("sprites", ["TROO"]), os.path.join(OUT, "imp_all_frames.png"), scale=2, max_w=2000)
    hud = ["PUNG", "PISG", "PISF", "SHTG", "SHTF", "SHT2", "CHGG", "CHGF", "MISG", "MISF",
           "SAWG", "PLSG", "PLSF", "BFGG", "BFGF"]
    sheet(pick("sprites", hud), os.path.join(OUT, "weapons.png"), scale=2, max_w=2000)
    items = ["BKEY", "RKEY", "YKEY", "BSKU", "RSKU", "YSKU", "STIM", "MEDI", "ARM1", "ARM2", "BON1",
             "BON2", "SOUL", "MEGA", "PINV", "PSTR", "PINS", "SUIT", "PMAP", "PVIS", "CLIP", "AMMO",
             "SHEL", "SBOX", "ROCK", "BROK", "CELL", "CELP", "BPAK", "CSAW", "SHOT", "SGN2", "MGUN",
             "LAUN", "PLAS", "BFUG", "BAR1", "COLU", "TLMP", "CAND", "TBLU", "TGRN", "TRED"]
    sheet([p for i in items for p in pick("sprites", [i + "A"])[:1]], os.path.join(OUT, "items.png"), scale=2)
    sheet(pick("hires", ["STARTAN", "BRICK", "BIGDOOR", "COMP", "ROCK", "SW1", "MARB", "GRAY",
                         "SUPPORT", "TEKWALL", "WOOD", "PIPE", "SKIN"], limit=40),
          os.path.join(OUT, "walls.png"), max_w=2400)
    sheet(pick("hires", ["FLOOR", "FLAT", "CEIL", "NUKAGE", "LAVA", "BLOOD", "FWATER", "SLIME",
                         "RROCK", "GRASS", "TLITE", "CONS"], limit=40), os.path.join(OUT, "flats.png"))
    sheet(pick("patches"), os.path.join(OUT, "skies.png"), max_w=2100)
    hud_mock(os.path.join(OUT, "hud.png"))
    g = pick("graphics", ["M_", "STF", "WI"], limit=120)
    sheet(g, os.path.join(OUT, "hud_menus.png"), scale=2, max_w=1800)
    sheet(pick("hires", ["TITLEPIC", "INTERPIC", "HELP", "CREDIT", "WIMAP", "VICTORY",
                         "ENDPIC", "PFUB"]),
          os.path.join(OUT, "fullscreen.png"), max_w=1400)


if __name__ == "__main__":
    sys.exit(main())
