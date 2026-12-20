# Neon Doom

A synthwave / neon conversion of DOOM II for GZDoom (or UZDoom):

- every sprite becomes a glowing neon silhouette (monsters, weapons, items, decorations)
- walls and floors become dark panels with neon trim and a synthwave grid
- three sunset skies
- synth sound effects, and synthwave covers of the original soundtrack (the real songs, replayed on synth instruments)
- a screen shader (scanlines, RGB split, vignette), darker levels and purple fog

Nothing is drawn by hand. Python scripts read your DOOM2.WAD, convert its art and generate the audio, then pack everything into one `neon-doom.pk3`. Your WAD is never modified.

## Play

1. Install **GZDoom** or **UZDoom** from its GitHub releases page.
2. Build the mod (see below), or use an existing `dist/neon-doom.pk3`.
3. Run:

   ```
   gzdoom -iwad doom2.wad -file dist/neon-doom.pk3
   ```

   You can also drag `neon-doom.pk3` onto `gzdoom.exe` and pick DOOM II.

**Recommended settings:** turn bloom on (Options → Display → Hardware renderer → Bloom, or type `gl_bloom 1` in the console). Leave dynamic lights and brightmaps on.

**Options → Neon Options** has:

| Option | What it does |
|---|---|
| Screen effect | Turns the scanline / RGB-split shader on or off (`neon_fx`) |
| Screen effect strength | 0–1 (`neon_fx_strength`) |
| World light level | Multiplies every sector's light level when a level starts. Default 0.6 (`neon_darkness`) |
| Purple fog | Fades the distance to purple instead of black (`neon_fog`) |

Light level and fog take effect at the next level start.

### Classic controls add-on

`dist/neon-classic.pk3` (source in `addons/classic/`) plays like the original games. It works with both games. Load it after the main pk3:

```
gzdoom -iwad doom2.wad -file dist/neon-doom.pk3 dist/neon-classic.pk3
```

**Options → Classic Controls** has:

| Option | What it does |
|---|---|
| Classic aiming | On by default: the view stays level and autoaim handles height (`neon_nofreelook`). Keep autoaim on (Options → Player Setup) |
| Classic movement | On by default: no jumping or crouching; swimming and flying still work (`neon_nojump`) |

The add-on replaces the player class (`NeonPlayer`), so the options hold whatever the input device is, including touch-screen look on Android. It's a separate file because a gameplay mod with its own player class would conflict with it.

## DOOM 1 (The Ultimate Doom)

The same pipeline builds a separate pk3 from `doom.wad`. It covers all four episodes, including the episode 4 sky, the intermission maps, the end screens and the bunny finale, plus covers of the DOOM 1 soundtrack:

```
python tools/build.py --iwad doom.wad           # -> dist/neon-doom1.pk3 (~1.5 min)
gzdoom -iwad doom.wad -file dist/neon-doom1.pk3
```

Don't load the DOOM II pk3 on DOOM 1, or the other way round. Many texture and sprite names are shared between the games, but some of the content behind them differs, and each game has its own music and screens.

## Android (Delta Touch)

Delta Touch includes UZDoom 5.x, which runs both pk3s. GZDoom 4.10 or newer works too.

1. Copy `dist/neon-doom.pk3` and `dist/neon-doom1.pk3` into Delta Touch's mods folder. Copy the IWADs (`doom2.wad`, `doom.wad`) into its wads folder.
2. In Delta Touch, cycle the engine with the arrows at the top until it shows **UZDoom**. Pick the IWAD, then add the matching pk3 as a mod. Add `neon-classic.pk3` too if you want classic controls.
3. Renderer: use **Vulkan** if the device has it, since that's what the mod was tested on.
4. To render at the screen's full native resolution, add `+vid_scalemode 0 +vid_scalefactor 1` to the custom arguments. In-game, the same setting is Options → Display Options → resolution scale = 100%.

With the classic add-on, vertical swipes don't tilt the view. You can also turn off vertical look in Delta Touch's touch settings so those swipes do nothing.

## Build

Requirements: Python 3.10+ with `numpy` and `Pillow`. `ffmpeg` is optional; with it, music and sound effects are saved as OGG instead of large WAVs (DOOM II pk3: about 68 MB instead of well over 100 MB).

```
python tools/build.py --iwad doom2.wad              # everything (~2 min, mostly music)
python tools/build.py --only sprites,sky            # rebuild some stages, keep the rest
python tools/preview.py                             # contact sheets in build/preview-doom2/
python tools/preview.py --game doom                 # ... for the DOOM 1 build
```

Packaging also writes `dist/neon-classic.pk3`. The version (`VERSION` in `tools/build.py`) fills in `@VERSION@` in the static text files and appears at the bottom of Neon Options.

Stages: `sprites`, `graphics` (HUD, menus, fonts, title screens), `walls`, `flats`, `sky`, `sfx`, `music`.

`--music covers` (the default) makes synthwave covers of the original songs, about 1.5 minutes for all of them. `--music procedural` uses six newly composed loops instead: smaller, and with no id material.

## Release

```
python tools/build.py --iwad doom2.wad
python tools/build.py --iwad doom.wad
python tools/release.py --author "<name>"     # -> dist/release/neon-doom-<version>.zip
```

The zip holds the three pk3s with versioned names, plus the player README from `release/README.txt`.

## Automated launch test

`engine/uzdoom/` holds a local copy of UZDoom 5.0.4, used only for testing (it's git-ignored). The test uses its own config file, `engine/test-config.ini`, so your normal UZDoom settings aren't touched.

```
powershell -File tools/launch_test.ps1 -Tour -Tag map01               # MAP01 tour
powershell -File tools/launch_test.ps1 -Tour -Tag sky -SceneSec 4 -Scenes 7
powershell -File tools/launch_test.ps1 -Tour -NoMod -Tag vanilla      # same tour without the mod
powershell -File tools/launch_test.ps1 -Tour -Iwad doom.wad -Tag e1m1 # DOOM 1 build on E1M1
```

`-Tour` loads a test-only pk3 (`tools/test_harness/`, never shipped). It shows the start view, spawns a frozen monster lineup, jumps to an outdoor spot and turns to look around the sky, then equips the super shotgun. The script captures the game window during each scene to `build/shots/<tag>-N.png`. It then closes the game normally, so the log is written to `build/log-<tag>.txt`. A shot is skipped, rather than taken, if another window is in front of the game.

Some UZDoom 5 behaviour that's easy to trip over:

- `+commands` on the command line all run during startup, so `+wait` can't delay them, and `+quit` would quit right away.
- `+logfile name` writes `log-name.txt` in the working directory.
- User settings (`user` cvars) can't be read directly in ZScript; use `CVar.GetCVar(name, players[consoleplayer])`.

## How it works

Doom loads mod files *on top of* the game, and any file with the same name as an original lump replaces it. So the build only has to produce files with the right names:

| In the pk3 | Replaces | Made by |
|---|---|---|
| `sprites/TROOA1.png` | imp frame `TROOA1` | `neonify.neon_sprite`: outline + glow, original offsets kept in a PNG `grAb` chunk |
| `hires/STARTAN3.png` | wall texture | `neonify.neon_surface` at 2x resolution; GZDoom scales hires/ back to the original size |
| `hires/FLOOR0_1.png` | floor flat | same, plus the neon grid |
| `brightmaps/...` + `GLDEFS` | — | the neon lines stay fully lit in dark rooms |
| `patches/NSKY1.png` + `TEXTURES` | `SKY1` | `sky.py`: one 360° sunset per episode |
| `sounds/DSPISTOL.wav` | pistol sound | `sfx.py` recipes, built on `synth.py` |
| `music/D_RUNNIN.ogg` … | each original song | `mus.py` reads the MUS notes; `covers.py` replays them on synthwave instruments. Byte-identical repeats get a `SNDINFO` `$musicalias` |
| `graphics/NSTBAR.png` + `TEXTURES.hud`, `hires/STARMS.png`, `hires/STTNUM0.png`, `hires/STKEYS0.png` … | status bar, digits, key icons | `hud.py` draws the bar from scratch at 4× (glass panels, neon frames, the original labels recoloured, sun wings); `neonify.neon_glyph` makes 4× neon-tube digits and keys. STBAR goes through TEXTURES because a `hires/` copy would get the wrong offset on the 426-wide bar. The small font stays native size, because UZDoom ignores `hires/` for fonts and recolours text itself |
| `ZSCRIPT.zs`, `MAPINFO.txt`, `CVARINFO.txt`, `MENUDEF.txt`, `shaders/neonfx.fp` | — | hand-written, in `static/` |

To change the look, edit these:

- `tools/colors.py`: which colour each monster, item, wall family and liquid gets
- `tools/neonify.py`: line thickness, glow, how much interior detail is kept
- `tools/sky.py`: sky palettes, sun, mountains
- `tools/sfx.py`: one recipe per sound
- `tools/covers.py`: which synth plays each original instrument (`voice_for_program`), how each instrument and drum sounds, and the mix levels (`MIX`)
- `tools/music.py`: the alternative newly composed loops (`--music procedural`): tempo, key and chord progression per track

You can also replace any generated PNG with a hand-drawn one. Keep the same name, and for sprites keep the `grAb` offsets.

## Sharing

The built pk3s contain derived material: the art is traced from id Software's sprites and textures, and the covers replay id's compositions (Bobby Prince's score). The sounds, skies, shader and scripts are generated or written from scratch.

The release ships the prebuilt pk3s. That's common practice for Doom mods that need the original game, and it's tolerated, but it isn't licensed. So the release is free, says it's unofficial, and needs a legally owned copy of the games (see `release/README.txt`). The tools' source code is MIT-licensed. id's material isn't covered by that licence.

For a build with no id material at all, use the free [Freedoom](https://freedoom.github.io/) IWAD and the newly composed music:

```
python tools/build.py --iwad freedoom2.wad --music procedural --out dist/neon-freedoom.pk3
```
