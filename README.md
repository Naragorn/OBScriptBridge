# OBScriptBridge

A small experiment in running original Oblivion script bytecode inside
**Oblivion Remastered**. An OBSE64 plugin runs two functions from
[Maskar's Oblivion Overhaul](https://www.nexusmods.com/oblivion/mods/42780)
5.0.7 once on the game's `DataLoaded` message. You supply the original ESP
locally. No game or mod files are distributed here.

| Function | File-local FormID | Compiled bytes |
|---|---|---:|
| MOOOutpostCheckTileEmptyToSidesFunctionScript | 0151BF49 | 294 |
| MOOOutpostCheckTileEmptyFunctionScript | 0151BF4A | 226 |

**Result.** In the [recorded runs](EVIDENCE.md), all 4,935 return values
agreed with classic Oblivion running the original MOO plugin under xOBSE.
The bridge's 6,772 nested calls matched an independent model. The classic
probe recorded only top-level return values.

**Scope.** The plugin reads unmodified SCDA payloads through its own interpreter
in the game process. Two test grids stand in for quest arrays. The plugin does
not install MOO, alter game state, hook the native scripting VM, add commands
to OBSE64, or persist anything in saves. No gameplay or UI feature is enabled.
This is a research probe for one pair of functions on one Steam build.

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
mutation that changes which neighbors are visited. The host writes zero for
process, runtime and event. Its output cannot pass game-mode verification.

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

Point WIN64 to the dedicated test copy's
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
cp build/OBScriptBridge.dll "$probe.dll"
```

Keep the nonce in your launching shell. Launch the test installation via
the OBSE64 loader with Steam running. Wait for DataLoaded and for
`suite completed` in bridge.log. Check OBSE64's own log for the loaded
plugin. Its message 2 log can stay buffered until shutdown. The bridge records
that message in its callback log and result header. Run the verifier in the
same shell.

```bash
python3 tools/refute.py "$probe" --expanded --plugin-log --nonce "$nonce"
```

Verify the independent process and loader logs too. A text file alone
cannot attest which executable produced it. To remove the probe, close the
test game and remove only the DLL and its same-named data directory. Keep
the derived bytecode private, including the temporary directory above.

### 4. Compare with classic Oblivion

The expanded verifier checks the measured classic return digest automatically.
For a new comparison, use the [classic probe](classic/README.md) with its
private harness. Retain the classic log, pair.bin and expanded.bin.
Supply the PID from the independent classic launch record.

```bash
python3 tools/compare_classic.py "$classic/MooClassicResults.txt" "$probe" \
  --classic-inputs "$classic" --classic-pid "$classic_pid" --nonce "$nonce"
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
* [Suite](src/suite.cpp) checks the exact combined input hash, computes each
  answer before reading its prediction and records every nested coordinate.
  [Plugin](src/plugin.cpp) runs the suite once in the DataLoaded callback.
  There is no per-frame work.
* [Independent checks](tools/refute.py) model occupied cells as a set and
  verify the full trace. The 4,935-case suite includes all 256 combinations
  of terrain and event occupancy on the four neighbors for each direction,
  square grids of side 1 through 5, and out-of-bounds inputs. The 226-case
  base suite is separate. The two suites overlap.

**Limits.** Inputs are binary occupancy, not general array values. Direction
zero selects the inner function directly. The caller accepts 1, 2, 4 and 8.
The decoder supports this pair's single-level branches, integer expressions
and single reference per function. It evaluates both operands of the pure
array comparison. It does not provide general xOBSE short-circuit semantics,
strings, serialization, event management, arbitrary bytecode loading or a
complete security boundary for untrusted scripts. The game probe is pinned
to the exact pair and executable. See [evidence](EVIDENCE.md) for the runs.
