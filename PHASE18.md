# Phase 18 · Original MOO gate search

**Measured at `6a724fe`.** Remastered entered the uncut 392-byte body of
`MOODungeonActivatorGetGateFunctionScript` (`0151A3B5`) as a function
called by the original opener (`01521173`). The search visited seven
activators in the loaded cell. It returned the keyed gate and the player
walked through it. The bridge supplied one row of test data for the
six quest arrays. The run did not initialize those arrays from MOO.

## Live trial

The private copy used Steam 1.512.105, OBSE64 0.2.2, bridge version 18,
Windows PID 456, DataLoaded thread 1360, nonce prefix `24f53a9d` and
seed 1871. The player loaded a copy of the Olav's Tap and Tack save.
The [opening trial](PHASE17.md) invoked the function at the gold switch.
Only the two supply switches were activated with E.

**Measured.** The player received the gold key message both with no key
and with silver alone. The closed gate blocked five consecutive samples
at X = 25.36753. With both keys, the opener consumed one gold key and
kept silver. The switch animation ran first. The lookup at byte 240
entered the original gate search. GetBaseObject returned `000228B7`
for switch `0D000F32`. The table lists every subsequent reference and
base recorded by the search in order.

| Request | Reference | Base |
|---|---|---|
| GetFirstRef 18 | `0001FD10` | `0006717D` |
| GetNextRef 1 | `0D000F3B` | `000228B7` |
| GetNextRef 2 | `0D000F3A` | `000228B7` |
| GetNextRef 3 | `0D000F39` | `000228B7` |
| GetNextRef 4 | `0D000F35` | `00052022` |
| GetNextRef 5 | `0D000F32` | `000228B7` |
| GetNextRef 6 | `0D000F31` | `0001E7A5` |

The numbers after GetNextRef identify successive calls. The command
takes no arguments. The returned reference supplied the receiver of
the second PlayGroup. The opener returned one. The gate visibly cleared
the corridor. With W held from the same marker, player X went from
450.36 through 136.32, −181.05 and −499.38 to −816.23. The stock gate,
switch and plate counters stayed idle. The game exited normally. The
original quicksave, settings save, Plugins.txt, AltarESPMain.esp and
MOO ESP retained their initial hashes.

## Search semantics and limits

**Read.** The [search interpreter](src/search_vm.hpp) uses the original
SCDA, local declarations and reference bindings. It handles the two
loops, comparisons, indexed form reads, Break and the returned Ref.
Slots 1706 and 1707 are the gate and lever arrays. Slots 1717–1720
hold the bronze, iron, silver and gold keyhole arrays. The
[private binding](src/search_probe.hpp) reserves index zero and sets
row one to the stock gold switch and gate bases. The other four
entries are empty. This mapping reflects the test room's models.

**Read.** The [native reader](src/search_native.hpp) walks the current
interior's object list synchronously. Steam initializes the embedded
head at `146654836–14665483D`. The two loops at `146656474–1466564A2`
and `146660097–1466600BD` visit the head at CELL + `0xB8` and follow
each next pointer at + `0x08`. See [OBSE64 GameForms.h](https://github.com/ianpatt/obse64/blob/09bdc6155032c19045feba876886465de0c71743/obse64/GameForms.h)
and [GameObjects.h](https://github.com/ianpatt/obse64/blob/09bdc6155032c19045feba876886465de0c71743/obse64/GameObjects.h).
The reader checks the player cell, registered reference and base
identities, ignores deleted references and selects activators by the
type of the base at REFR + `0x50`. The scan is bounded to 4,096 nodes.

**Derived.** F31 and F34 share the same gate base. The original function
returns the first matching reference. Steam can prepend references at
`146579772–14657978C`. The [test overlay](tools/player_overlay.py)
therefore emits the first four parked records in the order F34, F33,
F31, F32, keeping their identities, models and positions unchanged.
The reader preserves the loaded list order. A preflight rejects a wrong
first gate before key consumption. XESP independently checks the returned
reference. A failed search cannot fall back to the parent in this trial.

**Unverified.** This implementation covers GetFirstRef with ACTI type
18 in one fully loaded interior. Other form types, exterior grids,
model loader queues, general array initialization, multiple concurrent
searches, the original OnActivate event and the XP path remain outside
the test. The opener still receives the gold key as an argument.
There is no new classic differential for the gate search.

## Audit

**Measured.** Only the search row changed across the 1,899 scripts.
The host exercised a deliberately shorter list with one miss before
the match. It entered the search once and dispatched 19 statements
at 17 offsets. The live trial had six misses. The report keeps host
statement counts separate from game evidence.

| Evidence | Phase 17 | Phase 18 |
|---|---:|---:|
| Original scripts inspected | 1,899 | 1,899 |
| Function headers bound on host | 1,728 | 1,728 |
| Bound with Ref arguments | 1,018 | 1,018 |
| Whole script bodies entered by host | 32 | 33 |
| Other scripts with fragments entered | 3 | 3 |
| Scripts without observed body execution | 1,864 | 1,863 |
| Distinct script and statement offsets | 1,156 | 1,173 |
| Host statement dispatches | 170,050 | 170,069 |

**Read.** A scan of command tokens and a per-script comparison with
SCTX excluding quoted strings and comments found GetBaseObject at 173
sites in 131 scripts, GetFirstRef at 96 sites in 78 scripts and
GetNextRef at 144 sites in 102 scripts. These are usage counts.
Only the tested gate function gains execution credit.

## Reproduce

Use the [local prerequisites](README.md#run-locally) and keep all
captures, saves and generated files private. Run the host checks first.

```bash
./test.sh "$ESP" "$ALTAR"
./audit-moo.sh --esp "$ESP" --out build/my-host-audit
```

Follow the [Phase 17 player trial](PHASE17.md#reproduce) in a fresh
private profile. Replace its player overlay generation command with
the first command below. After staging player.bin, trial.txt and
play17.txt, add the search input with the second command before launch.

```bash
python3 tools/player_overlay.py --esp "$ESP" --altar "$ALTAR" --out "$w/live" --order reverse
python3 tools/verify_search.py "$pilot" --esp "$ESP"
```

Repeat the Phase 17 numbered requests, supply activations and both
walks. The [verifier](tools/verify_search.py) checks the full opening
trial, script digest, matching session and the search record. It requires
a nonmatching candidate before the gate to exercise GetNextRef.

```bash
python3 tools/verify_search.py "$pilot" --nonce "$nonce"
./audit-moo.sh --esp "$ESP" --out build/my-search-audit \
  --search "$pilot" --search-nonce "$nonce" --require-search
```

To include retained comparisons, add these three search options to
the [Phase 17 combined audit](PHASE17.md#reproduce). Use a separate
directory and launch nonce for each of the four captures. The retained
classic comparisons still cover the original pair.

**Measured.** The Win64 build, import and export checks, Clang and GCC
host suites, ASan/UBSan with leak detection, 238 Python tests, Ruff and
formatting checks passed. Regenerating the inputs and replaying the
captures reproduced the combined report byte for byte.

| Artifact | SHA-256 |
|---|---|
| Combined report | `90240cd21ff1d6c9081e0e1bd3b6258cc370c388f526401898ca700e2ef8e70c` |
| Win64 DLL | `a4ec5ebd29c956319bd608b4ed71f8ff800075014ec5eee2e06edfc606403e4d` |
| Search overlay | `225e405a17e75e6436fa84b5d5f8369ae210bb6fd568700b5063b157b03df359` |
| Search input | `5a3c3110ced17083e71149841a83bc494fc68d2109f6b010fda13e5b49b50ed1` |
