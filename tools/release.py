"""Assemble the release zip from the built pk3s.

    python tools/build.py --iwad doom2.wad
    python tools/build.py --iwad doom.wad
    python tools/release.py --author "Your handle"

Output: dist/release/neon-doom-<version>.zip with the versioned pk3s and the
player README (release/README.txt with @VERSION@ and @AUTHOR@ filled in).
"""
import argparse
import os
import sys
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from build import ROOT, VERSION  # noqa: E402

PK3S = [  # (built file in dist/, name in the release)
    ("neon-doom.pk3", f"neon-doom-{VERSION}.pk3"),
    ("neon-doom1.pk3", f"neon-doom1-{VERSION}.pk3"),
    ("neon-classic.pk3", f"neon-classic-{VERSION}.pk3"),
]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--author", required=True, help="name or handle for the README credits")
    args = ap.parse_args()

    dist = os.path.join(ROOT, "dist")
    missing = [src for src, _ in PK3S if not os.path.exists(os.path.join(dist, src))]
    if missing:
        sys.exit("missing (build them first): " + ", ".join(missing))

    with open(os.path.join(ROOT, "release", "README.txt"), encoding="utf-8") as f:
        readme = f.read().replace("@VERSION@", VERSION).replace("@AUTHOR@", args.author)
    readme = readme.replace("\n", "\r\n")  # readable in Notepad

    out_dir = os.path.join(dist, "release")
    os.makedirs(out_dir, exist_ok=True)
    out = os.path.join(out_dir, f"neon-doom-{VERSION}.zip")
    tmp = out + ".tmp"
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("README.txt", readme)
        for src, name in PK3S:
            # pk3s are already compressed zips
            z.write(os.path.join(dist, src), name, zipfile.ZIP_STORED)
    os.replace(tmp, out)
    print(f"{out} ({os.path.getsize(out) / 1e6:.1f} MB)")
    for _, name in PK3S:
        print("  " + name)


if __name__ == "__main__":
    main()
