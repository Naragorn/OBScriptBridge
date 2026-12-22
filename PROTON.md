# Private Proton run

This is a one-shot test on the Steam installation of Oblivion Remastered 1.512.105.0
(build 19115871). Use a logged-in Steam session with access to the game, Linux,
Gamescope, Bubblewrap, xdotool, the Steam Linux Runtime 4 and compatible Proton. Allow for
first-start shader compilation. This procedure leaves the installed game directory
and the player's prefix untouched. Keep the game, MOO inputs and OBSE64 binaries
local. The full MOO plugin is never added to the Remastered load order.

## Build the upstream loader and core

The Linux test used a private build of the [upstream OBSE64 source](https://github.com/ianpatt/obse64/tree/09bdc6155032c19045feba876886465de0c71743)
at commit `09bdc6155032c19045feba876886465de0c71743`, version 0.2.2.
Use both binaries from that build. Source files and trust checks remain unchanged.
The stock loader explicitly supports local builds in
[SigCheck.cpp](https://github.com/ianpatt/obse64/blob/09bdc6155032c19045feba876886465de0c71743/obse64_loader/SigCheck.cpp).
The locally built binaries are unsigned. Do not distribute them.

The following Bash commands expect a local x64 xwin SDK, clang-cl, lld-link,
CMake, Ninja and Git. Run from the bridge repository root with its Win64 plugin
already built.

```bash
set -euo pipefail
w=$(mktemp -d /tmp/obscriptbridge.XXXXXXXX)
sdk="$HOME/tools/xwin-x64"
git clone https://github.com/ianpatt/obse64.git "$w/source"
git -C "$w/source" checkout --detach 09bdc6155032c19045feba876886465de0c71743
cat > "$w/no-lto.cmake" <<'CMAKE'
if(PROJECT_NAME STREQUAL "umbrella")
  cmake_language(DEFER CALL set_target_properties obse64 obse64_loader obse64_common
                 PROPERTIES INTERPROCEDURAL_OPTIMIZATION OFF)
endif()
CMAKE
CXXFLAGS='-Wno-invalid-token-paste -Wno-c++11-narrowing' \
  cmake -B "$w/build" -S "$w/source" -G Ninja --toolchain "$PWD/cmake/x64.cmake" \
    -DXWIN="$sdk" -DCMAKE_BUILD_TYPE=Release \
    -DCMAKE_PROJECT_INCLUDE="$w/no-lto.cmake"
for lib in Shlwapi Version Wintrust Crypt32; do
  target=$(find "$sdk/Windows Kits" -ipath "*/um/x64/$lib.lib" -print -quit)
  test -n "$target"
  ln -s "$target" "$w/build/$lib.lib"
done
cmake --build "$w/build" --parallel 8
```

With the default ThinLTO cross-build, the bridge loaded but startup stopped before
the DataLoaded message. The Wine fault log showed a read at 0x08FBA4A0, the
unrelocated command table RVA. With interprocedural optimization off, objdump
showed `.CRT$XCL` in Relocation.cpp.obj and `.CRT$XCU` in GameScript.cpp.obj
and OBSE64 reached its initialization-complete log. This is specific to the tested
cross-build. The source checkout stays clean.

## Stage a clean session

Use a clean Remastered installation. This example assumes a standard Steam
library. Set `CURSOR_PNG` to a small local cursor PNG such as an
8×8 transparent image. A private X11 socket directory avoids
the Gamescope socket ownership error in a user namespace.

```bash
steam="$HOME/.local/share/Steam"
game="$steam/steamapps/common/Oblivion Remastered"
bin="$w/game/OblivionRemastered/Binaries/Win64"
pilot="$bin/OBSE/Plugins/OBScriptBridge"
mkdir -p "$w/game/Engine" "$w/game/OblivionRemastered"/{Binaries,Content,Plugins}
mkdir -p "$w"/{compat,cache,slr-var,x11}
chmod 1777 "$w/x11"
touch "$w/runtime-ref"
cp "$CURSOR_PNG" "$w/cursor.png"
cp -a "$game/OblivionRemastered.exe" "$w/game/"
cp -a "$game/OblivionRemastered/Binaries/Win64" "$w/game/OblivionRemastered/Binaries/"
test ! -e "$bin/OBSE"
cp "$w/build/obse64_loader/obse64_loader.exe" "$w/build/obse64/obse64_1_512_105.dll" "$bin/"
mkdir -p "$pilot"
cp build/OBScriptBridge.dll "$pilot.dll"
python3 tools/pilot_fixture.py --esp "$steam/steamapps/common/Oblivion/Data/Maskar's Oblivion Overhaul.esp" --out "$w/input"
cp "$w/input/pair.bin" "$pilot/"
python3 tools/refute.py "$pilot" --emit-expanded
nonce=$(openssl rand -hex 16)
printf '%s\n' "$nonce" > "$pilot/nonce.txt"
test ! -e "$pilot/result.txt"
test ! -e "$pilot/bridge.log"
sha256sum "$bin"/*Shipping.exe "$bin"/obse64* "$pilot.dll" "$pilot"/*.bin
```

## Supply the private quest

The test uses the installed Data files read-only. Inside Bubblewrap the game
sees a temporary Data directory containing the original entries, a private
Plugins.txt and the newly generated test ESP. Keep saving disabled for
this baseline run. For [Phase 4](PHASE4.md#reproduce), add `--chain` to
quest generation and stage the additional bytecode before launch.
For [Phase 5](PHASE5.md#reproduce), select `--generator` and stage the
chain and generator bytecode. Use `verify_generator.py` after DataLoaded.
For [Phase 6](PHASE6.md#reproduce), select `--rooms`, stage all three
sets of bytecode and use `verify_rooms.py` after DataLoaded.
For [Phase 7](PHASE7.md#reproduce), keep the complete Phase 6 probe
directory, generate a scene for a fresh launch, and arm the position
trial. Only use a disposable save in the private prefix.
For [Phase 8](PHASE8.md#reproduce), generate a parked pool instead,
stage the same bytecode and submit the seed after the trial is ready
and before loading a disposable save.
For [Phase 9](PHASE9.md#reproduce), replace that pool with the interactive
fixture from `gate_fixture.py`. It changes the scripts attached to two
stock activators. Use a fresh private profile and keep test saves isolated.
For [Phase 10](PHASE10.md#reproduce), generate a separate encounter ESP
for each seed. It also overrides two stock creature bases and the host
cell's path grid. Keep both the overlay and all saves disposable.
For [Phase 14](PHASE14.md#reproduce), replace the quest generator below
with the model overlay generator and stage all five extra bytecode
packages. Stop after DataLoaded. These references have no Unreal actor
mappings. Do not start a game or load a save with that overlay.
[Phase 15](PHASE15.md#reproduce) uses two isolated profiles. Close
the inventory overlay at DataLoaded. Only the separate player overlay
supports the copied-save trial.
[Phase 16](PHASE16.md#reproduce) uses that player overlay in a fresh
profile. The extra `effects16.txt` token enables a separate sequence that
consumes two keys in the copied game. Keep the token out of read-only trials.
[Phase 17](PHASE17.md#reproduce) uses the player overlay with a fresh
`play17.txt` token and no `effects16.txt`. It checks actual passage through
the gate. Activate only the supplies and leave the lock to the bridge.
[Phase 18](PHASE18.md#reproduce) repeats that trial with the ordered
player overlay and the original search.bin input. Use a fresh launch
nonce and keep the evidence separate from Phase 17.
[Phase 19](PHASE19.md#reproduce) uses the `--keyhole gold` overlay with
activate.bin and a fresh `activate19.txt` token, without `play17.txt`.
[Phase 20](PHASE20.md#reproduce) uses the same inputs with a fresh
`activate20.txt` token instead. Press E at the lock yourself.
At 15 frames per second hold E for about 150 ms. A shorter press was missed.
[Phase 21](PHASE21.md#reproduce) uses `activate21.txt` and two profiles. The
second one starts with only the quicksave from the first.
Hold F5 just as long and check that the save file changed.
[Phase 22](PHASE22.md#reproduce) uses `activate22.txt` with a `--lock` overlay,
one fresh profile per lock kind. Run the copies one after another. gamescope
writes every screenshot to `/tmp/gamescope.png`, so two copies collide.
The separate [Phase 3 procedure](PHASE3.md) uses the
`--storage` option, fresh private saves and a one-time trial token.

```bash
data=OblivionRemastered/Content/Dev/ObvData/Data
esp="$steam/steamapps/common/Oblivion/Data/Maskar's Oblivion Overhaul.esp"
python3 tools/quest_fixture.py --esp "$esp" --out "$w/live"
test ! -e "$game/$data/OBScriptBridge.esp"
python3 - "$game/$data/Plugins.txt" "$w/live/Plugins.txt" <<'PYTHON'
import sys
from pathlib import Path
source, target = map(Path, sys.argv[1:])
lines = source.read_bytes().splitlines()
entry = b"OBScriptBridge.esp"
assert entry.lower() not in [line.strip().lower() for line in lines]
lines.append(entry)
target.write_bytes(b"\r\n".join(lines) + b"\r\n")
PYTHON
overlay=(--tmpfs "$w/game/$data")
for src in "$game/$data"/*; do
  name=${src##*/}
  [[ "$name" != Plugins.txt ]] || continue
  overlay+=(--ro-bind "$src" "$w/game/$data/$name")
done
for name in Plugins.txt OBScriptBridge.esp; do
  overlay+=(--ro-bind "$w/live/$name" "$w/game/$data/$name")
done
overlay+=(--remount-ro "$w/game/$data")
sha256sum "$w/live/"*
```

This reproduces the position used in p2a. For p2b, replace `lines.append(entry)`
with `lines.insert(lines.index(b"AltarESPMain.esp"), entry)` in a fresh run.
For the absent-quest control set `overlay=()` immediately before launch.
That run should stop at `test plugin not loaded` after DataLoaded, leaving
native.txt empty and producing no result.txt or quest.txt.

## Launch and verify

Check the installed runtime branch before using the example. The local Steam
Runtime 4 selected `steamrt4_platform_4.0.20261110.268882`. If it changes, replace
that path with the active version's `files/.ref`. The writable bind is for a
private lock file. Without it this runtime refused to start on a read-only mount.

```bash
slr="$steam/steamapps/common/SteamLinuxRuntime_4"
proton=/usr/share/steam/compatibilitytools.d/proton-cachyos-slr/proton
ref="$slr/steamrt4_platform_4.0.20261110.268882/files/.ref"
test -f "$ref"
(
  export STEAM_COMPAT_CLIENT_INSTALL_PATH="$steam"
  export STEAM_COMPAT_DATA_PATH="$w/compat"
  export STEAM_COMPAT_INSTALL_PATH="$w/game"
  export SteamAppId=2623190 SteamGameId=2623190
  export XDG_CACHE_HOME="$w/cache" VKD3D_SHADER_CACHE_PATH="$w/cache"
  export PRESSURE_VESSEL_VARIABLE_DIR="$w/slr-var"
  export PRESSURE_VESSEL_FILESYSTEMS_RW="$w"
  export PROTON_LOG=1 PROTON_LOG_DIR="$w"
  cd "$bin"
  exec timeout -k 8 900 bwrap --ro-bind / / --dev-bind /dev /dev --proc /proc \
    --bind /tmp /tmp --bind "$w/x11" /tmp/.X11-unix \
    --bind "$XDG_RUNTIME_DIR" "$XDG_RUNTIME_DIR" \
    --ro-bind "$game/Engine" "$w/game/Engine" \
    --ro-bind "$game/OblivionRemastered/Content" "$w/game/OblivionRemastered/Content" \
    "${overlay[@]}" --ro-bind "$game/OblivionRemastered/Plugins" "$w/game/OblivionRemastered/Plugins" \
    --bind "$w/runtime-ref" "$ref" --die-with-parent --chdir "$bin" -- \
    gamescope --backend headless -W 1280 -H 720 -w 1280 -h 720 -r 60 --framerate-limit 15 \
      --cursor "$w/cursor.png" -- "$slr/_v2-entry-point" --verb=waitforexitandrun -- \
      "$proton" waitforexitandrun "$bin/obse64_loader.exe" -waitforclose
) > "$w/launch.log" 2>&1 &
session=$!
```

Gamescope exiting zero is insufficient evidence. Watch for `suite completed`
in `$pilot/bridge.log`. The listener is invoked when the game reports its form
data loaded. Cold shader compilation can take several minutes before this point.

```bash
logs="$w/compat/pfx/drive_c/users/steamuser/Documents/My Games/Oblivion Remastered/OBSE/Logs"
cat "$logs/obse64.txt" "$pilot/bridge.log"
grep -Ei 'Loaded .*OblivionRemastered-Win64-Shipping.exe|Loaded .*obse64_1_512_105.dll|Loaded .*OBScriptBridge.dll' "$w"/steam-2623190*.log
head -1 "$pilot/result.txt"
tail -1 "$pilot/result.txt"
cat "$pilot/native.txt" "$pilot/quest.txt"
python3 tools/verify_quest.py "$pilot" --nonce "$nonce"
```

Check OBSE64's version and registration. Compare the Wine process ID
(hexadecimal in the Proton trace) to the decimal Windows ID recorded by the
bridge. The bridge records type 2 delivery in its own log and result header.
OBSE64's separate diagnostic log can stay buffered until game shutdown.
Inspect it again after exit and keep all the logs before another launch.

## Close only the private game

After verification, request a normal window close on the private X11 display.
The checks below require one focused window and a process in the test mirror.
If these checks fail, inspect the private session before intervening. The
900-second limit is a fallback and a timeout is an abnormal exit.

```bash
display=$(sed -n 's/.*Starting Xwayland on :\([0-9][0-9]*\).*/\1/p' "$w/launch.log" | tail -1)
test -n "$display"
test -S "$w/x11/X$display"
bwrap --ro-bind / / --dev-bind /dev /dev --proc /proc \
  --bind "$w/x11" /tmp/.X11-unix --setenv DISPLAY ":$display" -- \
  bash -eu -c '
    win=$(xdotool search --onlyvisible --name "^The Elder Scrolls IV: Oblivion Remastered *$")
    [[ $win =~ ^[0-9]+$ ]]
    pid=$(xdotool getwindowpid "$win")
    bin=$1
    grep -zFxq "Z:${bin//\//\\}\\OblivionRemastered-Win64-Shipping.exe" "/proc/$pid/cmdline"
    test "$(xdotool getwindowfocus)" = "$win"
    xdotool key --window "$win" alt+F4
  ' _ "$bin"
wait "$session"
cat "$logs/obse64_loader.txt" "$logs/obse64.txt"
grep -F 'sending message type 2 to plugin 1' "$logs/obse64.txt"
```

During Phase 1 the game reached the initial brightness screen. Sending
`WM_DELETE_WINDOW` alone left it open. The scoped Alt+F4 above closed it and
the launcher exited with status 0. Only after exit did OBSE64's own log show
the type 2 message sent to plugin 1, the bridge's registered handle.
