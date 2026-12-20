# Classic xOBSE reference probe

This optional, one-shot x86 test runs the two actual function scripts loaded by
classic Oblivion 1.2.0416, xOBSE 22.13 and MOO 5.0.7. It requires a **private
OBVR harness**, a disposable game mirror with a separate Proton prefix, and a
compatible save. The harness and save are external dependencies. Never install
the probe into a player's game. Keep every generated file private.

## Build and test

On Linux, set `CLASSIC_GAME` to the absolute path of the tested Steam classic
installation. Set `XWIN_X86` to the x86 xwin SDK root (default `$HOME/tools/xwin`).
The default MOO file is under the game's Data directory. `MOO_ESP` overrides its
path for extraction only. Use Clang, clang-cl, lld-link, binutils and Python 3.10+.
Run from the bridge repository root.

```bash
set -euo pipefail
export BRIDGE="$PWD"
CLASSIC_WORK=$(mktemp -d)
export CLASSIC_WORK
bash classic/build.sh
```

The build pins the local executable in `prepare.py`, MOO in the extractor,
and both test inputs in `pin.sha256`. It generates a private instruction guard,
tests mask indexing, rejection of malformed inputs and restoration after an
early return, then builds the probe. The game used for the test had the
large-address-aware flag enabled. Other executable hashes are rejected.

## Run only in the isolated slot

Set `OBVR_ROOT` to the private harness checkout with its stand-in runtime built.
Its existing setup must load the same game and MOO data as the build. Set
`CLASSIC_SAVE` to the harness save stem if different. The game and save never
belong in this repository. This logic test uses no profiler or timing data.
Respect the harness locks and avoid simultaneous runs with Remastered.

```bash
cd "$CLASSIC_WORK"
sha256sum --check "$BRIDGE/classic/pin.sha256"
python3 -B "$OBVR_ROOT/tools/hand-script-run.py" "$BRIDGE/classic/classic-logic.txt" \
    --headless --no-steamvr --parallel --light --lock-wait 0 \
    --save "${CLASSIC_SAVE:-OBVRHarnessMOO}" --artifact-root "$PWD/runs" \
    --plugin "$PWD/MooClassic.dll" --plugin "$PWD/pair.bin" --plugin "$PWD/expanded.bin"
```

Check the new `runs/classic-logic/*/summary.md` for PASS and the slot number.
Before the mirror is reused, set `SLOT` to that number. Set `REMASTERED_PROOF`
to a complete expanded Remastered run directory and `REMASTERED_NONCE` to its
independently retained launch nonce.

```bash
game="$HOME/.local/share/obvr-harness/slot-${SLOT}/game"
plugins="$game/Data/OBSE/Plugins"
cmp "$plugins/MooClassic.dll" MooClassic.dll
cmp "$plugins/pair.bin" pair.bin
cmp "$plugins/expanded.bin" expanded.bin
cp "$game/obse.log" "$plugins/MooClassicResults.txt" "$plugins/MooClassicLive.txt" .
grep -i 'MooClassic.*loaded correctly' obse.log
# Set CLASSIC_PID to the Windows process ID of this classic session.
python3 -B "$BRIDGE/tools/compare_live.py" "$PWD" "$REMASTERED_PROOF" \
    --classic-pid "$CLASSIC_PID" \
    --nonce "$REMASTERED_NONCE"
```

The probe runs the 4,935-case regression before the 12 mutable array tests.
It restores the two original quest values after each group. In the new group
it checks the two changed cells, the selected IDs and xOBSE lookup before
and after every call. The game must finish this synchronous callback without
saving. The temporary arrays are used only during the callback.

## Evidence and limits

- **Read** in the local executable at `0x0046B250`. The PE text section starts at
  `0x00401000` and file offset `0x400`. The guard checks the first 15 bytes of
  the form lookup routine. The address also appears in
  [xOBSE GameAPI.cpp](https://github.com/llde/xOBSE/blob/99930e168e73843f412dcd3fdfae8a04f4d3bbad/obse/obse/GameAPI.cpp#L110).
- **Derived** from [xOBSE interface declarations](https://github.com/llde/xOBSE/blob/99930e168e73843f412dcd3fdfae8a04f4d3bbad/obse/obse/PluginAPI.h)
  and its Script, GameForms and GameAPI headers. The probe checks the slot path,
  both loaded bytecode payloads, references and arities. On a successful
  PostLoadGame callback it temporarily replaces two live quest variables with
  xOBSE arrays, calls through the xOBSE script interface, and restores both
  values before returning. Normal returns include error paths. A process crash
  cannot guarantee restoration, hence the disposable slot and no saving.
- **Measured** in run `20261220-144207-slot1`. All 4,152 outer and 783 direct
  tile results matched the expanded Remastered trace. The classic log records
  top-level returns only. This comparison does not verify classic nested traces,
  other MOO scripts, world integration, saving or performance.
- **Measured** in [Phase 2](../PHASE2.md), run `20261220-145643-slot1`.
  The same two scripts matched both Remastered runs on all regression
  cases and all 12 new tests. The identifiers assigned by the two runtimes
  differ. The verifier checks consistent mappings between the four arrays.
