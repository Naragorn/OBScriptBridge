# Phase 6 · Rooms, tunnel splits and keyed gates

**Measured.** The original MOO 5.0.7 digger loop created a branch, a
5 × 6 side room and a gold gate in Oblivion Remastered. The bridge
executed the compiled scripts at DataLoaded. The diagram plots the
terrain, digger moves and event IDs recorded in run 1.

![Seed 1871 showing two tunnel paths and a room with seven actor and two treasure markers](docs/outpost-room.svg)

The map represents array data. The test stops before placing or activating
game objects. Both room occupants and treasure are event markers at this
stage.

## In-game evidence

**Measured on 2026-12-20.** [Code b2b646f](https://github.com/Naragorn/OBScriptBridge/commit/b2b646f0ace1634a6f55ab3b9127c8019225a337)
ran in the [pinned Steam executable](QUEST_NATIVE.md#scope-and-evidence)
1.512.105.0 under Proton with OBSE64 0.2.2. The tested plugin had
SHA-256 `907b51eefce72a5ed927c479dd6f2e603f0e6aa7db4cbbc7756cc6737bb409a6`.

| Launch nonce | Windows PID | DataLoaded thread | Native quest | Exit |
|---|---:|---:|---|---:|
| 89e52505696e0371bc81f368d00982dd | 488 | 1392 | 0D000ED3 | 0 |
| 37c442f9147c3a53276446623d938298 | 480 | 1388 | 0B000ED3 | 0 |

**Measured.** The first launch appended the temporary ESP. The second
placed it before AltarESPMain.esp. Both Proton logs recorded the shipping
executable, the core and the plugin in the corresponding process. The
loader recorded plugin version 6 and delivery of message 2. After the
header the room traces matched byte for byte with each other and the
host. Each run passed 15 cases with 161 digger moves and 319 populated
coordinate records. All 90 quest locals returned to zero after each case.
The installed Plugins.txt, settings save and quicksave retained their
original hashes.

### One shared random stream

**Measured.** Seed 1871 started digger 1 at (15, 23). After five moves
the split at (15, 28) added digger 2. It moved west 15 times and exited
through a red teleporter at (0, 28). The original digger then advanced
once and finished at (15, 29). The original scheduler selects the highest
active digger index. These are multiple active diggers on one thread.

| Readback | Position or value |
|---|---|
| Room bounds | x = 4–8, y = 21–26 |
| Plate | (5, 27), event 39 |
| Gold keyhole | (4, 28), event 44 |
| Gate | (3, 28), event 37 |
| Difficulty array | Index 1 holds 12 |
| Actor markers | Seven distinct cells with event 40 |
| Treasure markers | Iron at (4, 24), silver at (6, 21) |
| Draw counts | 113 GetRandomPercent and 28 Rand calls |

**Derived.** The [independent model](tools/verify_rooms.py) predicts
four treasure placements before the actor loop. The actors overwrite
two of them at (4, 22) and (6, 23). The observed final events there were
both 40. The final map alone cannot establish intermediate writes.

**Inputs.** The [driver](src/rooms.cpp) selects the last level (4 of 4),
normal difficulty, a minimum of 1 and maximum of 250 tunnel tiles, a
four-tile delay, a 5% split chance and a 10% room chance. Gate chance is
15%. Turns, stopping by distance, end rooms, stairs and alcoves are off
for this case. Seed 1871 was selected for a terminating path with a split
and a keyed room. A shared xorshift32 stream supplies one word per draw
across both diggers and all nested calls. GetRandomPercent uses the word
modulo 100. Rand uses the word divided by 2³². The game RNG is untested.

### Controlled branches

**Measured.** The four other scheduler cases start at the same point.
The driver changes the delay to zero and sets the room and split chances
to 25%. Fixed draw inputs select a side room on step 1 and a split on
step 4. Each run creates a 3 × 3 room, adds two diggers, makes 35 moves
and ends at (0, 27), (29, 27) and (15, 29). The two new branches finish
in reverse creation order. The four keyhole draws use fractions 0,
0.10, 0.30 and 0.80. MOO computes the weights and returns IDs 9, 10, 11
and 12 for iron, bronze, silver and gold. Each run records three actor
markers, one iron treasure marker, a pressure plate, a keyhole and a gate.

**Measured.** Ten additional probes call individual room and split
functions. They start with one open tile and explicit occupancy inputs.

| Inputs | Outcome |
|---|---|
| Four entrance directions | Correct connection masks in each direction. The east entrance leads into a 4 × 6 room with height −128 throughout. |
| Event at the far corner or room beyond the edge | Fit rejected the room before any room tile was written. |
| Pending key | The split returned zero without consuming split draws. |
| Occupied plate | The side room still formed. The original event survived and the key state remained clear. |
| Split draws 49/50 and 49/49 | Only the second branch survived in the first case. Neither survived in the second. |

## Execution boundaries

**Read.** The [extractor](tools/rooms_fixture.py) checks the original
quest variables, compiled function metadata and reference links before
writing eleven complete local SCDA bodies. The [Phase 5 scheduler and
gate functions](PHASE5.md#what-executes) call these through the original
reference tables.

| File-local ID | Role |
|---|---|
| 0150C66D, 0150C66E | Attempt a room in front of or beside a tunnel |
| 0150CD46, 0150C66F | Choose dimensions and offsets, test the full rectangle |
| 0150C670, 0150C671 | Write walls, corners, floor, heights and entrance |
| 0150D41D | Append zero, one or two diggers |
| 0151AA8A | Reserve the plate and remember the key room bounds |
| 0152DF52 | Weight the four keyhole types by level and difficulty |
| 015203C1, 01528D3E | Place treasure and actor markers and flag the room |

**Read.** Script 014BF478 creates and resizes array 1797 in SCDA ranges
[7328, 7358) and [7568, 7589). The driver runs both fragments on top
of the Phase 5 setup. The [native quest](QUEST_NATIVE.md) now holds
16 array handles and 74 scalars. The [interpreter](src/chain_vm.cpp)
handles seven-argument calls, separate numeric locals and the nested
loops that examine rooms. The bridge retains the 20,000-statement limit.

**Read.** In classic Oblivion 1.2.0416, the Set path at
`0x00516D88–0x00516DAD` handles the short tag, converts the result,
then loads a 32-bit integer before storing the numeric value. This
agrees with TESScriptRunManager.cpp in the local decompilation.
The [numeric tests](tests/numeric_test.cpp) include squared ratings
above 32767 and fractional division before assignment. For
[Rand](https://github.com/llde/xOBSE/blob/99930e168e73843f412dcd3fdfae8a04f4d3bbad/obse/obse/Commands_Math.cpp#L117-L143)
the bounds and their difference use float precision. A regression test
covers a draw where rounding the range changes the room width by one.

**Measured on the host.** The normal and sanitizer suites passed with
91 Python tests and the C++ checks. The room tests cover changed bytecode,
bad argument types, corrupted loops, zero key weights and digger overflow.
The overflow test starts with 28 active diggers, allows index 29, then
rejects index 30 and checks full quest restoration. The verifier checks
the script calls, digger order, each nonzero map coordinate, the final
digger vectors and the key difficulty. The earlier 20 generator probes
and the 4,935 base decisions still pass.

**Unverified.** The classic xOBSE comparison covers the original pair.
The room results use the independent Python model. Arbitrary seeds, blue
teleporter fallback, nonfinal doorways, persistence of these new arrays
and in-world spawning, looting and unlocking remain open. The probe adds
no per-frame job.

## Reproduce

Use the [build instructions](README.md#run-locally) and [private Proton
procedure](PROTON.md) with a fresh directory and nonce. Keep the
expanded cases and original pair. In the private quest step replace
the quest creation command with the following commands.

```bash
python3 tools/quest_fixture.py --esp "$esp" --rooms --out "$w/live"
python3 tools/chain_fixture.py --esp "$esp" --out "$pilot"
python3 tools/generator_fixture.py --esp "$esp" --out "$pilot"
python3 tools/rooms_fixture.py --esp "$esp" --out "$pilot"
```

Keep the private Data overlay. Wait for `suite completed` and run

```bash
python3 tools/verify_rooms.py "$pilot" --nonce "$nonce"
```

This checks all preceding map probes as well. Check the process and
loader logs and normal exit independently. Keep the extracted scripts,
game files and raw logs private. Do not use a player save.

| Additional private input | Bytes | SHA-256 |
|---|---:|---|
| OBScriptBridge.esp | 8,077 | `a140fb749a556353942c5ebe921d2e77dccba311695740eaccf68971413180df` |
| rooms.bin | 8,007 | `e62546114f01636aa9f8d90e712a73c714811cd9c85a0a4044b791410c698335` |
