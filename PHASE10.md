# Phase 10 · Enemies and boss loot

**Measured.** In two private Remastered sessions the plate woke the
group selected for the generated room. Each boss alone carried the
matching key and one healing potion. Killing the boss left the rear
gate closed while the skeletons were alive. After the last death the
plate released the rear gate. The player took the loot from the boss,
spent the key at the wall switch and walked through the keyed gate
with the potion still in inventory.

![Enemy positions and the two gate sequences](docs/encounters.svg)

## Game evidence

Steam 1.512.105 with OBSE64 0.2.2 under Proton, plugin version 10
from `5569500`. Both runs used private quest 0D000ED3. The bridge
built the scene from its in-memory inputs while rooms.txt and the six
bytecode files were withheld. Each run checked 91 paired pieces,
13 gate and marker poses and eight paired interactive objects.
The 15 room traces passed, all 90 quest locals were restored and
12 live probes matched retained classic xOBSE results. Those probes
cover earlier array operations. A classic comparison of the new
encounter scripts remains **unverified**.

| Observation | Gold | Silver |
|---|---:|---:|
| Seed | 1871 | 66468 |
| Process / thread | 456 / 1364 | 452 / 1360 |
| Nonce prefix | 184d171f | 9da1f409 |
| Samples | 49 | 53 |
| Boss reference | 0D000F65 | 0D000F61 |
| Live group in combat at step 22 | 7 of 7 | 4 of 4 |
| First observation of dead boss with key and potion | 30 | 30 |
| Remaining enemies when the counter updated | 6 | 3 |
| First zero count / rear gate release steps | 37 / 40 | 40 / 43 |
| Interval between those samples | 3.005 s | 2.996 s |
| Loot taken / key spent steps | 45 / 46 | 49 / 50 |
| Last X after crossing the gate at X = 0 | −816.43 | −889.50 |

**Measured.** Both runs reached stages 2, 3, 4, 5, 6 and −1.
The silver lock refused the player at step 47, with the whole group
dead and the key still on the corpse. At step 49 the key and potion
had moved from the Lich Lord to the player. Step 50 recorded one
successful opening, one prior denial, zero keys and one potion.
The release intervals above measure sampled states. The transitions
themselves can happen between samples.

**Measured.** The player used god mode. Targeted console commands
killed the actors and opened the corpse menu. The player took all
items with R, used the lock with E and walked through with W.
Console travel moved the player between stations. The game supplied
the inventory transfers. No items were added to the player by a test
command. The Phase 9 supply latches stayed zero.

At step 22 every actor was alive, paired, had 3D and reported combat
on the same floor as the player. The skeletons remained near their
starting positions while the player stood at the entrance. We saw
movement at close range. Long-distance pursuit and a win in normal
combat remain **unverified**. The UI showed an `[NL]` prefix for the
custom names. The stock wall switch still reads “Push Block”.

**Measured.** Tests ran in a local read-only game overlay with a
private Proton prefix. The installed Plugins.txt, quicksave and
settings save retained their SHA-256 digests. Both game processes
exited normally.

| Local artifact | SHA-256 |
|---|---|
| Plugin | `d99bffc853e0c8fb49fba06d3d3f2e711cdc68d3953cd03818660cff73bf8a62` |
| Gold ESP | `dddd77b5920b9a45624339a7cd0bf58000ba168caf77cdd57a86c7d381ba5ed0` |
| Silver ESP | `5287da9f7ff6273d8003baf36298f81414ef327805c1c73405e9e14d058e005a` |

**Host checks.** Clang and GCC host tests, ASan/UBSan with leak
detection, 160 Python tests, lint and Win64 import/export checks
passed. A fresh build from the commit matched the tested DLL
outside the PE timestamp. The public repository excludes the ESPs,
bytecode, game logs and screenshots.

## From MOO to the encounter

**Read.** The [rule extractor](tools/encounter_rules.py) requires the
local MOO 5.0.7 ESP. It checks the plate's calls to the creature spawner
(01521171) and living check (01521F1C), looks up the boss and ordinary
creature arrays in 0150BF95 and follows the selected entries in the
levelled lists. The supplied room belongs to a private cell without
MOO's outpost naming convention. For reproducibility the tests select
the Undead branch, fixed in-game day inputs and fixed draws. The host
orders event 40 markers by X and then Y. The random boss ordinal uses
that order. The original enumeration order is **unverified**.

| Controlled input | Gold | Silver |
|---|---:|---:|
| Seed | 1871 | 66468 |
| Day input | 3 | 4 |
| Difficulty / variation / table slot | 3 / 1 / 46 | 2 / 0 / 41 |
| Boss draw / ordinal | 0.75 / 6 of 7 | 0.4 / 2 of 4 |
| Boss tile | (6, 23) | (5, 26) |
| Boss | Lich 01523415 | Lich Lord 01523413 |
| Other enemies | Skeleton Champion 0152341C | Skeleton Hero 0152341A |
| Key | 0151517C | 0151517D |
| Treasure list | 01530F2A | 01530F2C |

**Read.** Both trials pick the melee skeleton entry. The level-99
treasure roll selects a potion in each case with a fixed roll of 99
against the chance of no treasure. The selected stock list 00058F36
yields one Potion of Healing (00098496). A key is granted separately.
[The creature builder](tools/encounter_creatures.py) takes ACBS, DATA,
BNAM, FULL and SPLO from the selected MOO forms. It keeps Remastered's
registered Lich and Skeleton base IDs, models, packages, factions and
ordinary inventory. The silver Lich Lord uses the stock Lich model.
The two creature overrides apply to every instance of those bases in
the private session. Keep the fixture out of normal play.

## What runs in Remastered

The [private generator](tools/encounter_fixture.py) makes one ESP per
seed. Each contains the Phase 8 pool, the Phase 9 gate references, two
creature overrides, a path grid, parked persistent actors and the
specialized scripts. The Phase 9 supply buttons remain visible but the
encounter script disables their awards. The plugin checks the entire
ESP against the requested seed. The two supplies still work in the
original Phase 9 fixture.

* **Read.** The [game thread](src/game_trial.cpp) takes the actual
  room grid from the quest transaction. For each event 40 it prepares
  one disabled ACRE in the range xx000F60 through xx000F66. The
  [placement code](src/encounter_place.hpp) checks the base, owner,
  cell, flags and unloaded state before changing any transform. It
  checks the complete batch again, writes the transforms and checks
  the result. A failed readback or failed gate publication restores
  the parked poses. All this happens before loading the cell.
* **Read.** The [plate](tools/plate_script.py) retains the MOO
  0151F5FB timer and stage transitions. Its selected commands are
  [compiled to native script](tools/encounter_script.py). On entry
  the front opens and the rear closes. After the marker delay the
  plate enables the actors and gives the boss the key and potion.
  The next interval issues StartCombat against the player. Stage 5
  recomputes group size minus the sum of GetDead every three seconds.
  Zero advances to stage 6. The next interval releases the rear
  gate. The exit keyhole still requires a separate interaction.
* **Derived.** The scan for MOO's shared clothing token 01521F1D
  becomes a count over the private references in this one group.
  Persistent actors take the place of dynamic allocation. This fixes
  membership and excludes summons. The original spawn and living
  functions are inputs to this translation. They do not execute in
  full in the bridge. General spawn, token discovery, random loot,
  other outpost types, normal combat balance and persistence across
  loads remain **unverified**.

### Native checks

**Read.** For the pinned Steam executable, the condition table starts
at RVA 08FBA4A0 with 0x50-byte entries. The
[reader](src/encounter_native.hpp) checks opcode, parameter count,
name and function address. The command layout agrees with OBSE64
GameScript.h. The two form tables at 147B8B358 and 147D6B160 agree
with GameForms.h for CREA and ACRE. GetItemCount can initialize
container changes on first use. These checks run only for explicit
samples in the opt-in trial.

| Condition | Opcode | Function RVA | Wrapper VA |
|---|---|---|---|
| GetDisabled | 1023 | 068C8760 | 146A0BA10 |
| GetDead | 102E | 068C8450 | 146A0B850 |
| GetItemCount | 102F | 068CA1D0 | 146A0CE05 |
| IsInCombat | 1121 | 068CC7E0 | 146A0E7B0 |

The trial extends the [Phase 9 sample](PHASE9.md#reproduce) with
the player's potion count and plate local 8. Each actor adds its
disabled and dead flags, gold, silver and potion counts, paired,
3D and combat flags and XYZ. The [verifier](tools/verify_encounter.py)
reconstructs the ESP, checks trial identity, live layout and gate
poses, then follows the encounter. It checks every sampled inventory
for duplicate, missing or wrong keys and conservation of the
encounter potion. Samples alone cannot identify who killed an actor
or which input transferred the items.

### The first run failed on AI placement

**Measured.** In an earlier gold run (nonce prefix 038c95d3) all seven
disabled references had the intended positions at Z = 2100. At the
first enabled sample their Z values were near −130 in the inn below
the room. All seven subsequently reported combat there. Moving the
Lich up by console allowed a diagnostic inventory check. This failed
run is excluded from the results.

**Read.** The stock path grid 00030377 at file offset 0171C320 in
Oblivion.esm has 42 points in the inn. The
[grid generator](tools/encounter_grid.py) preserves their positions
and links, then adds a separate connected component of 357 points at
Z = 2072. Edges connect immediate neighbors 128 units apart. The grid
depends on the chosen room. Only the matching ESP can be used.

**Derived.** The location of the first group near stock path points
and the change after extending this grid support a navigation-related
relocation on activation. The exact Remastered call path is
**unverified**. The verifier now requires a simultaneous observation
of the entire living group within the room's tile bounds, paired with
3D, at least three seconds into stage 5. At least one actor must be
in combat and the player must be at arena height. It also rejects
a later sample of any surviving member below the room.

## Reproduce

1. Use the [private Proton setup](PROTON.md) and [Phase 8
   procedure](PHASE8.md#reproduce) for a disposable copy of the Olav
   save. Keep autosaves off. These stock-base overrides must stay
   out of normal play. Generate the following fixture in place of
   the Phase 8 pool. Use a fresh directory, process and nonce for
   each of the two seeds.

```bash
seed=1871  # repeat with 66468
altar="$game/$data/AltarESPMain.esp"
./test.sh "$esp" "$altar"
python3 tools/encounter_fixture.py --esp "$esp" --altar "$altar" \
  --seed "$seed" --out "$w/live"
```

2. Stage the Phase 8 inputs, arm the trial, launch and wait for
   `ready`. At the title screen send `request_step "build $seed"`.
   Check for 91 references and seven or four records in actor.txt.
   Load the private save. Send `request_step inspect` and check for
   `checked 13 8` in gate.txt. Replace 0D below with the actual
   load index from native.txt. Console use can affect achievements.
3. Enable god mode with `tgm` for the controlled trial. Go to the
   entry marker with `player.moveto 0D000F36`. Record a baseline
   with `request_step sample`. Keep sampling once per second as you
   hold W for five seconds and wait at least another 14 seconds.
   Confirm that the whole group remains alive in the arena at least
   three seconds into stage 5. Capture both the actors and the HUD.
4. To reproduce controlled deaths, use `"0D000F65".kill player` for
   the gold boss or `"0D000F61".kill player` for the silver boss.
   Sample the corpse with the key and potion. Wait for the living
   count to fall while the rear gate remains closed. Issue the same
   command for each remaining private actor, using only the IDs
   recorded in actor.txt. Close the console and sample every second
   through stages 6 and −1. Keep the final corpse inventory reading.
   In the silver trial, use `player.moveto 0D000F37` and press E
   before taking the loot.
   Sample the denial while the key is still on the body.
5. Go to the corpse with `player.moveto 0D000F65` or
   `player.moveto 0D000F61`. Open the boss inventory with
   `"0D000F65".activate player` or `"0D000F61".activate player`.
   Use R in the native loot menu and sample again. Go to the lock
   with `player.moveto 0D000F37`, press E and sample the result.
   Use `player.moveto 0D000F38` to face the passage and hold W for
   five seconds while sampling once a second. Check the crossing
   from X above 230 to below −230 and send `request_step stop`.
   Verify before closing the game.

```bash
python3 tools/verify_encounter.py "$pilot" --nonce "$nonce" --seed "$seed" \
  --esp "$w/live/OBScriptBridge.esp" --moo "$esp" --altar "$altar"
```
