# Phase 15 · GetItemCount on a reference

## What the interpreter runs

**Read.** The bridge passes the result of the [Phase 14 selector](PHASE14.md)
to the original 362-byte body of `MOOActivatorDungeonKeyholeOpenFunctionScript`
(`01521173`). The [extractor](tools/inventory_fixture.py) preserves its
declarations, ordered references and instructions in a 498-byte package.
The host invokes the two functions in order. The OnActivate event itself
is outside this test.

- At byte 26 the script asks for the number of copies of its key.
  The calling reference is SCRV 1 (slot 2). The key is SCRV 4 (slot 4).
  Slot 3 carries the keyhole. The [command](src/object_command.hpp)
  takes one `r` argument, looks up the loaded identities and returns a
  numeric count. The caller supplies the [inventory source](src/udf.hpp).
- Zero enters the missing-key branch at 53. Non-player owners skip the
  message and reach SetFunctionValue at 345 and End at 358. Players
  reach MessageEx at 91 for iron or 141 for another key.
- A positive count takes the Else at 192. The next statement starts
  at 198 with a reference prefix followed by RemoveItem at 202. The
  [interpreter](src/chain_vm.cpp) counts this pair as one statement
  when skipping the branch. It reports the pending command before
  dispatch. A decoding error cannot stand in for reaching this point.

**Read.** In classic Steam 1.2.0416, the command wrapper at
`005028C2–005028DE` uses the parameter parser and calls `004F48F0`.
The parser at `004FAEF3–004FAF8C` handles an inventory form by reference
index. The count path at `004F4923–004F4951` returns the magnitude of the
integer quantity. xOBSE describes the inventory parameter in
[CommandTable.h](https://github.com/llde/xOBSE/blob/master/obse/obse/CommandTable.h).

**Read.** Steam Remastered 1.512.105 has its GetItemCount entry at
`148FBB350` with opcode `102F`, one parameter and condition handler
`1468CA1D0`. The [resolver](src/native_condition.hpp) checks the opcode,
name, parameter count and handler against this build. The wrapper at
`146A0CE05–146A0CE18` and the [OBSE64 command layout](https://github.com/ianpatt/obse64/blob/09bdc6155032c19045feba876886465de0c71743/obse64/GameScript.h)
agree on the calling convention. The owner is the first argument, the key
base the second and the result pointer the fourth. The path through
`1468CA217` and `146580A82` handles container bases. The helper at
`14663D620` can initialize ExtraContainerChanges on first access.

## Original selector and opening function together

**Measured at `f466df7`.** The [private overlay](tools/inventory_overlay.py)
provided five persistent references to separate containers. The same
four keyhole models were tested against every container, twice. Each
[trial](src/inventory_probe.hpp) called the original selector, passed its
typed result to the original opening function and required exactly one
query for that owner and key. The [native reader](src/inventory_native.hpp)
checked the loaded REFR, parent cell, CONT base and KEYM identity before
calling the engine. Both sweeps returned the following quantities.

| Container | Gold | Silver | Iron | Bronze |
|---|---:|---:|---:|---:|
| F80 | 1 | 0 | 0 | 0 |
| F81 | 0 | 2 | 0 | 0 |
| F82 | 0 | 0 | 3 | 0 |
| F83 | 0 | 0 | 0 | 4 |
| F84 | 0 | 0 | 0 | 0 |

All 32 misses returned zero. All eight matches reached the command
boundary at 198. No key was removed. OBSE64 0.2.2 delivered DataLoaded
to bridge version 15 on thread 1484 in Windows process 460. The launch
nonce started with `2099039f`. The quest was `0D000ED3` and the live
key IDs ranged from `0D000F40` through `0D000F43`. This trial closed at
the title screen. Its overlay has no Unreal mappings for the private
objects and must never be used to load a save.

## Player inventory

**Measured at `c0e9be0`.** A separate private game loaded a copy of the
test save at Olav's Tap and Tack. The [player overlay](tools/player_overlay.py)
uses the Phase 9 room and supplies and adds the iron KEYM needed for the
message comparison. All 91 generated references were paired. The original
script received the player (`00000014`), a switch and the corresponding
gold or silver key directly. This separate trial uses the stock switch
models. Model selection was tested with the containers above.

| Player inventory | Gold check | Silver check |
|---|---|---|
| Neither key | 0 → MessageEx | 0 → MessageEx |
| Silver only | 0 → MessageEx | 1 → RemoveItem |
| Both keys | 1 → RemoveItem | 1 → RemoveItem |

The [probe](src/player_inventory.hpp) called the original body twice
per request after the room inspection. The [verifier](tools/verify_player_inventory.py)
required the expected owner, key, quantity and stop offset, matching
inventory counts and supply latches before and after each pair of calls,
and idle gate and plate states. The HUD showed both pickups from the
supply switches. The six checks reached the correct command boundaries.
The launch used seed 1871, nonce prefix `05a851da`, Windows PID 456,
DataLoaded thread 1360 and quest `0D000ED3`. All three game processes closed normally.
The installed quicksave, settings save, Plugins.txt, AltarESPMain.esp
and MOO ESP retained their original hashes.

**Unverified.** The bridge issued neither MessageEx nor RemoveItem.
It did not animate or open the gate. The [existing gate adapter](PHASE9.md)
still handles actual activations. The probe did not activate a lock.
Iron and bronze were tested in containers. The player branch for missing
iron was tested on the host. There is no new classic game comparison for
the opening function. All 4,935 direct comparisons and 12 live array
probes still use the original pair and the retained classic capture.

## Coverage

| Measured evidence | [Phase 14](PHASE14.md) | Phase 15 |
|---|---:|---:|
| Original scripts inspected | 1,899 | 1,899 |
| Function headers bound on host | 1,728 | 1,728 |
| Bound functions with Ref arguments | 1,018 | 1,018 |
| Whole script bodies entered by host | 31 | 32 |
| Other scripts with fragments entered | 3 | 3 |
| Scripts without observed body execution | 1,865 | 1,864 |
| Distinct script and statement offsets | 1,135 | 1,142 |
| Host statement dispatches | 169,402 | 169,962 |

**Measured.** The host report adds 320 dispatches in the key selector
and 240 in the opening function. The other 1,897 script rows retained
their previous results. The opening function is marked `full-body`
because the interpreter entered the uncut script. Its row records 32
completed paths and eight stops before RemoveItem. The first unsupported
outer command remains `160E@91`. The two game sessions are kept separate.
The report counts 40 inventory calls in the DataLoaded session. The
player verifier checks six additional calls with its own launch nonce.

**Read.** A scan for GetItemCount in SCTX with semicolon comments
removed agreed per script with the compiled `X 102F` form taking one
reference index. There are 369 sites in 212 scripts. Of these, 366 in
211 scripts have an explicit owner. The owner and item are both local
references at 47 sites across 32 scripts, including the opening function.
The audit's narrower first-operand diagnostic finds 286 sites on local
receivers in 177 scripts. These are usage counts. Only the tested owners
and key forms have native bindings. Three implicit calls need a calling
context outside the current typed function API.

**Limits.** Host tests cover full numeric returns through INT_MAX and
reject invalid owners, invalid items, stale form identities and malformed
arguments. The player reader accepts the small counts used by the gate
trial. Some extended arithmetic operators still require signed 16-bit
operands. The original key check uses a classic comparison to zero.

## Reproduce

Use the [local prerequisites](README.md#run-locally). Point `ESP` at
MOO 5.0.7 and `ALTAR` at the matching AltarESPMain.esp beside Oblivion.esm.
Keep both profiles, all generated files and the game evidence private.

```bash
./test.sh "$ESP" "$ALTAR"
./audit-moo.sh --esp "$ESP" --out build/my-host-audit
```

### Container trial

Follow the [Proton procedure](PROTON.md) through the expanded cases.
Replace the quest generation command and add the six bytecode packages
before completing the private Plugins.txt and Bubblewrap setup.

```bash
python3 tools/inventory_overlay.py --esp "$ESP" --altar "$ALTAR" --out "$w/live"
for tool in chain generator rooms ref model inventory; do
    python3 "tools/${tool}_fixture.py" --esp "$ESP" --out "$pilot"
done
```

**Stop at DataLoaded. Do not start a new game or load a save.**
Check the logs and use the independently recorded launch nonce and
the [retained classic comparison](PHASE2.md).

```bash
python3 tools/inventory_fixture.py --verify "$pilot" --nonce "$nonce"
./audit-moo.sh --esp "$ESP" --out build/my-game-audit \
  --game "$pilot" --nonce "$nonce" --require-inventory \
  --classic "$classic" --classic-pid "$classic_pid"
```

The inventory verifier requires Phase 13 and 14 evidence from the same
launch. Older captures without inventory files remain usable when
`--require-inventory` is omitted.

### Player trial

Start a **separate** [Phase 9 setup](PHASE9.md#reproduce) with a fresh
prefix, launch nonce and a copy of the Olav's Tap and Tack save. Keep
the expanded cases, chain, generator and rooms packages. Replace the
gate generation command. The only opening script input here is
`player.bin`. Leave out the DataLoaded inventory and model packages.

```bash
python3 tools/player_overlay.py --esp "$ESP" --altar "$ALTAR" --out "$w/live"
python3 tools/inventory_fixture.py --esp "$ESP" --out "$w/opener"
cp "$w/opener/inventory.bin" "$pilot/player.bin"
cp "$pilot/nonce.txt" "$pilot/trial.txt"
```

Use the [numbered requests](PHASE3.md#private-in-game-procedure).
Each row below gives the requests in order. Never issue one during a
transition. Supply markers are local IDs in the private ESP. As in Phase
9, use the actual load index when moving the player to a marker.

| When | Requests |
|---|---|
| At the title screen after `ready` | `build 1871` |
| After loading the private save into the room | `inspect`, `sample`, `keys`, `sample` |
| After activating the silver supply at F3D | `sample`, `keys`, `sample` |
| After activating the gold supply at F3C | `sample`, `keys`, `sample`, `stop` |

Do not activate a gate or walk on the plate. Verify the separate trace.

```bash
python3 tools/verify_player_inventory.py "$pilot" --nonce "$nonce"
```

### Local checks

**Measured.** The Win64 plugin built and passed its import and export
checks. Clang, GCC, ASan/UBSan with leak detection, 215 Python tests,
Ruff and formatting checks passed. Regenerating the private inputs and
joining the first container capture with the classic results reproduced
the report byte for byte. The independent player check also passed from
the retained logs.

**Measured at `c0e9be0`.** The final DLL repeated the entire container
trial in a fresh process (PID 452, thread 1360, nonce prefix `1cff75a7`).
All 40 inventory records matched the first run. After excluding the
launch nonce the complete 1,899-script reports were identical. The
repeat contributes no additional cases to the totals.

| Artifact | SHA-256 |
|---|---|
| Combined report | `4efb29c6de5a69e1875d12bb73a88a49bfe2c85f152b6a13600913b9552cee63` |
| First container DLL | `b5b61b8a390d925e9051c45b84fae94cdad1b8c79aac3990533de978b937ce10` |
| Final DLL | `fc779e1355b080d56db3d0397c5a62fc9057908f350f09f608000dc2e7c953d7` |
| Container overlay | `61b64a6f3b198f2cc173199f29e40587e5af66fbe592df40219e625b6792a26a` |
| Player overlay | `0da4370685291483122c4a1fe3806a6f2e051f3f110e81373e01656d61c61819` |
