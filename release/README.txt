NEON DOOM  @VERSION@
by @AUTHOR@

A synthwave / neon conversion of DOOM II and The Ultimate Doom for GZDoom and UZDoom.
Every monster, weapon, item, wall, floor, sky, sound effect and song is replaced:
glowing neon outline silhouettes, dark walls with neon edges, a sunset-grid sky,
synth sound effects, and synthwave covers of the original soundtrack.

This is a beta. Feedback and bug reports are welcome.


FILES
-----
  neon-doom-@VERSION@.pk3      for DOOM II       (needs doom2.wad)
  neon-doom1-@VERSION@.pk3     for The Ultimate Doom / DOOM 1  (needs doom.wad)
  neon-classic-@VERSION@.pk3   optional add-on: classic controls (see below), works with both

Use the pk3 that matches your game. Don't load the DOOM II pk3 on DOOM 1, or the other way round.


REQUIREMENTS
------------
  - GZDoom 4.10 or newer, or UZDoom 5 (tested on UZDoom 5.0.4, Vulkan renderer)
  - Your own copy of DOOM II and/or The Ultimate Doom. No game files are included.
    Built from and tested with the 2024 re-release (Steam / GOG / Bethesda);
    older official versions should also work.


HOW TO PLAY (PC)
----------------
Drag the pk3 onto gzdoom.exe / uzdoom.exe, or use a launcher, or run:

  uzdoom -iwad doom2.wad -file neon-doom-@VERSION@.pk3
  uzdoom -iwad doom.wad  -file neon-doom1-@VERSION@.pk3

With the classic controls add-on:

  uzdoom -iwad doom2.wad -file neon-doom-@VERSION@.pk3 neon-classic-@VERSION@.pk3


HOW TO PLAY (ANDROID, DELTA TOUCH)
----------------------------------
  1. Copy the pk3 files to Delta Touch's mods folder, and doom2.wad / doom.wad
     to its wads folder.
  2. Cycle the engine arrows at the top until it shows UZDoom.
  3. Pick the game WAD and add the matching pk3 as a mod
     (plus neon-classic if you want classic controls).
  4. Renderer: Vulkan if your device has it.
  5. For full native resolution add to the custom arguments:
       +vid_scalemode 0 +vid_scalefactor 1
  Not yet tested on a phone; please report how it runs.


OPTIONS
-------
Options > Neon Options:
  Screen effect           scanlines and RGB split on or off (turn off for speed on phones)
  Screen effect strength  0 to 1
  World light level       how dark levels are (applies when a level starts)
  Purple fog              distance fades to purple instead of black

Options > Classic Controls (only with the neon-classic add-on):
  Classic aiming          the view stays level as in the original games; autoaim
                          handles height. Keep autoaim on in Player Setup.
  Classic movement        no jumping or crouching (swimming and flying still work)

The classic add-on replaces the player class. Leave it out when you combine
Neon Doom with a gameplay mod that has its own player class.


COMBINING WITH OTHER MODS
-------------------------
Neon Doom changes only how the game looks and sounds (art, sounds, music,
lighting and a screen effect), not how it plays, so it can usually be loaded
with map packs and gameplay mods. Load it first; anything loaded after
it wins where both replace the same thing.


KNOWN LIMITS (BETA)
-------------------
  - Fully tested: DOOM II MAP01 and DOOM 1 E1M1. Other maps, the finale and
    end screens, and multiplayer have not been played through yet.
  - Not yet tested on Android.
  - Message and menu text uses the engine's own font colours.


CREDITS AND LEGAL
-----------------
Neon Doom by @AUTHOR@. The art and sound are generated automatically by the
Neon Doom build tools from the original game's data:
  - graphics are traced from id Software's original DOOM / DOOM II art
  - music is synthwave covers of Bobby Prince's original DOOM / DOOM II score,
    played from the game's own note data
  - sound effects are newly synthesised

DOOM and DOOM II are trademarks of id Software LLC, a ZeniMax Media company.
This is an unofficial, free fan modification. It is not affiliated with or
endorsed by id Software, Bethesda or ZeniMax, and it requires a legally
owned copy of the games. Do not sell it.

The build tools (source code) are released under the MIT licence.
