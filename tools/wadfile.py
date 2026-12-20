"""Minimal read-only WAD reader (IWAD/PWAD)."""
import struct
from dataclasses import dataclass


@dataclass
class Lump:
    index: int
    name: str
    offset: int
    size: int


# Namespace markers. Doom uses S_START/S_END, PWADs often use SS_START etc.
NAMESPACES = {
    "sprites": ({"S_START", "SS_START"}, {"S_END", "SS_END"}),
    "flats": ({"F_START", "FF_START"}, {"F_END", "FF_END"}),
    "patches": ({"P_START", "PP_START"}, {"P_END", "PP_END"}),
}
# Sub-markers inside namespaces (P1_START, F2_END, ...): zero-size, skipped.


class Wad:
    def __init__(self, path):
        with open(path, "rb") as f:
            self.data = f.read()
        ident, count, diroff = struct.unpack_from("<4sii", self.data, 0)
        if ident not in (b"IWAD", b"PWAD"):
            raise ValueError(f"{path}: not a WAD file (ident {ident!r})")
        self.kind = ident.decode()
        self.lumps = []
        for i in range(count):
            off, size, raw = struct.unpack_from("<ii8s", self.data, diroff + 16 * i)
            name = raw.split(b"\0", 1)[0].decode("ascii", "replace").upper()
            self.lumps.append(Lump(i, name, off, size))
        self._by_name = {}
        for lump in self.lumps:  # last one wins, like the engine
            self._by_name[lump.name] = lump

    def read(self, lump):
        return self.data[lump.offset:lump.offset + lump.size]

    def has(self, name):
        return name.upper() in self._by_name

    def get(self, name):
        lump = self._by_name.get(name.upper())
        return None if lump is None else self.read(lump)

    def namespace(self, ns):
        """Lumps (non-empty) between the start and end markers of a namespace."""
        starts, ends = NAMESPACES[ns]
        out, inside = [], False
        for lump in self.lumps:
            if lump.name in starts:
                inside = True
            elif lump.name in ends:
                inside = False
            elif inside and lump.size > 0:
                out.append(lump)
        return out

    def in_any_namespace(self):
        idx = set()
        for ns in NAMESPACES:
            starts, ends = NAMESPACES[ns]
            inside = False
            for lump in self.lumps:
                if lump.name in starts:
                    inside = True
                elif lump.name in ends:
                    inside = False
                elif inside:
                    idx.add(lump.index)
        return idx
