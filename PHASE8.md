# Phase 8 · Rooms from live quest arrays

**Measured.** Remastered built two different walkable rooms using the
same private ESP and DLL. Both starts used a copy of the same original
save in Olav's Tap and Tack. The seed arrived after the game had started.
The player walked through the arch, stopped at the junction wall under
continued forward input and walked back. The two stops differed by
**512.00 TES units**, exactly one tile.

![Measured layouts and positions](docs/live-rooms.svg)

## Game evidence

**Measured** on Steam 1.512.105 with OBSE64 0.2.2 under Proton. The
plugin was built from `294fbc7`. The final independent Python verifier
is at `6718583`. Both game processes exited normally.

| Observation | Run 1 | Run 2 |
|---|---:|---:|
| Seed sent on the game thread | 1871 | 66468 |
| Process / thread | 488 / 1392 | 480 / 1388 |
| Room width × depth in tiles | 5 × 6 | 6 × 5 |
| Keyhole event | gold (44) | silver (43) |
| Entry tile | (5, 22) | (4, 23) |
| Exit tile | (5, 26) | (4, 26) |
| Occupied cells matching the model | 53 / 53 | 53 / 53 |
| References matching the predicted transform | 91 / 91 | 91 / 91 |
| References paired before placement / after loading | 0 / 91 | 0 / 91 |
| Player position samples | 27 | 39 |
| First repeated contact, trial steps | 15–19 | 14–18 |
| Wall distance along local +Y | 3153.03223 | 2641.03223 |

The live quest was `0D000ED3` in both runs. The terrain, height and event
handles were 1, 32 and 63. We temporarily moved `rooms.txt` and all six
original bytecode and reference inputs out of the probe directory between
the ready message and the build request. We restored them after the
request for verification. The game used the in-memory inputs. The
baseline room suite includes 1871 but has no 66468 trace. Both launches
passed the 15 room probes and matched the retained classic xOBSE results
for the 12 live probes.

**Measured.** Both runs started at (1024, 1024, 2076.22241) with yaw zero.
The wall readings were Y = 4177.03223 and Y = 3665.03223. X remained
1024 and Z at contact was 2054.51538. In run 2 the private quicksave
at step 27 recorded Y = 2007.28442. After moving back to 1381.71851
at step 31, F9 restored the full position and yaw exactly at step 32.
Moving forward through the arch again reproduced the wall position
at steps 38–41. The installed Plugins.txt, original quicksave and
original settings save retained their initial SHA-256 digests.

**Derived.** Comparing the multisets of (base, X, Y, Z, yaw) gives
16 shared placements and 75 different placements per layout. The
independent model predicted the second stop one tile earlier. The
measured shift and the different visible rooms support the conclusion
that the new transforms reached both rendering and collision along the
tested route.

| Artifact | SHA-256 |
|---|---|
| OBScriptBridge.dll v8 | `a861152a58841160132e16fa762f87ee8b2cd2cad929c7c1728ceb63795798a0` |
| Parked OBScriptBridge.esp | `1f84141e02fa0f60edd1b2866929b57a08918d6aab84a315af37fa97cedaf052` |

The per-run evidence is private. The launch nonces were
`4e5863705d00418825f7f90a51df75d0` and
`d152d64ade73a1bda9de4e7a400043c0`. Keep the ESP, screenshots, saves,
original scripts and raw game logs outside Git.

## From the live quest to the cell

**Read.** [The plugin](src/plugin.cpp) runs the existing regression suite
at DataLoaded. After validating all input digests the [suite](src/suite.cpp)
retains the original bytecode and reference tables in memory for an opt-in
trial. It discards the baseline layouts. A fresh request carries one number,
the initial state of the shared random draw stream.

1. [Generation](src/world_generation.hpp) rebinds the private native quest,
   runs the original array initialization fragments and starts the original
   scheduler with a single digger at (15, 23) heading north. The bridge
   supplies the settings and draws as in [Phase 6](PHASE6.md).
2. The bridge reads the live numeric IDs for terrain (1465), height (1673)
   and events (1694) through the game and resolves them in the transaction's
   array registry. It checks all 900 coordinates, the gate, keyhole,
   plate, teleporters and completed scheduler. The [planner](src/world_plan.hpp)
   validates a complete rectangular room and connected passages with
   reciprocal openings. It aligns the room with the entry marker one or more
   tiles inside the room by aligning the exit column and limiting the
   exit distance to four tiles. It computes all positions and orientations
   before restoring the 90 quest locals.
3. [The adapter](src/world_native.hpp) sorts pieces by base FormID, preserving
   grid order within each type. It resolves every private reference, checks
   ownership, parent, model, state and parked pose before the first write.
   It writes yaw and XYZ on the game thread. A failed readback restores
   the original poses. No native object pointer survives the operation.
4. After the private save loads, `inspect` resolves the objects again and
   checks every pose without changing the world. The walk tests what the
   player can actually traverse. [The verifier](tools/verify_dynamic.py)
   predicts the grids from the requested seed with the independent Python
   model, regenerates the parked ESP byte for byte and checks the game
   records, transforms and player samples.

### Native evidence

**Read** in Steam 1.512.105, executable SHA-256
`b7be7e6ebe9424f6fdf274f5e7a59372de103e043ab5b66c60e021c0c89df457`.
Addresses use image base `0x140000000`.

| Path | Observation |
|---|---|
| REFR loader `0x14658364F–0x146583667`, `0x146583726` | Position, rotation and base form stores agree with [OBSE64 GameObjects.h](https://github.com/ianpatt/obse64/blob/09bdc6155032c19045feba876886465de0c71743/obse64/GameObjects.h#L90-L102). Yaw at +0x60 is followed by XYZ at +0x64. |
| File ownership `0x146583974–0x146583980`, `0x145447970` | The loader copies the file compile index to +0x131. The adapter checks both that byte and the full runtime FormID. |
| Parent and persistence `0x14658C862`, `0x14658C92F–0x14658C949` | Require the parent cell pointer at +0x80 and persistent flag 0x400. |
| Pairing `0x146587197–0x1465871B8`, `0x146587266–0x1465872A1` | The path to `0x146586690` reads the current transform and pairing GUID. |
| Gameplay setters `0x14658BE30`, `0x14658C620` | Both issue a change notification for flag 4. The trial uses the loader's contiguous fields before pairing and never calls these setters. |

**Derived.** The loader and pairing paths suggest that a parked reference
can take its pose from the live map before the cell is attached. Reading
the TES values back alone cannot establish rendering or collision.

## Scope and limits

**Read.** The private ESP holds the test quest with the original variable
numbers, a fixed entry marker and 91 persistent stock references. The
references start dispersed at Z = −8192 in cell `000302F4`. The test uses
12 floor pieces, 13 walls, four corners, one arch, 21 straight passage
pieces, two T junctions, three caps and 35 lights. Every piece has the
pairing metadata from the [Phase 7 approach](PHASE7.md). No generated
room is encoded in the ESP. The bridge interprets selected original MOO
bytecode from a local 5.0.7 installation. It owns the arrays, and the
private native quest holds their temporary handles.

**Measured on the host.** The planner also generated a smaller layout
for seed 5934. The native adapter requires an exact match to the bank
of models and counts. Tests reject a partial bank, damaged grid handles,
a busy quest, unhandled passages, active references and altered poses.
They also test rollback when a late readback fails. Both ordinary
and ASan/UBSan runs passed, including 112 Python tests.

**Unverified.** The trial builds once per process before pairing. It
does not rebuild a visible cell. It covers one flat room with a +Y exit
and a restricted passage kit. The route checks only the straight walk
into the first junction. There is no general support for another mod's
object pool, arbitrary seeds, all branches, stairs in the rendered scene
or an entire MOO game. Gate, plate, actor and treasure events are data
only. A quickload in one process does not establish that the generated
room survives a cold restart. Keep all test saves disposable.

## Reproduce

1. Build the Windows plugin and follow the [private Proton setup](PROTON.md).
   Use a clean probe directory and a separate save profile as in
   [Phase 3](PHASE3.md#private-in-game-procedure). Use a copy of a save
   inside Olav's Tap and Tack, before the test ESP was present. Console
   commands can affect achievements. Keep the installed Data files
   read-only. In the private quest step, replace the `quest_fixture.py`
   command with the commands below. Keep the rest of the overlay setup.

```bash
altar="$game/$data/AltarESPMain.esp"
python3 tools/pool_fixture.py --altar "$altar" --out "$w/live"
python3 tools/chain_fixture.py --esp "$esp" --out "$pilot"
python3 tools/generator_fixture.py --esp "$esp" --out "$pilot"
python3 tools/rooms_fixture.py --esp "$esp" --out "$pilot"
cp "$pilot/nonce.txt" "$pilot/trial.txt"
```

2. Launch, wait for `ready` in state.log and stay at the title screen.
   Use the [request_step function](PHASE3.md#private-in-game-procedure)
   with the new launch nonce and `number=0`. Set `seed=1871` or
   `seed=66468`. Send `request_step "build $seed"`. Require step 1 to
   report the requested seed and 91. A failure ends the trial. Use a
   fresh game process for a new build.
3. Load the private save and wait for the inn to be visible. Send
   `request_step inspect` and require 91. Check the last line of
   pool.log for 91 paired references, 91 entries and 91 3D objects.
   Read the load index from the high byte of the quest ID in native.txt.
   Enter `player.moveto 0D000ED5` in the console, replacing 0D with that
   index if needed. Close the console.
4. Send `request_step position` once at rest and at one-second intervals
   during forward movement. Traverse the arch and passage. Continue
   walking into the junction wall for several readings. Walk backward
   into the room. Keep yaw zero. For the optional quickload test,
   record a step, quicksave, move back over 512 units, record the
   displacement, quickload, record the restored position and walk
   forward through the arch to the wall again. Avoid requests during
   saving, loading or transitions. End with `request_step stop`.
5. Check the complete trial. For the optional reload check append
   `--quickload BEFORE AWAY LOADED AFTER` using the four step numbers
   from state.log. The second recorded run used `--quickload 27 31 32 41`.

```bash
python3 tools/verify_dynamic.py "$pilot" --nonce "$nonce" --seed "$seed" \
  --esp "$w/live/OBScriptBridge.esp" --altar "$altar"
```

6. Repeat in a fresh process with a clean probe directory, a new nonce
   and the other seed. Keep the same ESP and DLL. For these seeds the
   model predicts stops at 3153.08 and 2641.08 units from the entry
   using the Phase 7 contact offset. The verifier allows 16 units
   in either direction and requires repeated contact and a return.
