"""Build neon-doom.pk3 from an IWAD.

    python tools/build.py --iwad doom2.wad
    python tools/build.py --iwad doom2.wad --only sprites,sky   (rebuild some stages, keep the rest)

Never writes to the IWAD. Output: build/pk3/ (staging) and dist/neon-doom.pk3.
"""
import argparse
import os
import shutil
import struct
import sys
import time
import zipfile
from concurrent.futures import ProcessPoolExecutor

from PIL import Image
from PIL.PngImagePlugin import PngInfo

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import colors  # noqa: E402
import doomgfx  # noqa: E402
import neonify  # noqa: E402
from wadfile import Wad  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VERSION = "v0.9-beta"  # shown in Neon Options; release.py uses it for file names
TEXT_EXT = (".txt", ".zs")  # static text files get @VERSION@ filled in
STAGES = ["sprites", "graphics", "walls", "flats", "sky", "sfx", "music"]
GLDEFS_PARTS = "_gldefs"  # per-stage generated GLDEFS fragments live here in the staging dir


# ------------------------------------------------------------------ helpers

def file_name(lump_name):
    """Lump name -> pk3 file name. '\\' is not allowed in file names; GZDoom maps '^' back to it."""
    return lump_name.replace("\\", "^")


def save_png(path, rgba, offsets=None):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    info = None
    if offsets is not None:
        info = PngInfo()
        info.add(b"grAb", struct.pack(">ii", int(offsets[0]), int(offsets[1])))
    if rgba.ndim == 3 and rgba.shape[2] == 4 and offsets is None and rgba[..., 3].min() == 255:
        rgba = rgba[..., :3]  # walls, flats, full-screen art: no transparency, ~25% smaller
    mode = {2: "L", 3: "RGB", 4: "RGBA"}[rgba.ndim if rgba.ndim == 2 else rgba.shape[2]]
    Image.fromarray(rgba, mode).save(path, pnginfo=info, optimize=False, compress_level=9)


def read_grab(path):
    """Return (x, y) from a PNG grAb chunk, or None."""
    with open(path, "rb") as f:
        data = f.read()
    pos = 8
    while pos < len(data):
        (length,) = struct.unpack(">I", data[pos:pos + 4])
        ctype = data[pos + 4:pos + 8]
        if ctype == b"grAb":
            return struct.unpack(">ii", data[pos + 8:pos + 16])
        pos += 12 + length
    return None


def brightmap_entry(kind, name, path):
    return f'brightmap {kind} "{name}"\n{{\n\tmap "{path}"\n}}\n'


def write_gldefs_part(stage_dir, stage, entries):
    os.makedirs(os.path.join(stage_dir, GLDEFS_PARTS), exist_ok=True)
    with open(os.path.join(stage_dir, GLDEFS_PARTS, stage + ".txt"), "w", encoding="ascii") as f:
        f.write("".join(entries))


def run_parallel(fn, jobs, label):
    t = time.time()
    results = []
    workers = max(1, (os.cpu_count() or 2) - 1)
    with ProcessPoolExecutor(max_workers=workers) as ex:
        for r in ex.map(fn, jobs, chunksize=8):
            if r:
                results.append(r)
    print(f"  {label}: {len(results)} files in {time.time() - t:.1f}s")
    return results


# ------------------------------------------------------------------ workers (top-level for pickling)

def _sprite_job(job):
    name, data, pal, out = job
    if not doomgfx.is_picture(data):
        return None
    img, left, top = doomgfx.decode_picture(data, pal)
    style, c1, c2 = colors.sprite_style(name)
    hud = name[:4] in colors.HUD_WEAPONS or name[:4] in colors.FLASH_COLOR
    rgba, bright, pad = neonify.neon_sprite(img, c1, c2, style, open_bottom=hud)
    fn = file_name(name)
    save_png(os.path.join(out, "sprites", fn + ".png"), rgba, (left + pad, top + pad))
    if "\\" in name:  # GLDEFS can't name these; skip the brightmap
        return ""
    bpath = f"brightmaps/sprites/{fn}.png"
    save_png(os.path.join(out, bpath), bright)
    return brightmap_entry("sprite", name, bpath)


def _graphic_job(job):
    name, data, pal, out = job
    img, left, top = doomgfx.decode_picture(data, pal)
    style, c1, c2 = colors.graphic_style(name)
    if style == "hud-bar":
        # The engine draws STBAR at x=0 using the image's own left offset; a 426-wide
        # widescreen bar needs -53 to sit centred. A hires/ replacement would keep the
        # original's offset unscaled (53/4), so define the bar in TEXTURES instead,
        # with its scale and offset spelled out.
        import hud
        rgba = hud.make_stbar(img)
        save_png(os.path.join(out, "graphics", "NSTBAR.png"), rgba)
        with open(os.path.join(out, "TEXTURES.hud"), "w", encoding="ascii") as f:
            f.write(hud.textures_lump(img.shape[1], img.shape[0], "NSTBAR"))
    elif style == "hud-arms":
        import hud
        save_png(os.path.join(out, "hires", name + ".png"), hud.make_starms(img))
    elif style.startswith("glyph-"):
        rgba = neonify.neon_glyph(img, c1, c2, mode=style[len("glyph-"):])
        save_png(os.path.join(out, "hires", name + ".png"), rgba)
    elif style == "tint":
        save_png(os.path.join(out, "graphics", name + ".png"), neonify.tint_graphic(img, c1, c2), (left, top))
    elif style == "surface":
        rgba, _ = neonify.neon_surface(img, c1, scale=2, wrap=False, accent=c2)
        save_png(os.path.join(out, "hires", name + ".png"), rgba)
    else:
        rgba, _, pad = neonify.neon_sprite(img, c1, c2, "outline", pad=2)
        save_png(os.path.join(out, "graphics", name + ".png"), rgba, (left + pad, top + pad))
    return name


def _wall_job(job):
    name, img, out = job
    rgba, bright = neonify.neon_surface(img, colors.wall_color(name), scale=2)
    save_png(os.path.join(out, "hires", name + ".png"), rgba)
    bpath = f"brightmaps/walls/{name}.png"
    save_png(os.path.join(out, bpath), bright)
    return brightmap_entry("texture", name, bpath)


def _flat_job(job):
    name, data, pal, out = job
    img = doomgfx.decode_flat(data, pal)
    lc = colors.liquid_color(name)
    if lc is not None:
        rgba, bright = neonify.neon_surface(img, lc, scale=2, liquid=True)
    else:
        rgba, bright = neonify.neon_surface(img, colors.wall_color(name), scale=2,
                                            grid=(64, colors.NEON["magenta"]))
    save_png(os.path.join(out, "hires", name + ".png"), rgba)
    bpath = f"brightmaps/flats/{name}.png"
    save_png(os.path.join(out, bpath), bright)
    return brightmap_entry("flat", name, bpath)


# ------------------------------------------------------------------ stages

def stage_sprites(wad, pal, out):
    jobs = [(l.name, wad.read(l), pal, out) for l in wad.namespace("sprites")]
    entries = run_parallel(_sprite_job, jobs, "sprites")
    write_gldefs_part(out, "sprites", entries)


def stage_graphics(wad, pal, out):
    ns = wad.in_any_namespace()
    jobs = []
    for l in wad.lumps:
        if l.index in ns or l.size == 0 or not l.name.startswith(colors.GRAPHIC_PREFIXES):
            continue
        data = wad.read(l)
        if doomgfx.is_picture(data):
            jobs.append((l.name, data, pal, out))
    run_parallel(_graphic_job, jobs, "graphics")


def stage_walls(wad, pal, out):
    defs = doomgfx.texture_defs(wad)
    patches = doomgfx.PatchCache(wad, pal)
    flats = {l.name for l in wad.namespace("flats")}
    jobs = []
    for name, tdef in defs.items():
        if name.startswith("SKY") or name in ("-", "AASTINKY", "AASHITTY"):
            continue
        if name in flats:
            print(f"  note: {name} is both a texture and a flat; hires uses the flat version")
            continue
        jobs.append((name, doomgfx.composite_texture(tdef, patches), out))
    entries = run_parallel(_wall_job, jobs, "walls")
    write_gldefs_part(out, "walls", entries)


def stage_flats(wad, pal, out):
    jobs = [(l.name, wad.read(l), pal, out) for l in wad.namespace("flats")
            if l.name not in colors.SKY_FLATS]
    entries = run_parallel(_flat_job, jobs, "flats")
    write_gldefs_part(out, "flats", entries)


def stage_sky(wad, pal, out):
    import sky
    defs = doomgfx.texture_defs(wad)
    names = [n for n in ("SKY1", "SKY2", "SKY3", "SKY4") if n in defs and n in sky.PALETTES]
    for n in names:
        save_png(os.path.join(out, "patches", f"N{n}.png"), sky.make_sky(n))
    with open(os.path.join(out, "TEXTURES.neon"), "w", encoding="ascii") as f:
        f.write(sky.textures_lump(names))
    print(f"  sky: {', '.join(names)}")


def stage_sfx(wad, pal, out):
    import sfx
    names = sorted({l.name for l in wad.lumps if l.name.startswith("DS") and l.size > 0})
    t = time.time()
    for name in names:
        sfx.write_sound(name, os.path.join(out, "sounds", name))
    print(f"  sfx: {len(names)} sounds in {time.time() - t:.1f}s")


MUSIC_STYLE = "covers"  # set from --music


def stage_music(wad, pal, out):
    # last lump of each name wins (the 2024 doom.wad lists some songs twice)
    d_lumps = list({l.name: l for l in wad.lumps if l.name.startswith("D_") and l.size > 0}.values())
    if MUSIC_STYLE == "covers":
        # synthwave covers of the original songs; music/D_XXXX.ogg replaces each lump by name
        import covers
        import mus
        lumps, first_by_data, aliases = [], {}, []
        for l in d_lumps:
            data = wad.read(l)
            if data[:4] != b"MUS\x1a":
                print(f"  skip {l.name}: not MUS (only MUS songs can be covered)")
            elif data in first_by_data:  # Doom II reuses songs: render once, alias the rest
                aliases.append((l.name, first_by_data[data]))
            else:
                first_by_data[data] = l.name
                lumps.append((l.name, data))
        covers.build_all(os.path.join(out, "music"), lumps)
        with open(os.path.join(out, "SNDINFO.music"), "w", encoding="ascii") as f:
            f.write("// generated: songs that are byte-identical to an earlier one\n")
            f.write("".join(f"$musicalias {a} {b}\n" for a, b in aliases))
        print(f"  {len(aliases)} duplicate songs aliased: " + ", ".join(f"{a}->{b}" for a, b in aliases))
    else:
        # original procedural tracks, aliased onto every D_ lump via SNDINFO
        import music
        music.build_all(os.path.join(out, "music"), [l.name for l in d_lumps],
                        os.path.join(out, "SNDINFO.music"))


STAGE_FUNCS = {s: globals()["stage_" + s] for s in STAGES}
STAGE_DIRS = {  # what each stage owns in the staging dir (cleaned before re-running it)
    "sprites": ["sprites", "brightmaps/sprites", f"{GLDEFS_PARTS}/sprites.txt"],
    "graphics": ["graphics", "TEXTURES.hud"],
    "walls": ["brightmaps/walls", f"{GLDEFS_PARTS}/walls.txt"],
    "flats": ["brightmaps/flats", f"{GLDEFS_PARTS}/flats.txt"],
    "sky": ["patches", "TEXTURES.neon"],
    "sfx": ["sounds"],
    "music": ["music", "SNDINFO.music"],
}


def clean_stage(out, stage):
    for rel in STAGE_DIRS[stage]:
        p = os.path.join(out, rel)
        if os.path.isdir(p):
            shutil.rmtree(p)
        elif os.path.exists(p):
            os.remove(p)
    if stage in ("walls", "flats", "graphics"):
        # hires/ is shared by walls, flats and full-screen graphics; rebuild it whole
        p = os.path.join(out, "hires")
        if os.path.isdir(p):
            shutil.rmtree(p)


# ------------------------------------------------------------------ packaging

def package(stage_dir, out_path):
    static = os.path.join(ROOT, "static")
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    tmp = out_path + ".tmp"
    count = 0
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        # merged GLDEFS: static definitions + generated brightmaps
        parts = []
        sg = os.path.join(static, "GLDEFS.txt")
        if os.path.exists(sg):
            with open(sg, encoding="utf-8") as f:
                parts.append(f.read())
        pdir = os.path.join(stage_dir, GLDEFS_PARTS)
        if os.path.isdir(pdir):
            for fn in sorted(os.listdir(pdir)):
                with open(os.path.join(pdir, fn), encoding="ascii") as f:
                    parts.append(f"\n// ---- generated: {fn}\n" + f.read())
        z.writestr("GLDEFS.txt", "\n".join(parts))
        # merged SNDINFO: static + generated music aliases
        parts = []
        for p in (os.path.join(static, "SNDINFO.txt"), os.path.join(stage_dir, "SNDINFO.music")):
            if os.path.exists(p):
                with open(p, encoding="utf-8") as f:
                    parts.append(f.read())
        if parts:
            z.writestr("SNDINFO.txt", "\n".join(parts))

        def add_tree(base, skip):
            nonlocal count
            for dirpath, dirnames, filenames in os.walk(base):
                dirnames.sort()
                for fn in sorted(filenames):
                    full = os.path.join(dirpath, fn)
                    rel = os.path.relpath(full, base).replace(os.sep, "/")
                    if rel.split("/")[0] in skip or rel in skip:
                        continue
                    if fn.lower().endswith(TEXT_EXT):
                        with open(full, encoding="utf-8") as f:
                            z.writestr(rel, f.read().replace("@VERSION@", VERSION))
                    else:
                        stored = fn.lower().endswith((".png", ".ogg"))
                        z.write(full, rel, zipfile.ZIP_STORED if stored else zipfile.ZIP_DEFLATED)
                    count += 1

        add_tree(stage_dir, {GLDEFS_PARTS, "SNDINFO.music"})
        if os.path.isdir(static):
            add_tree(static, {"GLDEFS.txt", "SNDINFO.txt"})
    os.replace(tmp, out_path)
    size = os.path.getsize(out_path) / 1e6
    print(f"packaged {count + 2} files -> {out_path} ({size:.1f} MB)")


def package_addon(name, out_path):
    """Zip addons/<name>/ (game-independent, text only) into a small pk3."""
    src = os.path.join(ROOT, "addons", name)
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with zipfile.ZipFile(out_path, "w", zipfile.ZIP_DEFLATED) as z:
        for fn in sorted(os.listdir(src)):
            with open(os.path.join(src, fn), encoding="utf-8") as f:
                z.writestr(fn, f.read().replace("@VERSION@", VERSION))
    print(f"packaged add-on -> {out_path}")


OUT_NAMES = {"doom2": "neon-doom.pk3", "doom": "neon-doom1.pk3"}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--iwad", default=os.path.join(ROOT, "doom2.wad"))
    ap.add_argument("--only", help="comma-separated stages: " + ",".join(STAGES))
    ap.add_argument("--stage-dir", help="default: build/pk3-<iwad name>")
    ap.add_argument("--out", help="default: dist/neon-doom.pk3 for doom2.wad, "
                                  "dist/neon-doom1.pk3 for doom.wad, else dist/neon-<iwad name>.pk3")
    ap.add_argument("--no-package", action="store_true")
    ap.add_argument("--music", choices=["covers", "procedural"], default="covers",
                    help="covers: synthwave versions of the original songs (default); "
                         "procedural: six newly composed loops")
    args = ap.parse_args()

    stem = os.path.splitext(os.path.basename(args.iwad))[0].lower()
    args.stage_dir = args.stage_dir or os.path.join(ROOT, "build", f"pk3-{stem}")
    args.out = args.out or os.path.join(ROOT, "dist", OUT_NAMES.get(stem, f"neon-{stem}.pk3"))

    stages = STAGES if not args.only else [s.strip() for s in args.only.split(",") if s.strip()]
    bad = [s for s in stages if s not in STAGES]
    if bad:
        ap.error(f"unknown stage(s): {', '.join(bad)}")

    global MUSIC_STYLE
    MUSIC_STYLE = args.music

    wad = Wad(args.iwad)
    pal = doomgfx.palette(wad)
    print(f"{args.iwad}: {wad.kind}, {len(wad.lumps)} lumps")
    os.makedirs(args.stage_dir, exist_ok=True)

    order = [s for s in STAGES if s in stages]
    if any(s in order for s in ("walls", "flats", "graphics")):
        # hires/ is shared; rebuild all three together
        order = [s for s in STAGES if s in order or s in ("walls", "flats", "graphics")]
    for s in order:
        clean_stage(args.stage_dir, s)
    for s in order:
        print(f"[{s}]")
        STAGE_FUNCS[s](wad, pal, args.stage_dir)

    if not args.no_package:
        package(args.stage_dir, args.out)
        package_addon("classic", os.path.join(os.path.dirname(args.out), "neon-classic.pk3"))


if __name__ == "__main__":
    main()
