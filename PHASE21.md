# Phase 21 · Saving and loading the lock

**Measured at `2466c54`.** The state of MOO's gold lock now follows the
save. After an older save was loaded, the lock was closed again and the
returned key opened it a second time. A save made after the opening kept
the gate open, also in a new process. The player pressed E for every
activation.

First process:

| Press | Situation | Keys before | Result | Gate afterwards |
|---|---|---|---|---|
| 1, 2 | new room | none | message, nothing consumed | closed |
| | **save A** | gold and silver | | closed |
| 3 | | gold and silver | gold consumed, silver kept | opens |
| 4 | | silver | nothing | stays open |
| | **load A** | gold and silver again | | closed |
| 5 | after load A | gold and silver | gold consumed, silver kept | opens |
| | **save B** | silver | | open |
| 6 | | silver | nothing | stays open |
| | **load B** | silver | | open |
| 7 | after load B | silver | nothing | stays open |

Second process, started from save B:

| Press | Situation | Keys before | Result | Gate afterwards |
|---|---|---|---|---|
| 1 | after the cold load | silver | nothing | stays open |
| 2 | after leaving the cell and returning | silver | nothing | stays open |

The player walked through the open gate after press 4, after press 6 and
after the cold load. After load A the player walked against the closed gate
and stopped at X 25.6.

## The fault

**Measured** with the Phase 20 plugin. The player opened the gate, walked
through and loaded the save from before the opening. Both keys were back
and the gate was closed. Pressing E did nothing, and the player stopped at
the gate with the gold key in the inventory. **Derived.** Only a restart of
the game would have reset the lock.

The cause was `open`, the variable that MOO's script sets after the
opening. The bridge kept it in process memory, which a load does not touch.
The opposite case follows from the same cause. **Derived.** After a restart
with a save from after the opening, the script would have taken the lock
for closed.

## Where the state lives

The lock switch already carries the private script from [Phase 9](PHASE9.md).
Its local variable `opened` has the same meaning as MOO's `open`, and the
engine saves it with the switch. [The bridge](src/saved_switch.hpp) now
reads `open` from this variable before each event and writes it after an
opening. It keeps no copy.

`mykey` needs no saving. MOO's script selects the key again at the start of
each activation.

**Read** in Steam 1.512.105:

| Address | Role |
|---|---|
| `1465792D8` | marks the variables as changed after the script run of an activation |
| `14661EC0E` | saves the variables of a marked reference, calls `146631220` |
| `1466300F0` | loads them |
| `14661DC78` | resets them before a load, calls `146630E70` |

The bridge writes during the activation's script run. The engine marks the
variables right after it, so the bridge needs no change flag of its own. The
engine skips that mark if a command asks it to rebuild the cell list. The
script on the switch contains no such command.

The variable is resolved again for each access because a load replaces the
whole list.

## Limits

- **The private script needs a different check once the lock is open.** It
  counts an attempt before it consumes a key, shows a message or sets the
  variable. Zero counters rule all of that out. On an open lock it does
  nothing and leaves no trace. There only the skipped block keeps it off.
- One switch, one gate and one gold key type were tested. Other key types
  are open.
- The animations run before the variable is written. If a check fails in
  between, the trial stops. The key is then consumed and the lock still
  counts as closed. A later save would keep that. Not seen in the game.
- The engine also reports success for a missing gate animation. The walk
  through the gate checks this, the plugin does not.
- E had no effect while the screen was still fading in after a cell change.
  The activation never reached the bridge. That run was repeated with a
  longer wait.
- Quicksaves were tested. Autosaves and manual saves were not.
- state.log and save.log share no clock. Their order follows from the
  procedure. Load B restores the same keys and the same open lock, so only
  the jump back to the saved position shows it. A repeated load of the same
  save would look the same.
- The return from the test hall ends exactly where save B was made. The log
  alone cannot tell it from another load of save B. That the player walked
  out and back by console follows from the procedure.
- search.txt holds only the last gate search of a process.
- The limits of [Phase 20](PHASE20.md#limits) on the search arrays, MOO's
  initialization, other events, the XP path and the unsigned logs remain.

## Audit

**Measured.** All 1,899 scripts were checked again. No new script body was
entered, so the host totals equal [Phase 20](PHASE20.md#audit). The report
adds nine activations across loads for `0151AA8C`. Every report now also
contains the fields `saves_nonces` and `remastered_save_cases`, so
reports from earlier versions of the tool differ in these lines.

## Reproduce

This procedure needs the plugin built from `2466c54`. Later versions expect
the token and overlays of [Phase 22](PHASE22.md#reproduce).

Keep all captures, saves and generated files private. Prepare two fresh
private profiles as in [Phase 20](PHASE20.md#reproduce), with the same
overlay and inputs, and authorize each run with its own nonce:

```bash
cp "$pilot/nonce.txt" "$pilot/activate21.txt"
```

The plugin refuses a leftover `activate20.txt`. Request `sample` within ten
seconds before and after each press. After every save and before every load,
add the file's hash to `save.log`:

```bash
echo "$nonce save-a $(sha256sum "$saves/quicksave.sav" | cut -d' ' -f1)" >> "$pilot/save.log"
```

First process:

1. Request `build 1871`, load the starting save and request `inspect`.
2. At F37 press E twice without a key.
3. Take the silver key at F3D and sample. Take the gold key at F3C and sample.
4. Go to F37, sample and quicksave (`save-a`). Do not move, then press E.
5. Press E again. Go to F38 and walk through the gate while sampling.
6. Load the quicksave (`load-a`) and sample at once. Go to F38 and walk
   against the closed gate for at least three samples after stopping.
7. Go to F37 and press E. Sample, quicksave (`save-b`) and press E again.
8. Walk through the gate, load (`load-b`), sample, press E and request `stop`.

Second process, with only save B in the profile:

1. Add `cold-b` to `save.log`, request `build 1871`, load and request `inspect`.
2. Press E, then walk through the gate from F38.
3. Enter `coc TestingHall` in the console and request `position` once.
4. Enter `player.moveto 0D000F37`. Wait until the screen is fully
   visible, sample, press E and request `stop`.

```bash
python3 tools/verify_saves.py "$first" "$second" --nonces "$nonce1" "$nonce2"
./audit-moo.sh --esp "$ESP" --out build/my-saves-audit \
  --saves "$first" "$second" --saves-nonces "$nonce1" "$nonce2" --require-saves
```

**Measured.** Clang, GCC and ASan/UBSan with leak detection passed, as did
294 Python tests, Ruff and the formatting checks. The Win64 plugin built
and passed its import and export checks. Replaying all retained captures
reproduced the combined report byte for byte. The hashes of the installed
game files and saves were unchanged after the runs.

| Artifact | SHA-256 |
|---|---|
| Combined report | `56c41c07412adf0d67a51f3e6dcd31911eedf65c653f57794ae77ac0910168d0` |
| Win64 DLL | `da3e3325f2e8a8ba9add6c19e5c074823e43403bddea958c1368d0e0f0616df8` |
| Save A | `0f2c4a9fd95ab1a26f02dc2d3ca2008a9c3cb4878348d340af167ba551155f5d` |
| Save B | `de8f60f41209ac15fb12a305a860b3698f3952a28b9a99f4a113229f2ea1a102` |
| Keyhole overlay | `ea48ed59e76679ad684427ec34e8c79edcbf2645dc840eeae901e4fc8389ea5b` |
