# Smoke test: start UZDoom with the mod, save a log and screenshots of the game window.
#
#   powershell -File tools/launch_test.ps1 -Tour            # MAP01 tour: start view, monsters, sky, weapon
#   powershell -File tools/launch_test.ps1 -Map MAP15 -Tour
#   powershell -File tools/launch_test.ps1 -NoMod -Tour     # same tour without the mod, for comparison
#   powershell -File tools/launch_test.ps1 -Iwad doom.wad -Tour   # DOOM 1 (E1M1, dist/neon-doom1.pk3)
#
# Notes on UZDoom 5:
#  - "+cmd" arguments all run during startup, so "+wait" can't delay them; the -Tour harness
#    (tools/test_harness, a test-only pk3) drives the scenes in game time instead.
#  - "+logfile name" is written as "log-name.txt" in the working directory (build/).
#  - The game is closed with a normal window close so the log is flushed.
param(
    [string]$Map = "",           # default: MAP01, or E1M1 for doom.wad
    [string]$Iwad = "doom2.wad",
    [string]$Pk3 = "",           # default: the build output for that IWAD
    [string]$Tag = "test",
    [switch]$Tour,
    [switch]$NoMod,
    [double]$StartupSec = 2.5,   # time from the window appearing until the map is running
    [double]$SceneSec = 6,       # must match SCENE in tools/test_harness/ZSCRIPT.zs
    [int]$Scenes = 4,
    [string]$Extra = ""
)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$stem = [System.IO.Path]::GetFileNameWithoutExtension($Iwad).ToLower()
if (-not $Map) { $Map = if ($stem -eq "doom") { "E1M1" } else { "MAP01" } }
if (-not $Pk3) {
    $Pk3 = switch ($stem) { "doom2" { "dist\neon-doom.pk3" } "doom" { "dist\neon-doom1.pk3" } default { "dist\neon-$stem.pk3" } }
}
$exe = Join-Path $root "engine\uzdoom\uzdoom.exe"
$build = Join-Path $root "build"
$shots = Join-Path $build "shots"
New-Item -ItemType Directory -Force $shots | Out-Null
$log = Join-Path $build "log-$Tag.txt"
if (Test-Path $log) { Remove-Item $log }
Get-ChildItem $shots -Filter "$Tag-*.png" -ErrorAction SilentlyContinue | Remove-Item

$argList = @(
    "-iwad", (Join-Path $root $Iwad),
    "-config", (Join-Path $root "engine\test-config.ini"),
    "-width", "1280", "-height", "720", "-nostartup",
    "+vid_fullscreen", "0",
    "+logfile", $Tag,
    "+gl_bloom", "1",
    "+map", $Map
)
$files = @()
if (-not $NoMod) { $files += (Join-Path $root $Pk3) }
if ($Tour) {
    $harness = Join-Path $build "test-harness.pk3"
    if (Test-Path $harness) { Remove-Item $harness }
    $tmpZip = "$harness.zip"
    Compress-Archive -Path (Join-Path $PSScriptRoot "test_harness\*") -DestinationPath $tmpZip -Force
    Move-Item $tmpZip $harness
    $files += $harness
}
if ($files.Count) { $argList += @("-file") + $files }
if ($Extra) { $argList += ($Extra -split ' ') }

Add-Type -AssemblyName System.Drawing
Add-Type @"
using System;
using System.Runtime.InteropServices;
public static class Win {
    [StructLayout(LayoutKind.Sequential)] public struct RECT { public int L, T, R, B; }
    [StructLayout(LayoutKind.Sequential)] public struct POINT { public int X, Y; }
    [DllImport("user32.dll")] public static extern bool GetClientRect(IntPtr h, out RECT r);
    [DllImport("user32.dll")] public static extern bool ClientToScreen(IntPtr h, ref POINT p);
    [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
    [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
}
"@
# real pixel coordinates on scaled displays (otherwise the capture rectangle is offset)
[Win]::SetProcessDPIAware() | Out-Null

function Save-GameWindow($proc, $path) {
    $proc.Refresh()
    $h = $proc.MainWindowHandle
    if ($h -eq [IntPtr]::Zero) { "  (no window yet for $path)"; return }
    # Only ever capture the game itself: if another window stays in front, skip this shot.
    $front = $false
    for ($k = 0; $k -lt 6 -and -not $front; $k++) {
        [Win]::SetForegroundWindow($h) | Out-Null
        Start-Sleep -Milliseconds 250
        $front = ([Win]::GetForegroundWindow() -eq $h)
    }
    if (-not $front) { "  skipped $(Split-Path -Leaf $path): game window is not in front"; return }
    Start-Sleep -Milliseconds 150
    $r = New-Object Win+RECT; [Win]::GetClientRect($h, [ref]$r) | Out-Null
    $pt = New-Object Win+POINT; [Win]::ClientToScreen($h, [ref]$pt) | Out-Null
    $w = $r.R - $r.L; $hgt = $r.B - $r.T
    if ($w -le 0 -or $hgt -le 0) { "  (window has no size)"; return }
    $bmp = New-Object System.Drawing.Bitmap $w, $hgt
    $g = [System.Drawing.Graphics]::FromImage($bmp)
    $g.CopyFromScreen($pt.X, $pt.Y, 0, 0, $bmp.Size)
    $bmp.Save($path, [System.Drawing.Imaging.ImageFormat]::Png)
    $g.Dispose(); $bmp.Dispose()
    "  captured $(Split-Path -Leaf $path)"
}

$p = Start-Process -FilePath $exe -WorkingDirectory $build -ArgumentList $argList -PassThru
# start the scene clock when the game window appears (load time varies)
$deadline = (Get-Date).AddSeconds(30)
do { Start-Sleep -Milliseconds 200; $p.Refresh() } while ($p.MainWindowHandle -eq [IntPtr]::Zero -and -not $p.HasExited -and (Get-Date) -lt $deadline)
$t0 = Get-Date
$n = if ($Tour) { $Scenes } else { 1 }
for ($i = 0; $i -lt $n; $i++) {
    $at = $StartupSec + $SceneSec * $i + $SceneSec * 0.6
    $wait = $at - ((Get-Date) - $t0).TotalSeconds
    if ($wait -gt 0) { if ($p.WaitForExit([int]($wait * 1000))) { "game exited early"; break } }
    Save-GameWindow $p (Join-Path $shots ("{0}-{1}.png" -f $Tag, ($i + 1)))
}
if (-not $p.HasExited) {
    $p.CloseMainWindow() | Out-Null
    if (-not $p.WaitForExit(10000)) { Stop-Process -Id $p.Id -Force; "had to force-kill (log may be empty)" }
}
"exit code: $($p.ExitCode)"
if (Test-Path $log) { "log: $log" } else { "no log written" }
