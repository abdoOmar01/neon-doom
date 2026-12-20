"""Neon colour assignments for sprites, graphics, walls and flats."""
import re
import zlib

NEON = {
    "cyan": (0.00, 1.00, 0.94),
    "teal": (0.00, 0.80, 1.00),
    "blue": (0.25, 0.50, 1.00),
    "purple": (0.67, 0.30, 1.00),
    "magenta": (1.00, 0.16, 0.80),
    "pink": (1.00, 0.35, 0.65),
    "red": (1.00, 0.20, 0.28),
    "orange": (1.00, 0.55, 0.15),
    "yellow": (1.00, 0.92, 0.25),
    "acid": (0.72, 1.00, 0.15),
    "green": (0.30, 1.00, 0.45),
    "white": (0.95, 0.95, 1.00),
}

# --- Sprites -----------------------------------------------------------------
SPRITE_COLOR = {
    # player & monsters
    "PLAY": "cyan", "POSS": "teal", "SPOS": "blue", "CPOS": "purple", "SSWV": "blue",
    "TROO": "orange", "SARG": "pink", "HEAD": "red", "SKUL": "yellow", "BOSS": "acid",
    "BOS2": "green", "SKEL": "white", "FATT": "yellow", "BSPI": "acid", "SPID": "green",
    "CYBR": "red", "PAIN": "orange", "VILE": "yellow", "KEEN": "cyan", "BBRN": "magenta",
    "BOSF": "magenta",
    # projectiles / effects
    "BAL1": "orange", "BAL2": "magenta", "BAL7": "acid", "MANF": "orange", "FATB": "red",
    "APLS": "acid", "APBX": "acid", "PLSS": "cyan", "PLSE": "cyan", "BFS1": "green",
    "BFE1": "green", "BFE2": "green", "MISL": "orange", "BEXP": "orange", "FIRE": "yellow",
    "PUFF": "white", "BLUD": "red", "IFOG": "cyan", "TFOG": "cyan", "FBXP": "orange",
    # keys
    "BKEY": "blue", "BSKU": "blue", "RKEY": "red", "RSKU": "red", "YKEY": "yellow", "YSKU": "yellow",
    # health / armour / powerups
    "STIM": "pink", "MEDI": "pink", "ARM1": "green", "ARM2": "blue", "BON1": "cyan",
    "BON2": "green", "SOUL": "blue", "MEGA": "yellow", "PINV": "green", "PSTR": "red",
    "PINS": "purple", "SUIT": "green", "PMAP": "cyan", "PVIS": "yellow",
    # ammo
    "CLIP": "yellow", "AMMO": "yellow", "SHEL": "orange", "SBOX": "orange", "ROCK": "red",
    "BROK": "red", "CELL": "cyan", "CELP": "cyan", "BPAK": "purple",
    # weapon pickups
    "CSAW": "magenta", "SHOT": "magenta", "SGN2": "magenta", "MGUN": "magenta",
    "LAUN": "magenta", "PLAS": "magenta", "BFUG": "magenta",
    # light sources / decorations
    "TBLU": "blue", "TGRN": "green", "TRED": "red", "SMBT": "blue", "SMGT": "green",
    "SMRT": "red", "CAND": "yellow", "CBRA": "yellow", "COLU": "cyan", "TLMP": "cyan",
    "TLP2": "cyan", "FCAN": "orange", "CEYE": "green", "ELEC": "cyan", "BAR1": "acid",
    "COL1": "green", "COL2": "green", "COL3": "red", "COL4": "red", "COL5": "green",
    "COL6": "red", "TRE1": "purple", "TRE2": "purple", "SMIT": "purple",
}

# HUD weapon sprites: vertical gradient (top, bottom).
HUD_WEAPONS = {"PUNG", "PISG", "SHTG", "SHT2", "CHGG", "MISG", "SAWG", "PLSG", "BFGG"}
HUD_GRADIENT = ("cyan", "magenta")

# Bright "energy" style: projectiles, explosions, muzzle flashes, fogs.
ENERGY = {"BAL1", "BAL2", "BAL7", "MANF", "FATB", "APLS", "APBX", "PLSS", "PLSE", "BFS1",
          "BFE1", "BFE2", "BEXP", "FIRE", "PUFF", "IFOG", "TFOG", "FBXP", "BOSF",
          "PISF", "SHTF", "CHGF", "MISF", "PLSF", "BFGF"}
FLASH_COLOR = {"PISF": "yellow", "SHTF": "yellow", "CHGF": "yellow", "MISF": "orange",
               "PLSF": "cyan", "BFGF": "green"}

_FALLBACK = ["purple", "magenta", "pink", "teal", "blue"]


def _hash_pick(key, choices):
    return choices[zlib.crc32(key.encode()) % len(choices)]


def sprite_style(name):
    """Return (style, color_top, color_bottom) for a sprite lump name."""
    pre = name[:4]
    if pre in FLASH_COLOR:
        c = NEON[FLASH_COLOR[pre]]
        return "energy", c, c
    if pre in HUD_WEAPONS:
        return "outline", NEON[HUD_GRADIENT[0]], NEON[HUD_GRADIENT[1]]
    c = NEON[SPRITE_COLOR.get(pre) or _hash_pick(pre, _FALLBACK)]
    return ("energy" if pre in ENERGY else "outline"), c, c


# --- Status bar, menus, intermission -----------------------------------------
# Status bar digits and key icons: crisp 4x neon-tube glyphs (hires/).
# (top colour, bottom colour, mode) by prefix; checked in order.
GLYPHS = [
    ("STTNUM", "pink", "pink", "tube"), ("STTMINUS", "pink", "pink", "tube"),
    ("STTPRCNT", "pink", "pink", "tube"), ("STYSNUM", "yellow", "yellow", "tube"),
    ("STGNUM", "teal", "teal", "tube"),
    ("STKEYS0", "blue", "blue", "ramp"), ("STKEYS1", "yellow", "yellow", "ramp"),
    ("STKEYS2", "red", "red", "ramp"), ("STKEYS3", "blue", "blue", "ramp"),
    ("STKEYS4", "yellow", "yellow", "ramp"), ("STKEYS5", "red", "red", "ramp"),
    ("STKEYS6", "blue", "blue", "ramp"), ("STKEYS7", "yellow", "yellow", "ramp"),
    ("STKEYS8", "red", "red", "ramp"),
]
# The small font (STCFN) stays native size: UZDoom builds fonts from the original
# lumps (hires/ is ignored) and recolours text with its own colour ramps anyway.
TINT_PREFIXES = ("STCFN", "AMMNUM", "WINUM", "WIMINUS", "WIPCNT", "WICOLON")
HUD_DRAWN = {"STBAR": "hud-bar", "STARMS": "hud-arms"}  # drawn from scratch by hud.py
FULLSCREEN = {"TITLEPIC", "INTERPIC", "CREDIT", "HELP", "HELP1", "HELP2", "BOSSBACK",
              "DMENUPIC", "STFB0", "STFB1", "STFB2", "STFB3",
              "STPB0", "STPB1", "STPB2", "STPB3", "STDISK", "STCDROM",
              # DOOM 1: intermission maps, finale and help screens
              "WIMAP0", "WIMAP1", "WIMAP2", "VICTORY2", "ENDPIC", "PFUB1", "PFUB2"}
FULLSCREEN_PREFIXES = ("WIA",)  # DOOM 1 intermission map animations (drawn over WIMAP*)
GRAPHIC_PREFIXES = ("ST", "M_", "WI", "CWILV", "AMMNUM", "BRDR_", "END") + tuple(FULLSCREEN)


def graphic_style(name):
    """Return (style, color_top, color_bottom) for a non-sprite graphic.

    Styles: hud-bar / hud-arms (drawn), glyph-tube / glyph-ramp, tint, surface, outline.
    """
    if name in HUD_DRAWN:
        return HUD_DRAWN[name], None, None
    for prefix, top, bottom, mode in GLYPHS:
        if name.startswith(prefix):
            return "glyph-" + mode, NEON[top], NEON[bottom]
    if name.startswith(TINT_PREFIXES):
        return "tint", NEON["cyan"], NEON["cyan"]
    if name in FULLSCREEN or name.startswith(("BRDR_",) + FULLSCREEN_PREFIXES):
        return "surface", NEON["magenta"], NEON["cyan"]
    if name.startswith("STF"):  # face
        return "outline", NEON["cyan"], NEON["cyan"]
    if name.startswith(("M_", "WI", "CWILV")):
        return "outline", NEON["pink"], NEON["cyan"]
    return "outline", NEON["cyan"], NEON["magenta"]


# --- Walls & flats ------------------------------------------------------------
WALL_CHOICES = ["cyan", "magenta", "pink", "purple", "teal", "blue", "cyan", "magenta"]

LIQUIDS = {"NUKAGE": "acid", "FWATER": "blue", "SWATER": "blue", "LAVA": "orange",
           "BLOOD": "red", "SLIME": "green", "RROCK05": "orange", "RROCK06": "orange",
           "RROCK07": "orange", "RROCK08": "orange"}

SKY_FLATS = {"F_SKY1", "F_SKY", "F_RSKY1", "F_RSKY2", "F_RSKY3"}


def family(name):
    """STARTAN2/STARTAN3 -> STARTAN, SW1BRCOM -> BRCOM (switch states share colour)."""
    base = re.sub(r"^SW[12]", "", name)
    return re.sub(r"[_\d]+$", "", base) or name


def wall_color(name):
    return NEON[_hash_pick(family(name), WALL_CHOICES)]


def liquid_color(name):
    for pre, c in LIQUIDS.items():
        if name.startswith(pre):
            return NEON[c]
    return None
