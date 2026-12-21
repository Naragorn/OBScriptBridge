# Phase 13 · Ref arguments and results

**Measured at `eb348cd`.** Remastered ran six original MOO 5.0.7 functions
in 38 calls through the bridge. All six take form references. Three return
a form and three branch on its identity. The host also bound and read back
all 1,438 Ref parameters across 1,018 functions. A binding test ends before
the first executable statement.

## What changed since Phase 12

| Evidence | [Phase 12](PHASE12.md) | Phase 13 |
|---|---:|---:|
| Original SCPT records inspected | 1,899 | 1,899 |
| Function headers bound and checked on the host | Unmeasured | 1,728 |
| Bound functions with Ref parameters | Unmeasured | 1,018 |
| Whole script bodies entered by the host | 24 | 30 |
| Other scripts with fragments entered | 3 | 3 |
| Scripts without observed body execution | 1,872 | 1,866 |
| Distinct script and statement offsets observed | 1,088 | 1,124 |
| Host statement dispatches | 169,076 | 169,338 |
| Remastered Ref probe calls | 0 | 38 |
| Direct classic versus Remastered comparison cases | 4,935 | 4,935 |

**Measured.** The audit classified 1,740 functions, 148 event scripts and
11 header-only scripts. Ten functions require string arguments and two
require arrays. The host rejected all twelve. The other 1,728 signatures
accepted the sentinel arguments. The test read each slot back and checked
its type and value. It uses distinct high-byte identities with the same
low 24 bits to catch truncated references and swapped argument slots.
The observer counts only statements executed by the VM. Its per-offset
counts for all 27 previously observed scripts match the Phase 12 report.

## Original functions in Remastered

| File-local FormID | Function | Calls | Expected result |
|---|---|---:|---|
| 014404FF | GetFactionItem | 16 | Seven pairs return 1 through 7, two misses return 0 |
| 014F973C | PlaceObjectOnTerrainCheckXYLocked | 5 | Three matches and two misses |
| 01508120 | EventDungeonRockFound | 8 | Six matches and two misses |
| 015EF50E | CompanionCheckWantedItemSoulGem | 3 | Second argument |
| 015EF510 | CompanionCheckWantedItemGold | 3 | Second argument |
| 015FBB93 | GetWantedNpcItemMods | 3 | First argument |

**Measured.** The private Steam 1.512.105 run under Proton used OBSE64
0.2.2, bridge version 13, Windows PID 460 and nonce prefix `5ede1fcd`.
The loader trace recorded the game, OBSE64 and bridge DLL in the same
process. OBSE64 sent message 2 to plugin 1. The native fixture quest
was `0D000ED3`. The bridge used this actual quest ID, typed null and
controlled form identities. The faction items used a simulated load
index of FD. No item or actor needed to exist for those equality checks.
The private game closed normally and the installed Plugins.txt and source
MOO ESP kept their original hashes.

**Scope.** The [fixture](src/ref_fixture.hpp) checks every result. The host
also verifies exact branch visit counts. The two companion functions have
identical code but distinct FormIDs. The 38 results use expected values
derived from the scripts. The retained classic run (PID 448) separately
matched the new Remastered run on the original pair's 4,935 cases and 12
live array probes. Classic results for the six new functions are unverified.

## How references work

**Read.** xOBSE [binds a form by value](https://github.com/llde/xOBSE/blob/master/obse/obse/FunctionScripts.cpp#L132-L152)
and [resolves a script reference](https://github.com/llde/xOBSE/blob/master/obse/obse/ScriptTokens.cpp#L605-L619)
through a table entry. The [typed API](src/udf.hpp) accepts a script view,
its sparse local declarations and its ordered SCRO/SCRV table. This entry
point has no dependency on the outpost quest. The caller keeps all views
alive and supplies one immutable mapping per load snapshot.

- A reference is a full 32-bit loaded FormID with a snapshot generation.
  A new environment invalidates old handles even when an ID is reused.
  Null has ID zero. Missing mappings, ambiguous IDs and nonzero numeric
  substitutes are rejected. The bridge deliberately fails closed here.
- The [interpreter](src/chain_vm.cpp) distinguishes classic `f` form locals
  from floats using SCRV. It resolves classic `Z`, extended `R` and local
  `V` type 4, copies arguments, supports Set, Let, equality, truth tests,
  static nested calls and typed SetFunctionValue snapshots. The typed path
  accepts ten arguments, 96 local slots, eight call levels and a shared
  10,000-statement budget. Nested argument expressions count toward depth.
- The isolated outpost path retains its existing call bindings. The typed
  path cannot dispatch object methods, dynamically select a function,
  access remote quest Ref slots, persist forms in saves or resolve arbitrary
  objects from the live game. Full MOO gameplay remains unverified.

## What remains

**Derived by joining the reports on FormID.** Phase 12 reported type 4
first on 999 functions. A further 19 functions with Ref arguments hit
the old seven-argument limit first. These two groups exhaust the 1,018.

| Next outer finding | Former type 4 group | Former argument limit group |
|---|---:|---:|
| Command with a reference prefix | 315 | 8 |
| Unsupported outer opcode | 264 | 1 |
| Direct call without a binding | 186 | 9 |
| Missing invocation context | 228 | 1 |
| Entered with no outer gap identified | 6 | 0 |

**Read.** The outer scan misses commands inside expressions. A second
diagnostic checks only the first operand in classic Set, If and ElseIf.
Among the 229 rows with missing invocation context, 136 contain 394
commands on local references in that position. The JSON field
`leading_ref_commands` records statement offset, local slot and opcode.
This is a lower bound. It does not change the outer gap classification.

The original key selector `01517A98` binds its Ref argument at slot 3.
Its first condition at byte 20 invokes CompareModelPath (`153B`) on the
reference. A read-only object command with known matching, nonmatching
and null inputs would exercise the next missing behavior. The spawner
`01521171` still calls an unbound target at byte 20.

## Reproduce

Run from the root with the [local prerequisites](README.md#run-locally).
Use an empty output directory. Generated inputs, logs and reports are private.

```bash
./test.sh "$ESP" "$ALTAR"
./audit-moo.sh --esp "$ESP" --out build/my-host-audit
```

For game evidence, stage the [private Proton run](PROTON.md) including
the expanded cases and all [room inputs](PHASE6.md#reproduce). Add
the six pinned scripts to the probe folder before starting the game.

```bash
python3 tools/ref_fixture.py --esp "$ESP" --out "$pilot"
```

After DataLoaded and suite completion, use the independently recorded
launch nonce. Check the process and loader logs as in the Proton notes.

```bash
python3 tools/ref_fixture.py --verify "$pilot" --nonce "$nonce"
./audit-moo.sh --esp "$ESP" --out build/my-game-audit \
  --game "$pilot" --nonce "$nonce" --require-refs \
  --classic "$classic" --classic-pid "$classic_pid"
```

The report keeps `host_bound`, `vm`, `remastered_ref_cases` and
`classic_top_level_cases` separate. Older game evidence without either
Ref file remains usable when `--require-refs` is omitted. Partial evidence
fails verification. The host-only report records zero game cases.

**Measured.** The host report was identical under Clang and GCC. The
combined report reproduced byte for byte from the retained game logs and
regenerated inputs. Its SHA-256 was
`1b40e3d338c84c35e21bef43d371ffae44e9608130bbb46dcca9265f9007e957`.
The Win64 build, Clang and GCC host suites, ASan/UBSan with leak detection,
190 Python tests, Ruff and formatting checks passed.
