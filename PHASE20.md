# Phase 20 · Pressing E on the lock

**Measured at `aba872b`.** The player pressed E on the lock switch in
Remastered. The engine's own activation started the uncut `OnActivate`
block of `MOOActivatorDungeonKeyholeScript` (`0151AA8C`). The original
scripts selected the gold key, refused twice, opened the gate once and
then did nothing. No request file took part in an activation.

| Press | Keys before | Result | Gate |
|---|---|---|---|
| 1 | none | message, nothing consumed | closed |
| 2 | silver | message, nothing consumed | closed |
| 3 | gold and silver | gold consumed, silver kept | opens |
| 4 | silver | nothing | stays open |

Between presses 2 and 3 the player walked against the closed gate and
stopped at X 25.6. After press 4 the player walked through to X −1240.7.
"You need a Gold Key to open this lock." appeared in the HUD about one
second after presses 1 and 2, still with the `[NL]` prefix. Nothing
appeared after press 4. Two more presses after `stop` showed no message
and added nothing to the log. An earlier build gave the same four results
in a separate process.

## The connection

**Read.** The activation path in Steam 1.512.105:

| Address | Role |
|---|---|
| `146579020` | `TESObjectREFR::Activate`, stores the activator and sets the activate flag |
| `1465792C7` | runs the script attached to the reference |
| `14694C8A7` to `14694C989` | loads the block's function from a table, calls it and skips the block on zero |
| `148FB9640` | table entry for `OnActivate` (block type 2) |
| `146A11D30` | its function, reports and clears the activate flag |

The classic game's reconstructed source describes the same steps. The
command layout agrees with OBSE64's `GameScript.h`.

[The bridge](src/activation_block.hpp) replaces the function pointer in
that one entry. It changes no game code. The replacement calls the
original function first. If it reports an activation of the lock switch,
the bridge turns the attached block off and runs MOO's event instead.
Every other reference and block passes through unchanged.

The switch still carries the private script from
[Phase 9](PHASE9.md), which would count each press. Its counters stayed at
zero in every sample, so it never ran.

`GetActionRef` is the reference that the engine stored for this activation.
The bridge accepts only the player and checks that the switch is still the
registered form. The event runs synchronously inside the engine's script
runner, on the DataLoaded thread.

Any number of keys and presses is accepted. The latch and the gold count
decide whether the event may consume a key. The key itself still comes
from the lock's model.

## Limits

- `open` and `mykey` still live in process memory. **Derived.** Loading an
  older save after opening leaves the lock open for the script while the
  gate is closed. [Phase 21](PHASE21.md) confirmed and fixed this.
- A `press` row proves an activation by the engine with the player as
  activator. The bridge does not see the key itself. That E caused it
  follows from the test procedure.
- One switch, one gold key type and the player as activator were tested.
  Another activator stops the trial.
- An activation at the engine's nesting limit of five leaves its flag
  pending. The bridge drops it, because the engine can also ask the
  same question in a pass that never runs the block. Not seen in the game.
- After an error or `stop` the lock stays inert until the game exits.
- The thread, nesting and stale-switch checks run only in the Win64
  plugin. The host suite does not cover them.
- The six search arrays still hold one row of test data. MOO's own
  initialization, general event handling and the XP path are missing.
- The lock is a stock switch with MOO's model path in a private overlay.
  No MOO model is loaded.
- The logs are plain text without a signature. The verifier proves that a
  capture is consistent, not where it came from.

## Audit

**Measured.** All 1,899 scripts were checked again. This phase enters no
new script body. It changes who starts the event, so the host totals equal
[Phase 19](PHASE19.md#audit): 34 whole bodies, three fragments, 1,862
scripts without observed body execution, 1,178 offsets and 170,175
dispatches. The report adds four engine activations for `0151AA8C`.

## Reproduce

This procedure needs the plugin built from `aba872b`. Later versions expect
the token of [Phase 21](PHASE21.md#reproduce).

Keep all captures, saves and generated files private. Run the host checks
and prepare a fresh private profile as in
[Phase 19](PHASE19.md#reproduce), with the same overlay and inputs.
Authorize the run with this token instead of `activate19.txt`:

```bash
cp "$pilot/nonce.txt" "$pilot/activate20.txt"
```

Request `build 1871`, load the save and request `inspect`. state.log must
then show `listen`. Request `sample` within ten seconds before and after
each press, facing the lock as the F37 marker does. The verifier allows
0.1 rad, while the game also accepts E at a wider angle. Hold E for about 150 ms.

1. At F37 press E without a key.
2. Take the silver key at F3D and press E at F37.
3. Go to F38 and walk against the closed gate while sampling once per second.
4. Take the gold key at F3C and press E at F37.
5. Wait for the gate and press E at F37 again.
6. Go to F38, walk through the gate while sampling and request `stop`.

```bash
python3 tools/verify_press.py "$pilot" --nonce "$nonce"
./audit-moo.sh --esp "$ESP" --out build/my-press-audit \
  --press "$pilot" --press-nonce "$nonce" --require-press
```

To include retained comparisons, add these options to the
[Phase 19 combined audit](PHASE19.md#reproduce). Use a separate directory
and launch nonce for each capture.

**Measured.** Clang, GCC and ASan/UBSan with leak detection passed, as did 268
Python tests, Ruff and the formatting checks. The Win64 plugin built
and passed its import and export checks. Replaying all retained captures
reproduced the combined report byte for byte. A rebuild of the plugin
differed only in the two changed bytes of its link timestamp. The hashes
of the installed game files and saves were unchanged after both runs.

| Artifact | SHA-256 |
|---|---|
| Combined report | `7ca1477100aa81d06fd30a0edc941ad6b83f4d1d3f95934feb01190697aabf0d` |
| Win64 DLL | `7f94970cca9642aff9d8e16b08ca5f1bef8545c146cd0761373244640217d8af` |
| Keyhole overlay | `ea48ed59e76679ad684427ec34e8c79edcbf2645dc840eeae901e4fc8389ea5b` |
