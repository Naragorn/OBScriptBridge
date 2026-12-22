# Phase 22 · All four locks and an endurance run

**Measured at `d9cd5f6`.** MOO has gold, silver, iron and bronze locks. Its
original scripts now ran in Remastered for each of them. The player pressed E
for every activation. Each lock refused without a key, refused while the
player carried the three wrong keys, then took exactly one key of its own
kind and opened the gate.

| Lock | Without a key | With the three wrong keys | With all four keys | Pressed again |
|---|---|---|---|---|
| Gold | "You need a Gold Key to open this lock." | same message | gold consumed, gate opens | nothing |
| Silver | "You need a Silver Key to open this lock." | same message | silver consumed, gate opens | nothing |
| Iron | "You need an Iron Key to open this lock." | same message | iron consumed, gate opens | nothing |
| Bronze | "You need a Bronze Key to open this lock." | same message | bronze consumed, gate opens | nothing |

In each trial the player walked against the closed gate after the second
refusal and stopped at X 25.5 to 25.6. After the opening the player walked
through.

## Endurance run

**Measured** with the bronze lock in one process over 15 minutes:

| Event | Count |
|---|---|
| Rounds, each with one refusal and one opening | 22 |
| Loads of the same quicksave | 21 |
| Presses of E | 220 |
| of these on the opened lock, without effect | 176 |
| Walks against the closed gate, all stopped | 5 |
| Walks through the opened gate, all passed | 5 |
| Activations by the gate instead of the player, all ignored | 6 |

Every load closed the gate again, returned the bronze key to its place and
kept the three wrong keys. No trial error and no crash occurred. The game's
resident memory rose from 5.1 to 7.0 GB in the first seven rounds. It then
grew by 71 MB over the last 15 rounds. No run without the plugin was made, so
the cause of that growth is unknown.

An earlier run of the same length does not count. The console ignored the
foreign activation until its reference stood in quotes, and the search for
that spelling broke the sampling rules.

## How the kind is chosen

MOO's `GetKey` compares the lock's model path with the gold, silver and iron
models. Every other path means bronze. The bridge does not replace this
choice. Each [private overlay](tools/player_overlay.py) gives the lock one
of the four models, and the plugin knows the kind from the overlay's hash.
Both must agree. A key of another kind is rejected before anything changes.

The private script on the switch supplies the statements that remove the
key, show the message and play the animations. Its text differs by kind, so
the statements move by up to two bytes:

| Lock | Script size | RemoveItem | PlayGroup |
|---|---|---|---|
| Gold | 1134 | 248 | 277 |
| Silver | 1134 | 250 | 279 |
| Iron | 1135 | 249 | 278 |
| Bronze | 1136 | 250 | 279 |

[The plugin](src/lock_kind.hpp) checks size, position, bytes and the bound
key before each call.

## Other activators

Until Phase 21 the trial ended when anything but the player activated the
lock. **Read** in MOO's script: without the key it shows its message only to
the player, so another activator causes nothing. The plugin now logs an
`ignored` line and continues. In the endurance run the gate itself activated
the lock three times while it was closed and three times while it was open.

An activator that carries the right key would open the gate in MOO. That
case is not supported and does nothing here.

## Limits

- The trials use one switch and one gate in the private room. MOO's plugin
  contains no placed lock. Its scripts place locks at run time, and that was
  not tested. See the [handoff](HANDOFF.md#open-work).
- The wrong keys were added by console. Only the lock's own key was picked
  up from a supply. Because of that the verifier accepts one extra wrong key
  at a time early in a trial.
- The endurance run used the bronze lock and loaded the same quicksave each
  time. Autosaves and manual saves were not tested.
- state.log and save.log share no clock. A load shows only by its result.
- search.txt holds only the last gate search of a process.
- If a check fails between the removal of the key and the change of the
  lock, the trial stops and the key is lost. Not seen in the game.
- The driver in [game_trial.cpp](src/game_trial.cpp) has no host test of its
  own. The live runs cover it.
- The limits of [Phase 20](PHASE20.md#limits) on the search arrays, MOO's
  initialization, other events, the XP path and the unsigned logs remain.

## Audit

**Measured.** All 1,899 scripts were checked again. No new script body was
entered, so the host totals equal [Phase 21](PHASE21.md#audit). The report adds
236 activations for `0151AA8C` in the field `remastered_lock_cases`. The new
field `locks_nonces` names the five launches.

## Reproduce

Keep all captures, saves and generated files private. Prepare five fresh
private profiles as in [Phase 20](PHASE20.md#reproduce). Build the overlay for
each kind, and a second bronze one for the endurance run:

```bash
python3 tools/player_overlay.py --esp "$ESP" --altar "$ALTAR" --out "$w/live" --lock silver
cp "$pilot/nonce.txt" "$pilot/activate22.txt"
```

The plugin refuses a leftover `activate20.txt` or `activate21.txt`. The
three-key overlay of the earlier phases has no E listener in this version.

Request `sample` within ten seconds before and after each press, and before
leaving a place. For each kind:

1. Request `build 1871`, load the starting save and request `inspect`.
2. At F37 press E without a key.
3. Add the three wrong keys one at a time and sample after each, for example
   `player.additem 0D000F40 1`. Gold is F40, silver F41, iron F42 and bronze F43.
4. Press E. Then go to F38 and walk against the closed gate while sampling
   once per second.
5. Take the lock's own key at F3C and sample.
6. At F37 press E twice.
7. Go to F38, walk through the gate while sampling and request `stop`.

For the endurance run with bronze, sample once at F37, add the three wrong keys
one at a time with a sample after each, and quicksave. Add `save-a` to
`save.log` as in [Phase 21](PHASE21.md#reproduce). Then repeat at least 20 times, with a `load-a` line before each load:

1. Press E, take the bronze key at F3C, and press E at F37 until ten presses
   are done.
2. In at least four rounds walk against the closed gate before taking the
   key, and through the open gate at the end.
3. Activate the lock by console with `"0D000F32".activate 0D000F31 1`, once while
   it is closed and once while it is open. The quotes are required.
4. Load the quicksave and sample.

```bash
python3 tools/verify_locks.py "$gold" --nonce "$nonce" --kind gold
python3 tools/verify_locks.py "$long" --nonce "$nonce5" --kind bronze --endurance
./audit-moo.sh --esp "$ESP" --out build/my-locks-audit \
  --locks "$gold" "$silver" "$iron" "$bronze" "$long" \
  --locks-nonces "$nonce1" "$nonce2" "$nonce3" "$nonce4" "$nonce5" --require-locks
```

**Measured.** Clang, GCC and ASan/UBSan with leak detection passed, as did
320 Python tests, Ruff and the formatting checks. The Win64 plugin built
and passed its import and export checks. Replaying all retained captures
reproduced the combined report byte for byte. The hashes of the installed
game files and saves were unchanged after the runs.

| Artifact | SHA-256 |
|---|---|
| Combined report | `cdb1472e2ff9a2053952561162ceba5cfc2a26e52039c6896016c8b8396342d5` |
| Win64 DLL | `a98089fd544f8b8a5db9e5ddb9d9c30a1922f822304c06fcf2d5d8212f4f902b` |
| Gold overlay | `44ddbeb142539810dd59846c54eca7249d2319f405dca7cd740eaf400ef5a08a` |
| Silver overlay | `840782ecbfb744063bf3bf5d356ece37569a33f6dbcc4165af4d65971d4d8efc` |
| Iron overlay | `6d7ca1c7b98c2db83db75768b9e7b1cd361fd942a8c95b512a77492665e4845c` |
| Bronze overlay | `09a4d2f841e8e507eb706fdc59573fe69282291f4c0ce53d4e5f928c8206e31b` |
