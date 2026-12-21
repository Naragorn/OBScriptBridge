# Phase 16 · RemoveItem and MessageEx

**Measured at `6ab9ec3`.** The bridge ran the original 362-byte body of
`MOOActivatorDungeonKeyholeOpenFunctionScript` (`01521173`) six times in
Remastered. Four calls showed the missing key in the HUD. Two calls
consumed one matching key each and reached PlayGroup at byte 227.
The gate stayed closed.

## What ran in the private game

The [player trial](src/effect_probe.hpp) supplied the player, a switch
and a key to the original function. The room used the [Phase 15 player
overlay](tools/player_overlay.py), stock switch models and seed 1871.
As in the Phase 15 player trial, the test supplied the key directly.
The separate [selector trial](PHASE15.md#original-selector-and-opening-function-together)
covers model selection.

| Request | Player inventory before | Required | Observed result | Inventory after |
|---|---|---|---|---|
| 4 | Empty | Iron | HUD requested an Iron Key | Empty |
| 7 | Silver | Gold | HUD requested a Gold Key | Silver |
| 10 | Gold and silver | Gold | One gold key removed | Silver |
| 13 | Silver | Gold | HUD requested a Gold Key | Silver |
| 16 | Silver | Silver | One silver key removed | Empty |
| 19 | Empty | Silver | HUD requested a Silver Key | Empty |

**Measured.** Empty refers to the three test keys. The player activated
the silver supply before step 7 and the gold supply before step 10.
The trial checked all three quantities on each call. Separate samples on
both sides of each request confirmed the gold and silver counts, supply
latches and idle gates and plate. Each request ran on the DataLoaded
thread. All 91 generated references were paired and had 3D objects.

**Measured.** Screenshots taken during all six requests showed the four
messages and both removal notifications. The English HUD displayed a
literal `[NL]` prefix on the unlocalized messages and key names. It also
appeared on the ordinary supply pickups. The [verifier](tools/verify_effects.py)
checks the text sent to the game and the resulting inventory. Visibility
and the prefix were checked separately on screen.

The run used Steam 1.512.105, OBSE64 0.2.2, bridge version 16, Windows
PID 452, thread 1360, quest `0D000ED3` and nonce prefix `e4421a0d`.
The original quicksave, settings save, Plugins.txt, AltarESPMain.esp
and MOO ESP retained their hashes. The game exited normally.

## How the bridge handles the commands

**Read.** The [interpreter](src/chain_vm.cpp) dispatches these two
statements only when the caller provides an [effect sink](src/udf.hpp).
Read-only callers retain the [Phase 15](PHASE15.md) stop points. The
[decoder](src/effect_command.hpp) checks the operands before calling
the sink.

- A zero count for the player reaches MessageEx (`160E`) at byte 91 for
  iron or 141 for the other tested keys. The script chooses the article.
  The decoder accepts one literal format string with one `%n` or `%N`
  and a local form argument. Names come from the loaded KEYM. The script
  returns zero through End at 358. The bridge limits the formatted message
  to 255 printable ASCII bytes and rejects additional formatting or markup.
  See xOBSE's [name formatting](https://github.com/llde/xOBSE/blob/master/obse/obse/GameAPI.cpp#L799-L811)
  and [MessageEx handler](https://github.com/llde/xOBSE/blob/master/obse/obse/Commands_Game.cpp#L374-L395).
- A positive count reaches the reference prefix at 198 and RemoveItem
  (`1052`) at 202. The prefix and command count as one statement. The
  decoder resolves the receiver and item reference, then reads a positive
  signed 32-bit literal quantity. The live trial restricts this to the
  player and exactly one selected gold or silver key after a matching
  GetItemCount query. The script sets its local `open` to one at 216.
  The next statement, PlayGroup (`1013`) at 227, remains pending.

**Read.** The [native adapter](src/native_remove.hpp) checks command names,
arguments, function pointers and the player singleton. The Steam command
entries at `148FBBE40` and `148FBC070` point to RemoveItem at
`146A15BE0` and Message at `146A0F8C0`. The wrappers and
[OBSE64 GameScript.h](https://github.com/ianpatt/obse64/blob/09bdc6155032c19045feba876886465de0c71743/obse64/GameScript.h#L73-L120)
agree on the command layout and execution interface.

The parser at `146630750` checks the initialized script flag and the
integer path at `14662F380` needs real locals. The adapter verifies the
loaded private switch script F51 and its fixed references, including
player index 11 and key index 13 or 14. It checks the complete removal
statement before passing its operands at 256 or 578 to the engine.
Only the selected command is invoked. The switch activation script stays
idle. The adapter checks the final parser cursor and reads the inventory
again after dispatch. The timer stops on any error without retrying a
possible side effect.

**Read.** The [name reader](src/key_name.hpp) uses TESFullName at KEYM
+`0x48`, identified by `14693E35D` and RTTI at `14874AF98`.
`14692E1E1` and [OBSE64 GameForms.h](https://github.com/ianpatt/obse64/blob/09bdc6155032c19045feba876886465de0c71743/obse64/GameForms.h#L45-L51)
place the name string eight bytes into that component. The native
Message handler reads the counted string at `146A0F933`, substitutions
at `146A0F942` and duration at `146A0F9C0`. The adapter supplies the
formatted text, zero additional substitutions and a two-second duration.

## Compatibility audit

**Measured at `6ab9ec3`.** The host audit inspected the pinned MOO 5.0.7
ESP again. Only the opening function changed across 1,899 script rows.

| Evidence | Phase 15 | Phase 16 |
|---|---:|---:|
| Original scripts inspected | 1,899 | 1,899 |
| Function headers bound on host | 1,728 | 1,728 |
| Bound functions with Ref arguments | 1,018 | 1,018 |
| Whole script bodies entered by host | 32 | 32 |
| Other scripts with fragments entered | 3 | 3 |
| Scripts without observed body execution | 1,864 | 1,864 |
| Distinct script and statement offsets | 1,142 | 1,149 |
| Host statement dispatches | 169,962 | 170,014 |
| Calls to the opening function on host | 40 | 46 |

**Derived.** The 52 additional dispatches come from six new player cases.
The four messages return and the two removals stop before PlayGroup.
The 40 read-only checks still yield 32 returns and eight stops before
RemoveItem. The report keeps the new game session separate from the
retained Phase 15 container run (nonce prefix `2099039f`). The 4,935
classic comparisons and 12 live array probes refer to the original pair
and the retained classic capture.

**Read.** Scanning the outer SCDA statements and comparing each script
with its SCTX after excluding quoted text and comments yielded eight
RemoveItem sites in seven scripts and 131 MessageEx sites in 62 scripts.
Only the opening function has an effects binding in this audit.

**Unverified.** This does not cover every xOBSE format, item type, quantity
or owner. There is no new classic differential for the opening function.
The trials do not handle OnActivate through this function, animate the
lock, open the gate or persist the changed inventory across a reload.
The [Phase 9 adapter](PHASE9.md) still handles ordinary gate activations.

## Reproduce

Use the [local prerequisites](README.md#run-locally). Keep the ESPs,
bytecode, saves, screenshots and all run evidence private.

```bash
./test.sh "$ESP" "$ALTAR"
./audit-moo.sh --esp "$ESP" --out build/my-host-audit
```

For the live trial follow the [Phase 15 player setup](PHASE15.md#player-trial)
through staging `player.bin` and `trial.txt`. Use a fresh private profile
and a copied save. **Never load a save with the container overlay.**
Authorize the six effects for this launch before starting the game.

```bash
cp "$pilot/nonce.txt" "$pilot/effects16.txt"
```

Use the [numbered request helper](PHASE3.md#private-in-game-procedure).
Send each request separately, for example `request_step "build 1871"`.
Wait for the result of each request. Skip the Phase 15 read-only sequence.
Issue no requests during transitions. Capture the HUD after each effect.

| Steps | When | Requests in order |
|---|---|---|
| 1 | At the title screen after `ready` | `build 1871` |
| 2–5 | After loading the copied save at Olav's Tap and Tack | `inspect`, `sample`, `effect iron`, `sample` |
| 6–8 | After activating the silver supply at F3D | `sample`, `effect gold`, `sample` |
| 9–11 | After activating the gold supply at F3C | `sample`, `effect gold`, `sample` |
| 12–14 | Stay in place | `sample`, `effect gold`, `sample` |
| 15–17 | Stay in place | `sample`, `effect silver`, `sample` |
| 18–21 | Stay in place | `sample`, `effect silver`, `sample`, `stop` |

Do not activate a gate or walk on the plate. Verify with the independently
recorded launch nonce. The second command produces a report with player
evidence alone.

```bash
python3 tools/verify_effects.py "$pilot" --nonce "$nonce"
./audit-moo.sh --esp "$ESP" --out build/my-effects-audit \
  --effects "$pilot" --effects-nonce "$nonce" --require-effects
```

To include the separate [container trial](PHASE15.md#container-trial)
and the [classic capture](PHASE2.md), use distinct directories and nonces.

```bash
./audit-moo.sh --esp "$ESP" --out build/my-combined-audit \
  --game "$container" --nonce "$container_nonce" --require-inventory \
  --classic "$classic" --classic-pid "$classic_pid" \
  --effects "$pilot" --effects-nonce "$nonce" --require-effects
```

**Measured.** The Win64 plugin built and passed its import and export
checks. Clang, GCC, ASan/UBSan with leak detection, 220 Python tests,
Ruff and formatting checks passed. Regenerating the private inputs and
replaying the captures reproduced the combined report byte for byte.

| Artifact | SHA-256 |
|---|---|
| Combined report | `a03d731b3d7cfb71f93f0eb9d4cc7b617955969356264885793638735e3d690a` |
| Win64 DLL | `46422b9cf8e8ac51f331333f52506392a0e353f636b66cd5d20493979a04c106` |
| Player overlay | `0da4370685291483122c4a1fe3806a6f2e051f3f110e81373e01656d61c61819` |
