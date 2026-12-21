# Phase 17 · PlayGroup opens the linked gate

**Measured at `5c2ec8d`.** Remastered ran the uncut 362-byte
`MOOActivatorDungeonKeyholeOpenFunctionScript` (`01521173`) three times.
After the correct key was consumed, the script played Forward on the
switch and the gate, then returned one. The gate visibly cleared the
passage and the player walked through it.

![Measured gate approaches at Y 4096](docs/playgroup.svg)

## Live results

| Step | Inventory before | Return | PlayGroup calls | Inventory after |
|---|---|---:|---:|---|
| 4 | Neither key | 0 | 0 | Neither key |
| 8 | Silver | 0 | 0 | Silver |
| 20 | Gold and silver | 1 | 2 | Silver |

**Measured.** Both refusals showed the missing gold key in the HUD with
the same `[NL]` prefix as [Phase 16](PHASE16.md). The last attempt showed
the removal of one gold key. All three invocations ran at the switch.
The player pressed E only at the two supplies. The bridge called the
original function directly, with the player, the gold switch and the
gold key as its three arguments.

**Measured.** With only silver, the player walked from X = 512 toward
the gate at X = 0. Steps 13–17 all read X = 25.3674755 while W was held.
After opening, the player started at the same marker and walked in the
same direction. Consecutive samples went from 107.83 to −211.90 to
−529.26, ending at −845.58. Both approaches stayed within 0.001 units
of Y = 4096 at Z = 2049.76 rounded. The switch's opened flag and attempt
and denial counts, the stock gate's activation flag and the pressure
plate state all stayed zero. The [verifier](tools/verify_play.py) checks
the sequence of samples, the two distinct acquisitions, both refusals,
the return values, the change in inventory and the blocked and open paths.

The run used Steam 1.512.105, OBSE64 0.2.2, bridge version 17, seed 1871,
Windows PID 456, DataLoaded thread 1360 and nonce prefix `d638531b`.
All 91 architecture references had paired 3D objects. The game exited
normally. The installed quicksave, settings save, Plugins.txt,
AltarESPMain.esp and MOO ESP retained their initial hashes.

## What the bridge executes

**Read.** The [interpreter](src/chain_vm.cpp) receives the calling
reference and bindings through the [typed environment](src/udf.hpp).
The [decoder](src/effect_command.hpp) supports the exact two-argument
[PlayGroup Forward 1](https://cs.uesp.net/wiki/PlayGroup) form used here.
Callers without a world binding retain the previous stop at 227.

| Byte offset | Original operation | Trial binding |
|---|---|---|
| 26 | GetItemCount | Player `00000014`, gold key `0D000F40` |
| 198, 216 | RemoveItem and set the local open flag | Consume one matching key and verify the counts |
| 227 | PlayGroup with implicit receiver | Calling switch `0D000F32` |
| 240 | Call `0151A3B5` and store a Ref in slot 5 | Resolve the switch's validated XESP parent |
| 270, 282 | Test the returned Ref and dispatch the prefixed PlayGroup | Gate `0D000F31` |
| 303 | Read MOO.XPloaded | The private profile supplies zero for quest slot 604 |
| 345, 358 | SetFunctionValue and End | Return the local open flag |

**Read.** The [trial](src/play_probe.hpp) checks the link before
consuming a key and again during the original lookup. F31 and the plate
gate F34 share the base `0001E7A5`. The [native adapter](src/native_play.hpp)
validates the precise target, its cell, position and pairing. The
GetParentRef path at `146A0D5D3` through `14657E640` and `146617350`
reads ExtraEnableStateParent (type `3F`) at offset `0x18`. The setter at
`146620771` corroborates that layout. See
[OBSE64 GameBSExtraData.h](https://github.com/ianpatt/obse64/blob/09bdc6155032c19045feba876886465de0c71743/obse64/GameBSExtraData.h).

**Read.** The Steam entry at `148FBAA90` identifies command `1013`,
parameters at `148FB8D60` and handler `146A13F30`. The group table entry
`148FB0468` identifies group 3 as Forward. The handler and
[OBSE64 GameScript.h](https://github.com/ianpatt/obse64/blob/09bdc6155032c19045feba876886465de0c71743/obse64/GameScript.h#L73-L120)
agree on the command interface. The adapter checks the caller's loaded
F51 script and passes its equivalent, verified nine-byte argument block
at 281 to the handler with each resolved receiver. The native parser
cursor must advance by nine. The switch script itself is never executed
by this adapter.

**Derived.** The handler can report success at `146A143BB` even if it
skips the animation dispatch at `146A142C9–146A14304`. The stock gate
script `0004CAEE` in AltarESPMain.esp at file offset `0xEBAAF` sets its
own latch during Activate. This explains why the trial checks movement
and separately requires the old [Phase 9](PHASE9.md) activation counters
to stay idle.

**Scope.** The private XESP binding supplies the result of the gate
lookup. MOO's general search through its dungeon arrays and cell
references in `0151A3B5` remains outside the interpreter. The original
OnActivate event and model selection are outside this run. The first
remaining static gap in the opener is the optional XP call to
`01538432` at 318, which this profile skips. **Unverified** are XP,
other PlayGroup variants, NPC pathing, persistence across reloads,
repeated use of the opened switch and a classic differential for the
opening script.

## Compatibility audit

**Measured at `5c2ec8d`.** Only the opening function changed across
the 1,899 script rows. The host entered three more paths in this script,
adding seven distinct statement offsets and 36 dispatches. A reference
prefix and its command count as one dispatch at the prefix.

| Evidence | [Phase 16](PHASE16.md) | Phase 17 |
|---|---:|---:|
| Original scripts inspected | 1,899 | 1,899 |
| Function headers bound on host | 1,728 | 1,728 |
| Bound with Ref arguments | 1,018 | 1,018 |
| Whole script bodies entered by host | 32 | 32 |
| Other scripts with fragments entered | 3 | 3 |
| Scripts without observed body execution | 1,864 | 1,864 |
| Distinct script and statement offsets | 1,149 | 1,156 |
| Host statement dispatches | 170,014 | 170,050 |
| Opening function invocations on host | 46 | 49 |

**Read.** Outer SCDA statements and SCTX with strings and comments
removed agreed on 18 PlayGroup sites across 10 scripts. Eleven sites in
seven scripts use Forward 1, five implicit and six prefixed. Only the
opening function has a tested world binding. No other script receives
credit for this trial.

**Measured.** The combined report includes the retained 40 read-only
container cases from Phase 15, six player cases from Phase 16 and three
new player cases. Each run has a different nonce and directory.
The 4,935 classic comparisons and 12 live array probes cover the original
pair with the retained classic capture. The new player run also passed
the 12 array comparisons independently.

## Reproduce

Use the [local prerequisites](README.md#run-locally). Keep all game
files, script inputs, saves and captures private.

```bash
./test.sh "$ESP" "$ALTAR"
./audit-moo.sh --esp "$ESP" --out build/my-host-audit
```

Follow the [Phase 15 player setup](PHASE15.md#player-trial) through
staging `player.bin` and `trial.txt`. Use a fresh private profile, the
player overlay and a copied save. **Never load a save with the container
overlay.** Leave out `effects16.txt`. Before launch, authorize this run.

```bash
cp "$pilot/nonce.txt" "$pilot/play17.txt"
```

Use [numbered requests](PHASE3.md#private-in-game-procedure) and the
[Phase 9 markers](PHASE9.md#reproduce) with the actual load index.
Wait for each request. Do not send commands during loads or transitions.
Use normal movement for both approaches and keep the pressure plate idle.

1. At the title screen after `ready`, request `build 1871`. Load the
   copied Olav's Tap and Tack save and request `inspect`.
2. Go to F37. Request `sample`, `unlock gold` and `sample`. Do not press
   E at this switch.
3. Go to F3D, activate the silver supply and request `sample`. Repeat
   step 2 with silver in the inventory.
4. Go to F38 and request `sample`. Walk forward against the closed gate
   while taking seven consecutive one-second samples. Confirm repeated
   contact with the gate.
5. Go to F3C, activate the gold supply and request `sample`. Repeat
   step 2 with both keys. Wait for the gate to clear.
6. Return to F38 and request `sample`. Walk forward through the gate,
   taking five consecutive one-second samples. Request `stop`. Verify
   the run using the independently recorded launch nonce.

```bash
python3 tools/verify_play.py "$pilot" --nonce "$nonce"
./audit-moo.sh --esp "$ESP" --out build/my-play-audit \
  --play "$pilot" --play-nonce "$nonce" --require-play
```

To reproduce the combined coverage, add the same three PlayGroup options
to the [Phase 16 combined audit](PHASE16.md#reproduce) using separate
variables for the new player directory and nonce.

**Measured.** The Win64 plugin built and passed its import and export
checks. Clang, GCC, ASan/UBSan with leak detection, 230 Python tests,
Ruff and formatting checks passed. Regenerating the private inputs and
replaying the three captures reproduced the combined report byte for byte.

| Artifact | SHA-256 |
|---|---|
| Combined report | `79bde9d41592687b6f17edf3767078545e626b957c3de1d3f2df214bb922c6c6` |
| Win64 DLL | `a9a930566fe442f4b1843d0fd44a51fbd4967c40f03c5ad02ef559c4f05df7e3` |
| Player overlay | `0da4370685291483122c4a1fe3806a6f2e051f3f110e81373e01656d61c61819` |
