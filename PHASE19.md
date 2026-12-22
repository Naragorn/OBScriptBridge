# Phase 19 · Original OnActivate and key selection

**Measured at `0bafca1`.** Remastered entered the uncut `OnActivate`
block of `MOOActivatorDungeonKeyholeScript` (`0151AA8C`, 126 bytes).
The original script called MOO's key selector, received the gold key and
passed it to the opener. No key argument came from the test. One lock
switch was activated four times and opened its gate once.

The bridge requested each activation. **Pressing E on the lock does not
start this script yet.** That is the next phase.

## Live trial

The private copy used Steam 1.512.105, OBSE64 0.2.2, bridge version 19,
Windows PID 456, DataLoaded thread 1360, nonce prefix `a1cb6984` and
seed 1871. The player loaded a copy of the Olav's Tap and Tack save.
Only the two supply switches were activated with E.

**Measured.** Every activation read the model of base `000228B7` as
`MOO\Architecture\Event\KeyholeGold.nif`. The selector then returned
gold key `0D000F40`.

| Activation | Gold, silver before | After | `open` before, after | Effect |
|---|---|---|---|---|
| 1 | 0, 0 | 0, 0 | 0, 0 | message |
| 2 | 0, 1 | 0, 1 | 0, 0 | message |
| 3 | 1, 1 | 0, 1 | 0, 1 | gold removed, two PlayGroup calls |
| 4 | 0, 1 | 0, 1 | 1, 1 | none |

A screenshot after activation 2 shows "You need a Gold Key to open this
lock." The closed gate then held the player at X = 25.53469 for five
consecutive samples. The third activation searched seven activators in
the same order as [Phase 18](PHASE18.md#live-trial) and selected gate
`0D000F31`. The fourth selected the gold key again, saw `open` at one and
skipped the opener. Afterwards the player walked from X = 512 through
409.75, 71.24, −225.47, −563.75 and −859.83 to −1198.46.

The stock gate, switch and plate counters stayed idle. The game exited
normally. All installed files and saves recorded before the first launch
kept their hashes, including Plugins.txt, AltarESPMain.esp and the MOO ESP.

**Failed first launch.** One very short E press at the silver switch was
missed, probably between two frames at 15 fps. The next activation request found no
silver key and the bridge stopped with `unexpected activation inventory`.
The run above used a fresh private profile and token, the same DLL and
inputs, and held E for 150 ms.

## Event semantics

**Read.** The script has one `OnActivate` block (type 2) and no filter.
It sets `mykey` from the selector (`01517A98`) with `GetSelf`. While
`open` is zero, it sets `open` from the opener (`01521173`) with
`GetActionRef`, `GetSelf` and `mykey`. The selector therefore also runs
on a lock that is already open.

**Read.** xOBSE keeps script locals per reference. The
[bridge](src/udf.hpp) restores them before the block and stores them
only after it completes. A failed event leaves the previous state in
place. A stored key must bind to a known form when the event resumes.
The bridge supplies the player as `GetActionRef` and the switch as
`GetSelf`. Both commands fail outside an event context.

**Derived.** The selector compares the engine's model path. The stock
switch keeps its FormID and its registered Unreal actor, so the
[private overlay](tools/player_overlay.py) changes only its TES4 model
string to MOO's gold keyhole path. Remastered still displayed the stock
switch. No MOO model is loaded.

## Limits

- `open` and `mykey` live in process memory. Save and load are untested.
- Only the gold keyhole, one switch and the player as activator were tested.
- The six search arrays still hold one row of test data. MOO's own
  initialization, general event handling and the XP path are missing.
- MOO also registers a separate xOBSE `OnActivate` handler (`01540671`)
  for creatures. The bridge does not run it.
- xOBSE skips some activations, limits nesting and disables a script
  after certain errors. The bridge instead stops the trial on an error.
- **Unverified.** Whether Remastered's own activation supplies the same
  context as the classic game has not been tested. There is no new
  classic differential for this event.
- The verifier proves that a capture is consistent with one session and
  the expected inputs. The logs are plain text without a signature, so it
  cannot prove their origin.

## Audit

**Measured.** All 1,899 scripts were checked again. Only the four
involved rows changed: the event, the selector, the opener and the gate
search. The event is the only newly entered body. Live activations are
counted separately from host statements.

| Evidence | Phase 18 | Phase 19 |
|---|---:|---:|
| Original scripts inspected | 1,899 | 1,899 |
| Function headers bound on host | 1,728 | 1,728 |
| Bound with Ref arguments | 1,018 | 1,018 |
| Whole script bodies entered by host | 33 | 34 |
| Other scripts with fragments entered | 3 | 3 |
| Scripts without observed body execution | 1,863 | 1,862 |
| Distinct script and statement offsets | 1,173 | 1,178 |
| Host statement dispatches | 170,069 | 170,175 |

## Reproduce

Use the [local prerequisites](README.md#run-locally) and keep all
captures, saves and generated files private. Run the host checks first.

```bash
./test.sh "$ESP" "$ALTAR"
./audit-moo.sh --esp "$ESP" --out build/my-host-audit
```

Follow the [Phase 18 setup](PHASE18.md#reproduce) in a fresh private
profile. Generate the overlay with the first command below and add both
inputs. Authorize the run with `activate19.txt`. Leave out `play17.txt`
and `effects16.txt`.

```bash
python3 tools/player_overlay.py --esp "$ESP" --altar "$ALTAR" --out "$w/live" --order reverse --keyhole gold
python3 tools/verify_search.py "$pilot" --esp "$ESP"
python3 tools/verify_activate.py "$pilot" --esp "$ESP"
cp "$pilot/nonce.txt" "$pilot/activate19.txt"
```

Repeat the [Phase 17 requests](PHASE17.md#reproduce) with `activate` in
place of `unlock gold`. Check each `sample` for the expected key before
the next activation. After the opening, wait for the gate, request
`sample`, `activate` and `sample` once more at F37 and then walk through.
Do not press E at the lock.

```bash
python3 tools/verify_activate.py "$pilot" --nonce "$nonce"
./audit-moo.sh --esp "$ESP" --out build/my-activate-audit \
  --activate "$pilot" --activate-nonce "$nonce" --require-activate
```

To include retained comparisons, add these three options to the
[Phase 18 combined audit](PHASE18.md#reproduce). Use a separate directory
and launch nonce for each capture.

**Measured.** The Win64 build, import and export checks, Clang and GCC
host suites, ASan/UBSan with leak detection, 253 Python tests, Ruff and
formatting checks passed. Regenerating the inputs and replaying the
captures reproduced the combined report byte for byte.

| Artifact | SHA-256 |
|---|---|
| Combined report | `a744d9fd55555761e0bd199fa0c6864c96daa25a49948253712487616838f03b` |
| Win64 DLL | `05a478d6f53c9aa5a30ef57ab988f557f036f47ade2f68eb7bff7efd671b94c5` |
| Keyhole overlay | `ea48ed59e76679ad684427ec34e8c79edcbf2645dc840eeae901e4fc8389ea5b` |
| Activation input | `f60dd94113f52cd46a60717383afc4d1fc7d0727de4810ce9e662155bbf0716b` |
