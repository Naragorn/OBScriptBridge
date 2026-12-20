# Phase 5 · MOO outpost tunnel generation

**Measured.** The original MOO 5.0.7 digger loop generated this route in
Oblivion Remastered. One digger started at (10, 10), took 55 steps and
finished at a red teleporter at (0, 19). The final map contains 56 tunnel
tiles, five descents, six lever and gate pairs, four ordinary alcoves and
one secret alcove. Ten more cells reserve space beside the alcoves.

![Map of the generated tunnel showing steps, alcoves and six numbered gate pairs](docs/outpost-tunnel.svg)

The diagram plots the direction trace and the terrain, height and event
arrays from the first launch below. It shows the occupied portion of a
30 × 30 grid. Both the bridge and the original scripts run at DataLoaded.
World placement and player interaction remain outside this test.

## In-game evidence

**Measured on 2026-12-20.** [Code eed2b60](https://github.com/Naragorn/OBScriptBridge/commit/eed2b6022c821f723a9f612d02a9b2b59cc399a3)
ran in Steam Remastered 1.512.105.0 under Proton with OBSE64 0.2.2.
Each private launch used the same DLL with SHA-256
`6d77f15e86ee16ee5d5a34b36b9957b9e552c03ab9270d09e89d85f0f968c551` and
the [pinned executable](QUEST_NATIVE.md#scope-and-evidence).

| Launch nonce | Windows PID | DataLoaded thread | Native quest | Exit |
|---|---:|---:|---|---:|
| 02753c0d39e9a732d3293ffa6dd90cf9 | 484 | 1392 | 0D000ED3 | 0 |
| 567df9dc16f3e014f866fa9f8e2d72b1 | 480 | 1392 | 0B000ED3 | 0 |

**Measured.** Run 1 appended the test ESP. Run 2 placed it before
AltarESPMain.esp. The Proton traces identified the shipping executable,
OBSE64 core and bridge in each process. The loader logged plugin version
5 and delivery of message 2. Each process passed all 20 probes. Every
line after the header of generator.txt matched across both launches and
the host. All 63 native variables were back at zero after every probe.
Hashes of the installed Plugins.txt, settings save and quicksave stayed
unchanged.

| Probes | Control inputs | Observations |
|---|---|---|
| 16 direct paths | One call of 0150BF96 per requested move | Four stair directions, gate pairs on both axes, a second pair, threshold equality, turns, reconnects and refusals |
| 3 short scheduler runs | One initial digger at (10, 25), fixed percent draws | The scheduler advanced four times, checked a fifth direction and finished at (10, 29). The three runs produced a gate pair, three stairs or three secret alcoves respectively. |
| 1 mixed scheduler run | One digger at (10, 10), seed 6 | 56 picks and checks, 55 moves, 306 draws and one red exit. No direction retries. |

**Measured.** In the mixed run the stair function was called nine times.
Five calls converted a straight tile. Heights changed by −128 at (18, 22),
(10, 20), (9, 18), (8, 18) and (2, 19), ending at −640. The first lever
and gate carried events 38 and 37. The sixth pair carried 198 and 197.
The secret alcove at (12, 20) reserved (11, 20) and (13, 20).

**Measured.** In a separate direct test, the route `11248222` turned
the pending activator at (10, 11) into a junction. MOO rejected the
pair and cleared the status while preserving two reserved cells. The
`1142` stair test encountered a missing tile key. Direct probes can
request another call after a connection has disabled the digger.
The four scheduler runs use the original loop to decide when to stop.

## What executes

**Read** from the pinned local ESP by the [generator extractor](tools/generator_fixture.py).
It verifies 11 compiled bodies and their reference tables. Nine are
available as full functions. Two supply selected setup instructions.
The test reuses the [earlier array initializer and nested alcove checks](PHASE4.md#execution-boundaries).
All offsets below are decimal SCDA byte offsets with an exclusive upper bound.

| File-local ID | Role | Executed range |
|---|---|---|
| 014BF478 | Create grids and digger vectors, construct and resize the gate array | 392–5959, 7088–7118, 7400–7421 |
| 01513625 | Assign 20 numeric event IDs | 17–308 |
| 0150BF95 | Create three numeric maps and two arrays, assign 48 tile records | 2928–6428 |
| 0150A417 | Schedule diggers, select actions and finish a tunnel | Full function |
| 0150BF98 | Pick a direction | Full function |
| 0150BF97 | Check bounds, heights, events and connections | Full function |
| 0151E17B | Check the length limit in the short scheduler runs | Full function |
| 0150BF96 | Validate and write connections, move, call the placement functions | Full function |
| 0150CD47 | Convert eligible tiles into stairs | Full function |
| 01518845 | Reserve and recheck a gate pair | Full function |
| 0151B199 | Assign the lever and gate events | Full function |
| 0151E178 | Create the red teleporter at the last level | Full function |

**Read.** A tile record holds the type, angle and height for one key.
The four single-exit keys have type zero. The interpreter checks key
membership independently of the payload. The gate array has length 16
and allows 15 numbered pairs. A pair's events use the number shifted
left by five bits, with low bits 6 for the lever and 5 for the gate.

**Derived.** The [bridge](src/generator.cpp) initializes the arrays from
the selected blocks, supplies the initial digger and writes test settings.
The [interpreter](src/chain_vm.cpp) reads the original call references,
operands and loop targets. The scheduler calls use argument zero.
Direction strings in the automatic traces are recorded at the nested
call to 0150BF96. Only the direct tests supply direction strings as input.

The mixed run uses the installed INI values for min/max tiles (50/250),
extension (10), default minimum (5), turn (15), distance (1), stairs
(25), alcove (20), gate (15) and maximum level (4). The fixture selects
the last level and disables rooms, splits and end rooms. A fixed
xorshift32 stream supplies the percent draws, starting at 6 with shifts
13 left, 17 right and 5 left, then taking the remainder modulo 100.
The seed was selected for a terminating mixed route. The three short runs
use fixed draws, straight movement and tile limits 1/3 to exercise the
length check. No probe uses the game's own random stream.

## Independent checks and limits

**Measured on the host.** The normal and sanitizer suites passed, including
76 Python tests and the C++ tests. The [independent model](tools/verify_generator.py)
builds the 48 keys by rotation, predicts each move and checks all 156
nonzero coordinate records across the 20 probes. Each record gives x, y,
tile, height and event. A separate 32-bit FNV-1a checksum includes all
2,880 values, in [Phase 4 order](PHASE4.md#reproduce) with four little-endian
bytes per signed value. The tile table checksum is 475039447. The mixed
route checksum is 326638915.

**Measured on the host.** Mutation tests cover missing keys, changed
reference and loop operands, mismatched native records, stale outputs
and corrupt or incomplete input. A full gate array left both reservations
in place and allocated no new pair. With seed 3 the digger became trapped
after 43 moves under the test settings. The 20,000-statement limit stopped
the interpreter and the transaction restored all 63 slots. This is a
bounded probe with one selected mixed route.

**Unverified.** The retained classic xOBSE comparison covers the original
4,935 base decisions and twelve mutable array tests. The new paths were
checked against the independent model. Direct classic replay of the
generator, unrestricted seeds, room and split generation, key and actor
branches, other exit types, persistent generator state and spawning
playable geometry remain open. The [save trial](PHASE3.md) covers the
earlier two grids. The generator adds no per-frame callback.

## Reproduce

Build the [plugin](README.md#run-locally). Follow the [private Proton
procedure](PROTON.md) with a fresh probe directory and launch nonce.
Keep the expanded cases and original pair from staging. In the private
quest step replace the quest creation command with these three lines.

```bash
python3 tools/quest_fixture.py --esp "$esp" --generator --out "$w/live"
python3 tools/chain_fixture.py --esp "$esp" --out "$pilot"
python3 tools/generator_fixture.py --esp "$esp" --out "$pilot"
```

Keep the private Data overlay. Wait for `suite completed` and run

```bash
python3 tools/verify_generator.py "$pilot" --nonce "$nonce"
```

The verifier includes the earlier chain, quest and base suite checks.
Check the PID and both independent loader logs, close the test copy and
confirm normal exit. Use a fresh probe directory for the second load
position. Keep all bytecode, game data and raw logs private.

| Additional private input | Bytes | SHA-256 |
|---|---:|---|
| OBScriptBridge.esp | 5,548 | `512742ef28efa9ae1258a0af588da4cedba04dabbcd8708d7d91bda2bb328691` |
| generator.bin | 18,436 | `7da345b495943af901ca52912684cac88dae42b50f35faacb0a09b9b998b0b55` |
