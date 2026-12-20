# Phase 7 · A walkable room in Remastered

**Measured.** The player walked across the 5 × 6 room from MOO seed
1871, through its arch and down the passage to a T junction. Holding
forward at the opposite wall stopped further movement. Walking backward
returned the character to the room. A private quickload restored the
saved position and the player could walk forward again.

![Map detail and all 35 player positions, including the junction and quickload](docs/outpost-walk.svg)

**Scope.** This is a two-launch test. The original compiled MOO scripts
generate the map in Remastered. A separate [scene builder](tools/world_fixture.py)
converts the verified first run into a private ESP before the next game
launch. That process runs the scripts again. The [verifier](tools/verify_world.py)
requires a byte-for-byte match between the staged ESP and the scene
rebuilt from the new live trace. The plugin does no per-frame world building.

## Game evidence

**Measured on 2026-12-20.** [Code 7544f86](https://github.com/Naragorn/OBScriptBridge/commit/7544f86be7f797381ef3d63303c4df343426b4a4)
ran on [Steam 1.512.105.0](QUEST_NATIVE.md#scope-and-evidence) under
Proton with OBSE64 0.2.2. The source trace came from the first
[Phase 6 run](PHASE6.md#in-game-evidence), nonce
`89e52505696e0371bc81f368d00982dd`. The final run used the same
plugin order and a disposable copy of a save from inside Olav's Tap and
Tack. It loaded the private quest as 0D000ED3. The Proton log identifies
the executable, loader core and plugin in Windows process 480. OBSE64
registered bridge version 7 as handle 1 and sent it message 2.
DataLoaded and all position requests ran on thread 1388. All 15 room
traces matched and the suite restored 90 slots. Normal exit returned 0.

| Artifact | SHA-256 |
|---|---|
| OBScriptBridge.dll | `b48d2371ff03695af31d72f516c89e9a15144aae8e5727ad802587263d48b002` |
| Private ESP, 28,060 bytes | `671ac52d162c730c00f5e1a171db04812154d144d20c8491515540c2124580a3` |

**Measured.** Launch nonce `2d4243cb48a3235ddcaae599c8e0c5fd`.
Coordinates below are absolute TES coordinates in CELL 000302F4.
X was 1024 and yaw was zero throughout. Local +Y points roughly east
on this cell's compass. Its NorthMarker 00065F35 at Oblivion.esm
offset 0x171C5DC has yaw −1.400 radians.

| Step | Action or location | Y | Z |
|---:|---|---:|---:|
| 1 | Settled at the start | 1024.00 | 2076.22 |
| 6 | Approaching the arch | 2324.53 | 2076.22 |
| 10 | Crossing the threshold | 3278.71 | 2054.46 |
| 11 | Inside the passage | 3622.13 | 2049.76 |
| 15–17 | Forward held at the junction wall | 4177.08 | 2054.52 |
| 27 | Back inside the room, before F5 | 2313.44 | 2076.22 |
| 31 | Moved away, before F9 | 1684.59 | 2076.22 |
| 32 | After F9 | 2313.44 | 2076.22 |
| 35 | Walking forward again | 2980.32 | 2073.50 |

**Derived.** The steady floor height, descent at the arch, repeated
stationary samples at the visible wall under sustained input and the
return climb support player collision along this route. The trace
contains no contact flags. Steps 27 and 32 match in all
four measured components after a displacement of 628.84 units. Private
captures show the room, arch, lower passage, wall and return. The installed
Plugins.txt, original quicksave and settings save retained their hashes.

## What failed

**Measured.** Two earlier launches used TestQuest01, CELL 000314EA.
The unpaired control (`31f08ec81fdb136b0935f315ab6d901d`) reached
the marker but showed no room. Adding XAAG and XACN together
(`5f531ce803539999358b380c5db71ccf`) made the geometry visible.
Position stayed fixed even with movement input. F5 there triggered a
null-read crash in the shipping executable. The reporter was closed
without submitting a report. A zero launcher status alone would have
missed this failure. The final fixture uses a populated cell with its
original metadata, a different origin and an in-cell marker transfer.

**Unverified.** These runs do not isolate the cause of the freeze or
save crash in TestQuest01. Only the final cell and tested route have
movement and quickload evidence. The run did not test a cold reload,
every branch, NPC navigation, interactive events, an autonomous dungeon
entry or dynamic placement from a live array in one session.

## From the map to the game

**Read.** In MOO 5.0.7, `MOOOutpostCreateStaticsFunctionScript`
(`0150B1E2`) clears the gauntlet flag 2048 and uses a 256-unit grid.
[Phase 6](PHASE6.md) records the tiles produced by the original room
and digger scripts. The new adapter reads the verified seed 1871 rows.
It does not execute the original statics script.

**Derived.** The private scene uses the original topology at twice the
linear scale. The standard Ayleid ruin kit has a 512-unit pitch. The
origin at (1024,1024,2048) is tile (5,22). The +Y exit at (5,26) opens
to the plate location at (5,27) and junction at (5,28). All 53 occupied cells contribute
one structural piece. Three end caps close the passages. The probe adds
35 light references and one persistent XMarkerHeading at Z 2096. Actors,
treasure, plate, gate and keyhole stay in the event array.

**Read.** The installed Remastered Oblivion.esm contains the following
placements. IDs are FormIDs. Angles in the ESP are radians.

| Check | Reference evidence |
|---|---|
| Room grid and pivots | Garlas Agea west wall 000818C2 and floor 00081819 are 512 units apart. NW corner 000818C3 is 448 units north of the wall. The other three corners rotate the 64-unit inset. |
| Exit to passage | Sedor 0003F8F1 faces north at +90°. Straight hall 0003F90A is 512 units north at the same Z. |
| Junction and cap | Hame 00041D45 contacts 00058EC7 to the south and 00041D44/00041D43 west/east. Anga 0004D127 caps 0004D126 at Y minus 256. |
| Private host | BrumaOlavsTapAndTack at 0x171BE58 has 198 references. The builder checks the hash of the 147-byte CELL override in AltarESPMain.esp at 0x102FAB1 and preserves its fields. All stock reference origins in this cell are below Z 0 in both files. |

**Read.** AltarESPMain.esp at file offsets 0x81E623 and 0x8208A7
contains Ayleid references 000C8810 and 000C880E with 16-byte XAAG
and 128-byte XACN fields. [Selene's troubleshooting guide](https://selenesshadowrealm.com/player-home-creation-oblivionre/)
describes missing walls when those fields are absent. The bridge
uses its own deterministic, namespaced GUID per local reference in
Windows byte order and the zero-padded level name `L_BrumaOlavsTapAndTack`.
No existing object GUIDs are reused.

## Position evidence

**Read.** On the pinned Steam build, player registration uses ID 0x14
at 0x1465D1CAE–0x1465D1CCA and 0x1467185FD–0x14671861C.
GetPos at 0x1468CAF15 calls virtual slot +0x318. The player's target
0x14657F090 returns the position at +0x64. GetAngle at 0x1468C7769
reads the Z rotation at +0x60. GetInSameCell at 0x1468C9513
calls 0x1414FD0F0 for the parent at +0x80. The layouts agree with
[OBSE64 GameObjects.h](https://github.com/ianpatt/obse64/blob/09bdc6155032c19045feba876886465de0c71743/obse64/GameObjects.h#L94-L100).

**Derived.** A `position` request reads both forms anew on the DataLoaded
thread. It requires the player and parent types, a registered cell with
matching pointer identity and finite coordinates. The trial logs the
nonce, PID, thread, step, command, tick in milliseconds, player ID,
cell ID, XYZ and yaw in radians. The timer only runs in an explicitly
armed private trial. This path never writes player state or needs the
Phase 3 storage quest.

**Measured on the host.** The normal and sanitizer suites passed with
102 Python tests and the C++ checks. These include stale identities,
missing cells, nonfinite positions, damaged room masks, wrong scene
bytes, incomplete routes and a displaced quickload. The normal and
sanitizer suites also retained the earlier 4,935 base decisions,
526 tunnel cases, 20 generator probes and 15 room traces.

## Reproduce

This is a private experiment. Keep the two runs, mod inputs and generated
ESP local. Console commands can disable achievements. Use only a separate
profile, a disposable save and a read-only mount of the original Data
files. The test ESP adds geometry above a stock inn.

1. Complete [Phase 6](PHASE6.md#reproduce) in a private game process.
   Keep the full probe directory, including its inputs and its launch
   nonce, as `$previous` and `$previous_nonce`. A host log will fail.
2. Stage another [private Proton run](PROTON.md) with a fresh nonce and
   the same inputs. As in [Phase 3](PHASE3.md), check the private save
   path and use a disposable copy. The tested starting save was inside
   Olav's Tap and Tack in Bruma. Replace the quest generation command
   with the following commands. Continue with the private Plugins.txt
   and Data overlay as usual.

```bash
altar="$game/$data/AltarESPMain.esp"
python3 tools/world_fixture.py "$previous" --nonce "$previous_nonce" \
  --altar "$altar" --out "$w/live"
python3 tools/chain_fixture.py --esp "$esp" --out "$pilot"
python3 tools/generator_fixture.py --esp "$esp" --out "$pilot"
python3 tools/rooms_fixture.py --esp "$esp" --out "$pilot"
cp "$pilot/nonce.txt" "$pilot/trial.txt"
```

3. Wait for `ready` and a fully loaded game. Determine the local
   load index from the high byte of the quest ID in native.txt. Enter
   `player.moveto 0D000ED5` in the console, replacing 0D with that
   index if needed. Close the console and check the visible scene.
4. Use the [Phase 3 request function](PHASE3.md#private-in-game-procedure) with
   `request_step position` once at rest and then at one-second
   intervals while walking forward. Cross the room, the arch and the
   narrow hall. Keep pressing forward at the far wall of the T junction
   for at least three readings. Walk backward into the room, record the
   last step and optionally quicksave. For the reload check, move back
   another 512 units or more within the room. Record the displaced
   step, quickload, record the
   restored step and walk forward at least 512 units. Record the new
   step and finish with `request_step stop`. Keep yaw zero, along local +Y.
   Do not send requests during transitions or while saving.
5. Check the original inputs, fresh run, exact scene and motion together.

```bash
python3 tools/verify_world.py "$pilot" --nonce "$nonce" \
  --altar "$altar" --esp "$w/live/OBScriptBridge.esp"
```

The verifier rebuilds the scene from the second run, compares every
byte, checks the player, cell, process, thread, sample order and route,
and rejects missing or mismatched evidence. Screenshots, key holds,
loader logs and clean exit require separate inspection.

For the recorded reload trial add `--quickload 27 31 32 35`. Use the
corresponding four step numbers for a new run. The two pairs of samples
must show at least 512 units of travel each. The position and yaw before
saving and immediately after loading must match exactly.
