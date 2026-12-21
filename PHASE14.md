# Phase 14 · Object commands on references

**Measured at `b2b5a84`.** Remastered ran the original MOO key selector
eight times through the bridge. All eight results, 17 model reads and eight
path strings matched the predictions. The private overlay supplies four
original MOO paths and four variations that test the comparison rules.

## The original script

**Read.** MOO 5.0.7's `MOOActivatorDungeonKeyholeGetKeyFunctionScript`
(`01517A98`) takes one Ref parameter in local slot 3. SCRV entry 1
selects it as the receiver for CompareModelPath (`153B`) at statement
offsets 20, 70 and 122. The first matching branch assigns the key in
slot 4. Bronze is the fallback. The function returns a typed form.
The [extractor](tools/model_fixture.py) preserves the 212 bytes of script
code and pins the 300-byte package including its reference table.

| Model in the private overlay | Expected key | Comparisons |
|---|---|---:|
| Original Gold path | Gold | 1 |
| Original Silver path | Silver | 2 |
| Original Iron path | Iron | 3 |
| Original Bronze path | Bronze | 3 |
| Mixed-case Gold name | Gold | 1 |
| Silver name followed by `.bak` | Silver | 2 |
| `KeyholeGoldX.nif` | Bronze | 3 |
| Iron and Silver names in the same path | Silver | 2 |

**Derived.** The last case tests branch order. Silver is tested before
Iron even though the Iron name occurs earlier in the path. Assignment
counts at offsets 57, 109, 159 and 178 must be 2, 3, 1 and 2. Branch
headers are dispatched even when an earlier match skips the comparison.
The host checks visit counts separately from the model reads.

## Interpreter and native boundary

**Read.** xOBSE [selects the object and its model](https://github.com/llde/xOBSE/blob/master/obse/obse/Commands_Inventory.cpp#L2561-L2620)
and [searches for a substring](https://github.com/llde/xOBSE/blob/master/obse/obse/GameTypes.cpp#L55-L62).
Its [extended evaluator](https://github.com/llde/xOBSE/blob/master/obse/obse/ExpressionEvaluator.cpp#L708-L722)
validates a calling reference. In classic Steam 1.2.0416, the path at
`004FABE6–004FABFE` handles an unresolved local reference with numeric
zero. The check at `004FAD66–004FAD74` accepts form types 31–33 hex as
the calling reference.

- The [VM](src/chain_vm.cpp) dispatches classic `r[index]X` expressions
  and extended `X` expressions with an embedded receiver. The
  [command](src/object_command.hpp) searches case-insensitively for an
  ASCII literal up to 255 bytes. Slashes stay distinct. Empty strings
  never match. An explicit non-null form argument takes precedence.
- A null classic local receiver produces zero. A null or base-only
  extended receiver fails, including when a second argument is present.
  Unknown objects, stale identities, malformed arguments, dynamic
  strings and unsupported commands fail closed. There is no implicit
  calling object in a standalone typed call.
- The [object source](src/udf.hpp) receives loaded FormIDs. The native
  [probe](src/model_probe.hpp) accepts eight placed references in one
  load snapshot. On each comparison it checks the REFR, owner, cell,
  flags and ACTI base pointer and reads the base's model path. It checks
  the returned KEYM against the loaded forms. This runs synchronously at
  DataLoaded. The host supplies test paths in its own build.

**Read.** Steam Remastered 1.512.105, executable SHA-256
`b7be7e6ebe9424f6fdf274f5e7a59372de103e043ab5b66c60e021c0c89df457`.
The [native reader](src/model_native.hpp) reuses the quest lookup at
RVA `066114B0`. The ACTI constructor at `14693C116` and `14693C148`
and RTTI at `148727410` agree on TESModel at +0x60. The constructor sets
type 0x12 at `14693C15A`. Code at `1467D5DCC` and `1467D5DE4` reads
length and pointer at +0x10 and +8 relative to TESModel. The allocation,
copy and field stores at `146562EE4–146562F5A` account for a terminator
beyond capacity and 16-bit length and capacity at +8 and +0xA of the
string. Cross-checks in OBSE64 cover the [model](https://github.com/ianpatt/obse64/blob/09bdc6155032c19045feba876886465de0c71743/obse64/GameForms.h#L369-L380),
[string](https://github.com/ianpatt/obse64/blob/09bdc6155032c19045feba876886465de0c71743/obse64/GameTypes.h#L24-L34)
and [lookup](https://github.com/ianpatt/obse64/blob/09bdc6155032c19045feba876886465de0c71743/obse64/GameForms.cpp#L6).

## Game evidence and limits

**Measured.** The private Steam run under Proton used OBSE64 0.2.2,
bridge version 14, Windows PID 456 and nonce prefix `3814548e`. The loader
trace placed the executable, OBSE64 and bridge DLL in the same process.
OBSE64 delivered message 2 to plugin 1. The native quest was `0D000ED3`.
The plugin read REFRs `0D000F60–0D000F67` in cell `000302F4` and their
bases `0D000F70–0D000F77`. The [private overlay](tools/model_overlay.py)
maps MOO keys `0151517C`, `0151517D`, `0151517E` and `0151517B` to
`0D000F40–0D000F43` in Gold, Silver, Iron, Bronze order. They use stock
key art. The overlay contains no model assets. The game closed normally.
The installed MOO ESP, Plugins.txt and AltarESPMain.esp hashes were unchanged.

**Unverified.** This test stops at DataLoaded. It does not enter the cell,
load a save, render the keyholes or dispatch OnActivate. The earlier
[gate adapter](PHASE9.md) is unchanged. The typed interpreter supports
one object command in expressions. Standalone reference-prefixed
statements and arbitrary live objects remain outside this test. The
eight predicted keys have no independent classic game run. The separate
4,935 classic comparisons and 12 live array probes use the original
two functions and the retained classic capture from PID 448.

## Coverage

| Measured evidence | [Phase 13](PHASE13.md) | Phase 14 |
|---|---:|---:|
| Original SCPT records inspected | 1,899 | 1,899 |
| Function headers bound on host | 1,728 | 1,728 |
| Bound functions with Ref arguments | 1,018 | 1,018 |
| Whole script bodies entered by host | 30 | 31 |
| Other scripts with fragments entered | 3 | 3 |
| Scripts without observed body execution | 1,866 | 1,865 |
| Distinct script and statement offsets | 1,124 | 1,135 |
| Host statement dispatches | 169,338 | 169,402 |
| Remastered Ref probe calls | 38 | 38 |
| Remastered key selector calls | 0 | 8 |

**Measured.** Joining by FormID and excluding the new
`remastered_model_cases` field, only `01517A98` changed. Its 64 dispatches
cover all 11 executable statement offsets. Entering a whole body in the
audit does not imply coverage of every branch or every dependency.

**Read.** The audit's `leading_ref_commands` field identifies 175 sites
of `153B` in 53 scripts. It examines the first operand of classic Set,
If and ElseIf on local references. A separate count of CompareModelPath
tokens in SCTX after removing semicolon comments found 328 sites across
70 scripts. Per-script counts agreed with occurrences of bytes `3B 15`
in SCDA. Of these, 322 calls in 64 scripts use a quoted literal and
six in six scripts use a dynamic string. These counts describe usage.
Only the selector has observed execution of this command.

**Derived.** The next step toward unlocking is the inventory check in
`MOOActivatorDungeonKeyholeOpenFunctionScript` (`01521173`). The statement
at offset 26 uses [GetItemCount](PHASE10.md) (`102F`) on local
slot 2. The first unsupported outer opcode is `160E` at offset 91.

## Reproduce

Use the [local prerequisites](README.md#run-locally). Set `ESP` to the
original MOO 5.0.7 ESP and `ALTAR` to AltarESPMain.esp beside Oblivion.esm.
Use fresh output directories. Keep all generated inputs and reports private.

```bash
./test.sh "$ESP" "$ALTAR"
./audit-moo.sh --esp "$ESP" --out build/my-host-audit
```

For game evidence follow the [private Proton procedure](PROTON.md) through
the expanded cases. Replace its quest generation command with the first
command below. Add the five packages to the pilot directory before launch.

```bash
python3 tools/model_overlay.py --esp "$ESP" --altar "$ALTAR" --out "$w/live"
for tool in chain generator rooms ref model; do
    python3 "tools/${tool}_fixture.py" --esp "$ESP" --out "$pilot"
done
```

Continue with the private Plugins.txt and Bubblewrap overlay. **Stop after
DataLoaded and suite completion. Do not load a save or start a new game.**
The placed references have no Unreal actor mappings. Check the loader
logs, the independently recorded launch nonce and the [classic capture](PHASE2.md).

```bash
python3 tools/model_fixture.py --verify "$pilot" --nonce "$nonce"
./audit-moo.sh --esp "$ESP" --out build/my-game-audit \
  --game "$pilot" --nonce "$nonce" --require-model \
  --classic "$classic" --classic-pid "$classic_pid"
```

The check requires model evidence and all six Phase 13 probes from the
same run. The host report records zero game cases. Older captures without
model files can still be checked by omitting `--require-model`.

**Measured.** The combined report reproduced byte for byte from the
retained logs and regenerated inputs. SHA-256 digests for this run follow.

| Artifact | SHA-256 |
|---|---|
| Report | `5683a575b19cd76b7d27a1cf529f48df3b7e1d5f7344c3fc75cef58e6845d81c` |
| Win64 DLL | `62f617f6e0fb7bb96ad4ed066b26116a4cf0f7cbd73e84780ca25718def58f6b` |
| Private overlay | `923f8dea8c5ef4723645b2dc1929ed5b5aa4f789131a64948bfa45ee38edc606` |

The Win64 build, Clang and GCC host suites, ASan/UBSan with leak detection,
199 Python tests, Ruff and formatting checks passed.
