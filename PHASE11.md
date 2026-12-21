# Phase 11 · Saving and returning to a cleared encounter

## What the saves contain

**Measured.** The first private Steam 1.512.105 launch (process 460,
thread 1364, nonce prefix `9f651ece`) built the silver encounter
with seed 66468. All 91 pieces paired, the gate inspection checked
13 poses and eight pairs, and the four opponents were alive in combat
at step 22. The boss died first. The rear gate stayed closed until
the remaining three skeletons died. At step 37 the wall switch refused
the player. Both items were still on the Lich Lord. This is save A.

| First process | Step | Boss keys / potions | Player keys / potions | Exit |
|---|---:|---:|---:|---|
| Save A after denial | 37 | 1 / 1 | 0 / 0 | closed |
| Take all | 39 | 0 / 0 | 1 / 1 | closed |
| Use key | 40 | 0 / 0 | 0 / 1 | open |
| Load A after walking through | 46 | 1 / 1 | 0 / 0 | closed |
| Take all again | 52 | 0 / 0 | 1 / 1 | closed |
| Save B after using the key | 53 | 0 / 0 | 0 / 1 | open |
| Load B after walking through | 59 | 0 / 0 | 0 / 1 | open |

**Measured.** Both quickloads restored the same switch position
(512, 3584, 2049.75537) from X = −756.20 and −841.48 respectively.
After the first load the gate physically stopped the player. X fell
from 512 to 248.58 and then stayed at 25.36736 for two consecutive
samples while W was held. After taking the restored loot and opening
the gate a second time, the player crossed X = 0 again. The lock
had two attempts, one denial and one opening. The pressure plate
remained at −1 and all four enemies remained dead after each load.

| Private quicksave | SHA-256 at save and load |
|---|---|
| A | `57819748d496f3553a0493e1d0d53dea078345d34f8fcf6de0aa33bae48cbf37` |
| B | `ea50a435af35e47874863e72b2dc956a3a4bf98364105ee2a8f0799691d4f9cb` |

## Cold load and re-entry

**Measured.** The second launch (process 456, thread 1360, nonce
prefix `11e9a7f7`) used a fresh Proton profile with B as its only
gameplay save. The SHA-256 matched B before launch. The player
returned at the same XYZ, the script reported an open gate with
one key spent, and the player had one potion. The first walk crossed
the gate to X = −631.11. The position probe at step 9 read cell
000231AD. After returning to the entry, steps 10–25 recorded the
walk over the plate into the room from Y = 3584 to 1652.29. The
group stayed dead. No additional key or potion appeared and the
player could walk through the exit a second time to X = −717.93.

The [verifier at bbd5187](tools/verify_resume.py) passed 57 first-run
samples and 27 cold samples plus the outside position. Both processes
closed normally. The installed quicksave, settings save and Plugins.txt
retained their original digests. Both runs used the [Phase 10
DLL and silver ESP](PHASE10.md#game-evidence). Each passed the room
suite and the comparison of 12 earlier array probes against retained
classic observations. Neither comparison covers encounter persistence.

## What the test covers

**Read.** [The verifier](tools/verify_resume.py) reuses the [Phase 10
checks](tools/verify_encounter.py). It checks both possible histories
through the loot transfer and key use, with the same original fight.
It requires exact save digest matches, independent trial tokens,
a stop at the restored gate, and a return to the saved location.
The cold trial must leave cell 000302F4, visit TestingHall (CELL
000231AD at offset 0232FEF6 in the local Oblivion.esm), re-enter
the room, walk across the pressure plate and pass the keyed exit
again. Only a position request may observe the outside cell.
Actor death and tracked inventory must persist. Ragdoll poses
and rendering flags are transient and excluded from equality.

**Derived.** The scene is regenerated before loading from the same
seed, pinned ESP and private bytecode. The native save restores
the changed game state. No sidecar writes the inventory, revives
actors or opens the gate. The bridge does not serialize the
temporary quest grids. The loader still needs the matching fixture
and an explicit build request at the title screen.

**Scope.** The controlled fight used god mode and targeted console
kills. The operator opened the corpse menu and moved between
stations by console. R took the loot, E operated the switch and W
tested the passages. The samples cannot establish input provenance.
A complete win in normal combat, gold save persistence, mid-fight
saves, long-term cell resets, changing seeds or load orders and
a player-safe installation remain **unverified**. No timings here
are performance measurements.

## Reproduce

Use the [private Proton environment](PROTON.md) and the [Phase 10
encounter](PHASE10.md#reproduce). Use a disposable profile for each
process. Do not mount the player's save directory writable. Keep each
run's ESP as `OBScriptBridge.esp` in its archived trial directory. Keep
the six bytecode inputs, loader logs and save files private.

Use the [numbered requests](PHASE3.md#private-in-game-procedure). Set
`saves` to the private SaveGames directory. Read the file only after
the save has finished. Record its digest independently at each step.

```bash
record_save() {
  test "$(realpath "$saves")" = "$saves" || return 1
  local digest
  digest=$(sha256sum "$saves/quicksave.sav") || return 1
  printf '%s %s %s\n' "$nonce" "$1" "${digest%% *}" >> "$pilot/save.log"
}
```

1. Build the silver encounter with seed 66468. Load the starting save
   and inspect the scene. Complete the Phase 10 fight up to and including
   the denial at F37. Keep the key and potion on the corpse. Save with
   F5, wait for the file and run `record_save save-a`.
2. Take both items from F61, use the lock at F37 and cross the passage
   from F38. Sample each interaction and the walk as in Phase 10.
   Run `record_save load-a`, use F9 and wait for gameplay. Sample the
   player at F37 before any movement or activation.
3. Go to F38 and hold W for four seconds while sampling once per
   second. The closed gate should block the walk. Loot the restored corpse and operate the lock again. Sample the
   opened gate at F37. Save with F5, then `record_save save-b`. Walk
   through the passage again and sample the displacement. Run
   `record_save load-b`, press F9 and sample the return to F37. Stop
   the trial, close the game and archive this directory as `first`.
4. Supply B as the only gameplay save to a fresh prefix with a new
   nonce. Run `record_save cold-b`. Build the same seed before loading
   B, inspect the room, sample at the switch and repeat the crossing.
5. Enter `coc TestingHall`. Once the new cell is visible, send one
   `position` request. Return via `player.moveto 0D000F36` using the
   actual prefix of the private ESP. Wait for the cell to load. Walk
   across the plate and wait in the room. Sample once per second from
   the entry through the walk and for at least five seconds beyond
   the plate. Repeat the walk from F38. Stop and keep this trial as
   `second`. Avoid sending any request during a transition.

```bash
python3 tools/verify_resume.py "$first" "$second" --seed 66468 \
  --nonces "$(cat "$first/nonce.txt")" "$(cat "$second/nonce.txt")" \
  --moo "$esp" --altar "$altar"
```
