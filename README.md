# OBScriptBridge

An experimental OBSE64 plugin runs original
[Maskar's Oblivion Overhaul](https://www.nexusmods.com/oblivion/mods/42780)
5.0.7 bytecode in **Oblivion Remastered**. Supply the original ESP locally.
No game or mod files are distributed here.

To continue this work, start with the [handoff](HANDOFF.md).

**[Phase 22 · All four locks](PHASE22.md)** ran MOO's gold, silver, iron and
bronze locks. Each refused three wrong keys and took exactly one key of its
own kind. An endurance run repeated the opening over many loads.

**[Phase 21 · Saving and loading the lock](PHASE21.md)** made the lock
follow the save. After an older save was loaded, the returned gold key
opened the gate again. A save made after the opening kept the gate open,
also in a new process.

**[Phase 20 · Pressing E on the lock](PHASE20.md)** connected the event to
the engine. The player pressed E on the lock in Remastered and MOO's
original scripts refused without the gold key, opened the gate with it and
did nothing afterwards. The bridge replaces one function pointer in the
engine's script block table and changes no game code.

**[Phase 19 · Original OnActivate](PHASE19.md)** ran the keyhole script's
own event in Remastered. It selected the gold key from the lock's model,
refused twice without it, opened the gate once and did nothing when
repeated. The bridge requested each activation. The host entered 34 whole
bodies and three fragments across 1,899 scripts.

**[Phase 18 · Original gate search](PHASE18.md)** ran MOO's gate lookup
inside the opening function. It examined seven live activators using
GetBaseObject, GetFirstRef and GetNextRef. The player walked through
the selected gate. The test supplies one gold keyhole row
for the six arrays. The host entered 33 whole bodies and three fragments
across 1,899 scripts.

**[Phase 17 · PlayGroup](PHASE17.md)** ran the original opening function
through its return in Remastered. Without the gold key the player stopped
at the closed gate. With both keys the script consumed only gold, animated
the switch and gate, and the player walked through. The private trial
uses the switch's verified parent to find the gate and leaves XP disabled.

**[Phase 16 · RemoveItem and MessageEx](PHASE16.md)** ran the original
opening function six times on the player in Remastered. Four calls showed
the missing key in the HUD. Two consumed one matching key each and reached
PlayGroup. The gate stayed closed. The HUD still shows a `[NL]` prefix.
The host audit entered 32 whole bodies and three fragments across 1,899
scripts. Only the opening function gained executed statements.

**[Phase 15 · Inventory checks](PHASE15.md)** ran the original opening
function on the player in Remastered. It distinguished a missing key,
a wrong key and a matching key in six checks. In a separate trial MOO's
selector supplied the key for 40 checks on loaded containers. Both
trials stopped before messages or key consumption. Across 1,899 scripts
the host entered 32 whole bodies and three fragments.

**[Phase 14 · Object commands on references](PHASE14.md)** ran MOO's
original key selector on eight loaded references in Remastered. The
script made 17 CompareModelPath calls and returned the expected key in
all eight cases. The test used a private overlay at DataLoaded. The host
entered 31 full script bodies and three fragments across 1,899 scripts.

**[Phase 13 · Ref arguments and results](PHASE13.md)** ran six original
functions in Remastered. All 38 calls returned the expected form or number.
The host bound all 1,018 signatures containing a Ref parameter. Across all
1,899 scripts the host entered 30 full bodies and three fragments. Binding
checks only the function header and its local variables.

**[Phase 12 · Compatibility audit](PHASE12.md)** established the baseline
of 24 full bodies and three fragments. Two functions have direct classic
versus Remastered comparisons.

**[Phase 11 · Saving and returning](PHASE11.md)** checks the silver
encounter before and after looting. Two quickloads, a fresh process
and a trip out of the cell preserved the expected actor and inventory
state. Walking into the closed gate and through the open one checked
collision as well as script variables.

**[Phase 10 · Enemies and boss loot](PHASE10.md)** uses the pressure
plate to wake a Lich with six Skeleton Champions or a Lich Lord with
three Skeleton Heroes. The boss carries a healing potion and the key
for the generated gate. Two controlled Undead encounters use MOO's
creature lists and stats with Remastered models and native combat.
[Compare the two encounters and their loot](docs/encounters.svg).

**[Phase 9 · Interactive gates](PHASE9.md)** adds a keyed gate and a
timed two-gate passage to the live room. The player operates a wall
switch with E, spends a matching inventory key and walks through.
The pressure plate opens the way into the room and temporarily blocks
the way back. Two one-use switches supply the keys for this test.
[Compare the two walks and pressure plate timings](docs/gate-trials.svg).

**[Phase 8 · Rooms from live quest arrays](PHASE8.md)** generates a room
inside the running game before the cell loads. Two launches used the same
parked references. Changing the seed moved the junction wall by exactly
512 units in the walk test. [Compare both maps and routes](docs/live-rooms.svg).

**[Phase 7 · A walkable room](PHASE7.md)** turns the verified seed 1871
map into a private ESP using stock Ayleid pieces. In the next game
launch the player crossed the room, passed through the arch, reached
the junction wall and walked back. A quickload restored the exact
saved coordinates. [See the measured route](docs/outpost-walk.svg).

**[Phase 6 · Rooms and keyed gates](PHASE6.md)** runs the original room
builder, split logic and key selection through the digger loop. A seeded
run produces a 5 × 6 side room with seven actor markers, two treasure
markers and a gold keyhole. Four controlled runs each use three diggers
and cover the iron, bronze, silver and gold variants.

**[Phase 5 · Outpost tunnel generator](PHASE5.md)** runs the original
MOO digger loop in the bridge. Starting with one digger and a reproducible
stream of percent draws, MOO picks directions, checks tile keys, writes
stairs and connects levers to gates. A separate model checks all three
grids, including the final red teleporter.

**[Phase 4 · Tunnel and alcove](PHASE4.md)** starts with an empty quest.
The original array block creates three 30×30 grids and six vectors. A
digger writes a path, then the alcove script calls the two functions below
to decide whether the adjacent tiles leave enough room for an event.

| Function | File-local FormID | Compiled bytes |
|---|---|---:|
| MOOOutpostCheckTileEmptyToSidesFunctionScript | 0151BF49 | 294 |
| MOOOutpostCheckTileEmptyFunctionScript | 0151BF4A | 226 |

**Phase 3 result.** Both original functions recovered the expected terrain
and event values after two in-game quickloads and a restart in a fresh
Proton profile. [Save tests and reproduction](PHASE3.md) cover the two
numeric grids and the generated storage quest.

**Phase 2 result.** The [two Remastered runs](PHASE2.md) matched classic
xOBSE on 4,935 regression cases and 12 new tests of mutable arrays. The same
DLL found the test quest at two different load indices. Without the quest
the probe stopped before executing any functions.

**How it works.** The game loads an isolated quest with the original slot
numbers. The bridge places temporary array IDs in native locals. It reads
them through Remastered’s GetQuestVariable and follows each ID to an array
owned by the bridge. Slots return to zero before the arrays are released.

**Scope.** The base test runs the pair at DataLoaded. The optional chain
uses 13 native locals, the generator uses 63 and the room suite uses 90.
The tests cover selected paths through MOO's map and event logic. The
Phase 7 scene is built before launch. The Phase 8 trial assigns transforms
from live grids before the cell loads. Both use twice the original grid pitch.
Phases 9 and 10 translate selected MOO paths to native object scripts in
a private overlay. Phase 10 specializes two spawn and loot paths for
fixed inputs. Its creature overrides affect the entire test session.
The full MOO mod and normal gameplay are absent. The bridge answers one
engine script event for one private switch and installs no general xOBSE
commands. Use disposable profiles and keep test saves separate from player saves.

[Run the script audit](PHASE22.md#reproduce) to get one local result
per FormID, with the first known obstacle, observed host statement offsets
and optional comparisons with retained classic and Remastered evidence.

## Run locally

Use Linux with Bash, Python 3.10+, a C++20 compiler, OpenSSL and its development
headers. On Windows the plugin itself needs the x64 ABI. Use a private test copy
with separate saves and a matching copy of the game. Keep derived input files
outside source control.

### 1. Check the original functions on the host

```bash
export ESP="/absolute/path/to/Maskar's Oblivion Overhaul.esp"
./test.sh "$ESP"
SANITIZE=1 ./test.sh "$ESP"
```

This checks the extractor, interpreter and independent verifier, including a
mutation that changes which neighbors are visited. The host uses simulated
quest slots and checks rollback on failures. The host writes zero for
process, runtime and event. Its output cannot pass game-mode verification.
To test the Phase 9, 10, 14 and 15 overlays, pass the path to Remastered's
`AltarESPMain.esp` as a second argument. Keep its matching `Oblivion.esm`
in the same directory.

### 2. Build the Windows plugin

Use clang-cl, lld-link, a Windows x64 SDK/MSVC winsysroot, GNU objdump and the
official [OBSE64 source](https://github.com/ianpatt/obse64/tree/09bdc6155032c19045feba876886465de0c71743).
Only the public PluginAPI.h is included from that project. Its license notice
is in [THIRD_PARTY.md](THIRD_PARTY.md).

```bash
export OBSE64=/absolute/path/to/obse64
export XWIN=/absolute/path/to/x64-winsysroot
./build-plugin.sh
```

The build produces `build/OBScriptBridge.dll`. Nothing is deployed automatically.
Use OBSE64 0.2.2 for Steam runtime 1.512.105. The plugin checks the runtime version
and the actual executable hash. See [Proton notes](PROTON.md) for the test setup.

### 3. Prepare one run

For all four locks, see [Phase 22](PHASE22.md#reproduce).
For saving and loading the lock, see [Phase 21](PHASE21.md#reproduce).
For pressing E on the lock, see [Phase 20](PHASE20.md#reproduce).
For the original activation event, see [Phase 19](PHASE19.md#reproduce).
For the original gate lookup, see [Phase 18](PHASE18.md#reproduce).
For the complete gold opening path and passage, see [Phase 17](PHASE17.md#reproduce).
For player messages and key consumption, see [Phase 16](PHASE16.md#reproduce).
For read-only container and player tests, see [Phase 15](PHASE15.md#reproduce).
For the original key selector, see [Phase 14](PHASE14.md#reproduce).
For the six Ref probes, see [Phase 13](PHASE13.md#reproduce).
For save and re-entry checks, see [Phase 11](PHASE11.md#reproduce).
For enemies, boss loot and keys, follow [Phase 10](PHASE10.md#reproduce).
For interactive gates alone, follow [Phase 9](PHASE9.md#reproduce). For the
architecture alone, follow [Phase 8](PHASE8.md#reproduce). Both can start
from a clean profile. Use the [room procedure](PHASE6.md#reproduce) for the map probes. Keep
that run's private inputs and results for the [walk test](PHASE7.md#reproduce).
The [generator](PHASE5.md#reproduce) and [chain](PHASE4.md#reproduce)
procedures still work independently.
The instructions below run the base pair. The [save procedure](PHASE3.md)
is a separate test.

For the Linux setup, follow [the Proton procedure](PROTON.md) instead of
the staging commands here. It adds the quest only to the private mount.

For a **disposable full copy** with a separate Data directory and save
profile, point WIN64 to the dedicated test copy's
`OblivionRemastered/Binaries/Win64` directory with OBSE64 already installed.
Start with a **new probe directory**. Move previous evidence out of the way
before another run. The plugin refuses to overwrite a result. The verifier
also rejects a log containing previous launches.

```bash
set -e
export WIN64=/absolute/path/to/test-copy/OblivionRemastered/Binaries/Win64
probe="$WIN64/OBSE/Plugins/OBScriptBridge"
mkdir -p "$WIN64/OBSE/Plugins"
mkdir "$probe"
private=$(mktemp -d)
python3 tools/pilot_fixture.py --esp "$ESP" --out "$private"
cp "$private/pair.bin" "$probe/"
python3 tools/refute.py "$probe" --emit-expanded
nonce=$(openssl rand -hex 16)
printf '%s\n' "$nonce" > "$probe/nonce.txt"
data="$WIN64/../../Content/Dev/ObvData/Data"
test -f "$data/Plugins.txt"
test ! -e "$data/OBScriptBridge.esp"
test ! -L "$data/Plugins.txt"
cp -n "$data/Plugins.txt" "$private/Plugins.before.txt"
python3 tools/quest_fixture.py --esp "$ESP" --out "$private/quest"
cp "$private/quest/OBScriptBridge.esp" "$data/"
sed -e 's/\r$//' -e 's/$/\r/' "$private/Plugins.before.txt" > "$private/Plugins.txt"
printf 'OBScriptBridge.esp\r\n' >> "$private/Plugins.txt"
cp "$private/Plugins.txt" "$data/Plugins.txt"
cp build/OBScriptBridge.dll "$probe.dll"
```

Keep the nonce in your launching shell. Launch the test installation via
the OBSE64 loader with Steam running. Wait for DataLoaded and for
`suite completed` in bridge.log. Check OBSE64's own log for the loaded
plugin. Its message 2 log can stay buffered until shutdown. The bridge records
that message in its callback log and result header. Run the verifier in the
same shell.

```bash
python3 tools/verify_quest.py "$probe" --nonce "$nonce"
```

Verify the independent process and loader logs too. A text file alone
cannot attest which executable produced it. After verification close the test
game and retain the evidence privately. Discard the test copy or restore its
original Plugins.txt, then remove the test ESP, bridge DLL and its same-named
directory. Keep all bytecode private.

### 4. Compare with classic Oblivion

The expanded verifier checks the measured classic return digest automatically.
For a new comparison, use the [classic probe](classic/README.md) with its
private harness. Retain both classic logs, pair.bin and expanded.bin.
Supply the PID from the independent classic launch record.

```bash
python3 tools/compare_live.py "$classic" "$probe" \
  --classic-pid "$classic_pid" --nonce "$nonce"
```

## What executes

* [Extractor](tools/pilot_fixture.py) checks the ESP hash, record lengths,
  reference links, function metadata and the quest script's two array slots.
  Its output contains only metadata and the two untouched compiled bodies.
* [Interpreter](src/vm.cpp) reads block 7, binds arguments to script locals,
  executes assignments and branch skips and evaluates the two expression
  encodings present in the pair. It implements the subset of ar_Size (1767),
  eval (1769), Call (1883) and SetFunctionValue (1884) needed here. Nested
  calls get a fresh frame. No lookup by script name implements a return value.
* [Chain extractor](tools/chain_fixture.py) checks four additional scripts.
  The [chain interpreter](src/chain_vm.cpp) executes the original array
  commands, movement, nested branches and event writes. The [test driver](src/chain.cpp)
  checks initialization, slot restoration and re-entry. A separate
  [graph model](tools/verify_chain.py) predicts the results.
* [Generator extraction](tools/generator_fixture.py) verifies the tile
  setup, event assignments, quest fields and reference links. The
  [generator driver](src/generator.cpp) supplies the initial digger and
  draw inputs. The [independent verifier](tools/verify_generator.py)
  predicts the route and compares each populated map coordinate.
* [Room extraction](tools/rooms_fixture.py) checks eleven more functions.
  The [room driver](src/rooms.cpp) includes deterministic and seeded
  inputs. The [room model](tools/verify_rooms.py) checks digger order,
  room fit, tile masks and the final plate, keyhole, gate, actor and
  treasure events at their recorded coordinates.
* [Scene builder](tools/world_fixture.py) converts verified tiles to
  base-game references. The [route verifier](tools/verify_world.py)
  checks the loaded scene against a new room trace and the read-only
  [player samples](src/position.hpp) against the route.
* [Live generation](src/world_generation.hpp) executes a fresh scheduler
  transaction. The [planner](src/world_plan.hpp) maps its grids to stock
  pieces and the [game adapter](src/world_native.hpp) places them in the
  [parked pool](tools/pool_fixture.py). The [independent verifier](tools/verify_dynamic.py)
  predicts the transforms and checks the measured route.
* [Encounter selection](tools/encounter_rules.py) resolves creatures
  and loot from the local lists. [Placement](src/encounter_place.hpp)
  uses the actual quest events. The [encounter verifier](tools/verify_encounter.py)
  checks the actors, plate stages, inventory transfer and gate passage.
* [Native adapter](src/quest_native.cpp) checks the active plugin, quest,
  attached script, variable definitions and associated live records. Each
  getter result must agree with the live record. See [layout evidence](QUEST_NATIVE.md).
* [Arrays](src/arrays.hpp) hold separate IDs for the parent and each numeric
  row. The [live probes](src/live.hpp) change individual cells and rebind the
  same slots to different arrays while keeping the function inputs fixed.
* [Suite](src/suite.cpp) checks the exact combined input hash, computes each
  answer before reading its prediction and records every nested coordinate.
  [Plugin](src/plugin.cpp) runs the suite once in the DataLoaded callback.
  The opt-in [trial](src/game_trial.cpp) checks for requests once a second
  on the same thread. Normal runs register no timer.
* [Independent checks](tools/refute.py) model occupied cells as a set and
  verify the full trace. The 4,935-case suite includes all 256 combinations
  of terrain and event occupancy on the four neighbors for each direction,
  square grids of side 1 through 5, and out-of-bounds inputs. The 226-case
  base suite is separate. The two suites overlap.

**Limits.** These packed numeric grids are square, up to 30 by 30. Each
registry lasts for one transaction or test suite. Only numeric grid data
and shared roots persist in the Phase 3 test. The generator handles
integer-keyed maps, key membership and bounded numeric array resizing.
General map operations and reference counting are unavailable. Direction
zero selects the inner function directly. The caller accepts 1, 2, 4 and 8.
The base decoder supports the pair's single-level branches and integer
expressions. The chain adds bounded nested branches and fixed reference
layouts. It evaluates both operands of the pure
array comparison. It does not provide general xOBSE short-circuit semantics,
strings, general serialization, event management, arbitrary bytecode loading or a
complete security boundary for untrusted scripts. The game probe is pinned
to the exact inputs and executable. See [Phase 2](PHASE2.md) and the [Phase 1 baseline](EVIDENCE.md).
