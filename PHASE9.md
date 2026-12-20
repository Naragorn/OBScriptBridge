# Phase 9 · Interactive gates, keys and a pressure plate

**Measured.** Two fresh Remastered processes used the same DLL and
the same parked ESP. Different seeds selected different keys and moved
the gate and plate by one 512-unit tile. In each process the player
tried the lock without a key, took the wrong key, tried again, then obtained
the matching key. Every refusal left the gate closed. Success spent
exactly the matching key. A second press left the counters and inventory
unchanged. The player walked past the previously blocked point.

## Game evidence

Steam 1.512.105 with OBSE64 0.2.2 under Proton. Plugin and fixture
source at `dda63bd`, independent verification at `69d0111`.
The private quest was 0D000ED3. Both runs restored the 90 quest locals
and passed the 15 room probes and 12 comparisons against retained
classic xOBSE results. These comparisons cover the earlier array
operations. We did not run a classic differential test for the new
object scripts.

| Observation | Gold | Silver |
|---|---:|---:|
| Seed | 1871 | 66468 |
| Process / thread | 484 / 1392 | 480 / 1388 |
| Keyhole event | 44 | 43 |
| Gate Y / plate Y | 4096 / 3584 | 3584 / 3072 |
| Architecture pairs | 91 / 91 | 91 / 91 |
| Live event poses / paired activators | 13 / 8 | 13 / 8 |
| Player samples | 45 | 50 |
| Last X against the closed gate | 25.36738 | 25.30904 |
| Last X after crossing the open gate | −503.20532 | −349.12500 |
| Denied attempts / successful openings | 2 / 1 | 4 / 1 |
| Gold and silver counts before opening | 1, 1 | 1, 1 |
| Gold and silver counts after opening | 0, 1 | 1, 0 |
| First rear closure / release steps | 21 / 36 | 26 / 42 |
| Elapsed time between those samples | 14.993 s | 15.995 s |
| Y at the junction wall on return | 4177.03223 | 3665.03223 |

![Measured gate approaches and pressure plate stages](docs/gate-trials.svg)

**Measured.** In the silver run, two automated key presses produced
no observable change. At step 12 the silver supply was still unused.
Two further attempts at the lock with only gold raised the total refusal
count to four. Step 15 recorded both keys. A repeated press at the
supply left both counts at one. At step 17 the lock had yet to register
a new attempt. Step 18 showed a fifth attempt, a single opening and the
loss of the silver key. Step 19 confirmed that another press left this
state unchanged. The cause of the two missed inputs is **unverified**.

**Measured.** In both rooms the plate opened the front gate, closed
the rear gate and advanced through stages 2, 3, 4, 5, 6 and −1.
The front gate remained open when the rear gate reopened. The player
walked back through both gates without triggering the sequence again.
The times above are differences between the first observations of two
states at roughly one-second intervals. They do not measure the exact
animation or script duration. Both game processes exited normally.

Before loading the save each process received its seed while rooms.txt and
six bytecode input files were outside the probe directory. The bridge
used its in-memory tables. Independent checks reproduced both sets of
53 occupied cells, 91 architecture placements and 13 event placements.
The eight ACTI references reported pairing flags. Only the architecture
check counts 3D pointers and entries. The other five event references
are navigation markers.

The trials use the following private artifacts. Neither the local
ESP nor any source game assets are published.

| File | SHA-256 |
|---|---|
| OBScriptBridge.dll v9 | `9afd6d961da51fa5d32241dc5b33f5a7690962c0f14e0c49bb11d8239ceb7e70` |
| OBScriptBridge.esp | `0c7d520cbd06efc6b3b4ffeec9c0e7e85cf4ed1cf6ea1c21f8f76245a9d45bc5` |

The launch nonces were `40f90a19331c674450e84fca51334b8c`
and `a7042cfcd3eea0dbbd378fa9ceed89a8`.

## How the interaction works

**Read.** The [fixture builder](tools/gate_fixture.py) checks the pinned
MOO 5.0.7 ESP, stock base records and scripts. It creates a private overlay
with two keys, two script records, two activator overrides and 13 parked
references in addition to the Phase 8 pool. None of the derived scripts,
assets, saves or generated ESPs belong in the repository.

- **Lock.** [The translator](tools/keyhole_script.py) checks the compiled
  activation guard (0151AA8C), model branches (01517A98) and player path
  (01521173). It binds the key, message and consumption amount at
  build time. At run time the player's activation checks
  the real inventory, counts refusals and consumes one matching key on
  success. The opened latch prevents reuse. A persistent XESP parent
  replaces the wider gate search in 0151A3B5. Stock ARGate01 handles
  activation. The optional XP integration is absent.
- **Keys.** The builder remaps MOO's gold and silver KEYM records
  (0151517C and 0151517D) to private IDs ending in F40 and F41. It
  substitutes stock art. Two one-use switches supply the keys for testing.
  The original boss loot path (01521171) is outside this trial.
- **Plate.** [The plate translator](tools/plate_script.py) keeps the
  compiled timer, stage transitions and latch from 0151F5FB. It adapts the
  trigger to a native GameMode check for the player within 64 units of
  the plate. Entering opens the front gate and closes the initially open
  rear gate. Marker and spawn requests set diagnostic flags. No actors
  spawn, so the encounter has zero living enemies. After five three-second
  intervals the rear gate reopens. The keyed gate is independent.
- **Placement.** [The planner](src/gate_plan.hpp) takes events 37,
  43 or 44, and 39 from the live Phase 8 tile list. It accepts just the
  tested passage shape. [The adapter](src/gate_place.hpp) preflights every
  reference before changing the unloaded cell. It checks readback and
  rolls back on failure, including a failure to publish the architecture.
  The unused material's switch remains parked. The test markers and
  key supplies are instrumentation.
- **Observation.** [The reader](src/gate_native.hpp) checks the Steam
  command table and condition handlers. GetItemCount (0x1468CA1D0) reads
  the two inventory counts. GetScriptVariable (0x1468CB120) must agree
  with the matching integer in each live ExtraScript list. See
  0x146A0CE05–18 and 0x1468CB16E–1C0 and the OBSE64 CommandInfo and
  ExtraScript layouts. Each explicit sample resolves the live objects
  on the game thread. The observer never grants a key or changes a gate.

**Scope.** This is a private translation of selected paths and a test of
native gameplay. It provides no general xOBSE event dispatch, model
replacement, actor spawning, save migration or general MOO installation.
Iron and bronze remain outside the interactive trial. The script overrides
on stock wall switch 000228B7 and plate 0004BC6E include fallback code for
unrelated references. The wall switch local IDs change. Compatibility with
existing saves and unrelated quests is **unverified**. Keep the fixture in
a disposable copy.

## Findings and checks

**Measured.** The first experimental overlay with new ACTI base IDs crashed
while loading the copied save. At 0x14472F2A0 the game accessed a null
actor. The private form 0D000F42 appeared in the crash context. The
subsequent build uses existing registered base identities and replaces
only the attached scripts on two activators. All subsequent launches
with those bases loaded the cell.

**Derived.** The actor creation path through 0x1447364C0 and 0x1447B2910
and the missing actor are consistent with a missing Unreal mapping for
the custom activator. This does not establish how to register arbitrary
new assets.

**Measured.** The initial post-load comparison with stock bases rejected
the first gate. The instrumented run recorded its yaw as −3.1415925
after loading, compared with +3.14159274 before pairing. The switches
for the supplies also wrapped from 4.71238899 to −1.57079637. For seed
1871 the two plate gates moved by about 0.00024 units along Y. The
adapter keeps the pre-load checks exact. After loading, both the adapter
and the independent verifier compare yaw modulo a full turn within
0.00001 radians and require XYZ within 0.01 units. The post-load
log includes every observed pose.

**Measured.** The original installed Plugins.txt, quicksave and settings
save matched their initial SHA-256 digests. Both tests used a private
Proton prefix and a read-only game overlay. A test marker relocated the
player between stations. Each collision test used normal movement input.
The HUD called the switch “Push Block” and showed the English missing-key
message with an `[NL]` prefix. Menu localization and the inventory screen
are **unverified**.

**Host checks.** A clean Win64 rebuild matched the tested DLL byte for
byte outside the PE timestamp field. Clang and GCC host tests, ASan/UBSan
with leak detection, 130 Python tests, lint and the Win64 plugin
import/export check passed.
Negative tests cover wrong materials, missing parents, repeated activation,
wrong owner, failed readback, rollback, invalid live locals, skipped plate
stages, an early release, remote activation and impossible player routes.

## Reproduce

1. Follow [Phase 8](PHASE8.md#reproduce) with a fresh disposable profile
   and the same Steam build, copied save and original MOO 5.0.7 ESP.
   Generate the interactive fixture with the following commands in place
   of the pool generation step. The local integration test also reads the
   Remastered Oblivion.esm beside AltarESPMain.esp.

```bash
altar="$game/$data/AltarESPMain.esp"
./test.sh "$esp" "$altar"
python3 tools/gate_fixture.py --esp "$esp" --altar "$altar" --out "$w/live"
```

2. Stage the three Phase 8 bytecode sets and arm the trial. At the title
   screen, after `ready`, send `request_step "build $seed"` with `seed=1871`
   or `seed=66468`. Load the private save in Olav's Tap and Tack. Send
   `request_step inspect` and check for `checked 13 8` in gate.txt.
   Read the quest load index in native.txt. For each marker below use
   `player.moveto 0D000F37` with the last three digits replaced by the
   marker and 0D by the actual index. Close the console before interacting.
   Console commands can affect achievements.
3. Use `request_step sample` for each reading. Go to F37, record a
   baseline, press E and sample again. Go to F38 and hold W for five
   seconds while sampling once per second against the closed gate.
4. F3C faces the gold supply, F3D the silver supply. For seed 1871 take
   silver first. For 66468 take gold first. Use E and sample after each
   operation. Try F37 with the wrong key. Take the other key and check
   that both are present. Check the activation prompt and retry if the
   input had no effect. Record the successful opening at F37, then
   press E again and confirm the inventory and attempt count are unchanged.
   Return to F38, walk through the gate with W and record the crossing
   from X above 230 to below −230 at one-second intervals.
5. Start at F36. Sample once, then hold W for four seconds to enter the
   room. Sample every second during movement and for another 16 seconds
   while stationary. Once the rear gate reopens, walk backward with S for
   eight seconds to the junction wall, still sampling. Send
   `request_step stop`. Check the run and close the private game normally.

```bash
python3 tools/verify_gates.py "$pilot" --nonce "$nonce" --seed "$seed" \
  --esp "$w/live/OBScriptBridge.esp" --moo "$esp" --altar "$altar"
```

6. Repeat in another process with the other seed, a fresh nonce and clean
   probe directory. Retain the matching inputs, logs and ESP locally.
   The [verifier](tools/verify_gates.py) reconstructs the ESP, checks the
   baseline, grid and [poses](tools/verify_gate_objects.py), then checks
   the sample sequence. Each row includes the process, thread, step,
   tick, player, cell, position and yaw. Its 14 trailing integers are
   the gold and silver counts, opened latch, attempts, denials, keyed
   gate state, plate stage, front open, rear closed, markers active,
   spawn requested, released and the two supply latches. Samples
   establish positions and states at the recorded times. Input and
   animation between readings require separate observation.
