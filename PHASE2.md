# Phase 2 · Live quest variables

**Measured, 2026-12-20.** The bridge at `97bab39` ran both original
MOO functions in two Oblivion Remastered processes. The game supplied
the quest and its two writable local variables. Both runs matched classic
xOBSE on the same 4,935 regression cases and 12 additional probes. The
second run changed the quest's load index. A third launch omitted the test
quest to check the refusal path.

## Where the data lives

**Read.** MOO 5.0.7 quest 01000ED3 refers to script 01000ED4. Its two
locals are dungeonmap (1465) and dungeonmapevent (1694). Initializer
014BF478 constructs nested 30 by 30 arrays and also does other work.
The [local extractor](tools/pilot_fixture.py) takes the original compiled
bodies of functions 0151BF49 and 0151BF4A from the pinned ESP. Their
digests and the unchanged case digest are in the [Phase 1 record](EVIDENCE.md).

**Read.** In [classic xOBSE](https://github.com/llde/xOBSE/blob/99930e168e73843f412dcd3fdfae8a04f4d3bbad/obse/obse/ArrayVar.cpp#L1569-L1614)
the array manager owns the arrays, and the script slot contains the numeric
ID. [Numeric equality](https://github.com/llde/xOBSE/blob/99930e168e73843f412dcd3fdfae8a04f4d3bbad/obse/obse/ScriptUtils.cpp#L168-L176)
uses a [strict float tolerance](https://github.com/llde/xOBSE/blob/99930e168e73843f412dcd3fdfae8a04f4d3bbad/common/ITypes.h#L221-L225).
The interpreter applies this rule to the two extended comparisons. Host
tests check small positive and negative values on either side of the cutoff.

**Derived.** The new [test ESP](tools/quest_fixture.py) has one quest
and one declarations-only script. It retains the two slot numbers and
file-local IDs. The runtime index comes from the actual loaded file.
The bridge requires the attached script, expected definitions and two
distinct engine-owned records. The interpreter reads each slot through
the [native GetQuestVariable condition](QUEST_NATIVE.md) and checks the
returned double against the corresponding record. An array ID resolves
to a parent with separately allocated numeric rows in the bridge.

The Phase 1 masks now populate these arrays before each regression case.
The interpreter accepts coordinates, direction and a quest binding. It
has no mask or grid dimension input. The 12 new probes use no masks.
The test restores both initially empty slots before destroying the arrays.

## Differential checks

**Measured.** The private classic run `20261220-145643-slot1`, process 448,
used Oblivion 1.2.0416, xOBSE 22.13 and the loaded MOO plugin at index 36.
It checked both bytecode bodies in memory. The two test groups restored
the original quest values. The test save and its xOBSE companion retained
their original hashes.

**Measured.** The Remastered tests used Steam 1.512.105.0 under Proton,
the same local OBSE64 0.2.2 build recorded in Phase 1 and independent
launch identifiers. Each session closed with status 0. The Proton traces
show the executable, core and plugin in the same process. OBSE64 logged
message 2 delivery to the bridge. The Windows PID 480 was reused.

| Run | Test ESP position | Runtime quest | Callback thread | Result |
|---|---|---|---:|---|
| p2a | End of Plugins.txt | 0D000ED3 | 1388 | All checks passed |
| p2b | Before AltarESPMain.esp | 0B000ED3 | 1392 | All checks passed |
| absent | Original list, no test ESP | None | 1388 | Refused before script execution |

Both positive runs made 11,395 terrain and 3,840 event variable reads from
the interpreter during the 4,935 cases. These counts exclude binding and
diagnostic checks. The 6,772 nested calls matched the independent model.
Classic traced top-level returns only. The absent run reported
`test plugin not loaded`, left native.txt empty and produced neither
result.txt nor quest.txt.

**Measured.** A, B and C were separate 30 by 30 arrays. S was 1 by 1.
Their IDs were 572, 603, 634 and 636 in classic, and 41, 72, 103 and
134 in each bridge run. The [comparator](tools/compare_live.py) requires a
one-to-one mapping. Script return 1 means free. A zero direction selects
the inner function directly.

| Step | Terrain / event | x, y, direction | Change or observation | All three returns |
|---|---|---|---|---:|
| clear | A / B | 28, 29, 0 | All cells start at zero | 1 |
| terrain | A / B | 28, 29, 0 | A[28][29] becomes 7.5 | 0 |
| replace | C / B | 28, 29, 0 | Only the terrain ID changes | 1 |
| event | A / B | 29, 29, 0 | B[29][29] becomes −2.25 | 0 |
| replaceEvent | A / C | 29, 29, 0 | Only the event ID changes | 1 |
| smaller | S / B | 29, 29, 0 | ar_Size now returns 1, so the cell is outside | 1 |
| first | A / B | 29, 29, 1 | First neighbor blocked, one nested call | 0 |
| both | C / B | 29, 29, 1 | Two nested calls | 1 |
| second | A / B | 29, 28, 2 | Second neighbor blocked | 0 |
| both2 | A / C | 29, 28, 2 | Both free | 1 |
| cleared | A / B | 29, 28, 2 | Both edited cells reset | 1 |
| recheck | A / B | 28, 29, 0 | Former terrain cell now free | 1 |

The bridge checked each modified cell directly after writing it. Its trace
records native IDs, arguments, returns, visit counts and slot reads. The
classic probe checked both cells and handles before and after each call.
Both bridge runs rejected a missing terrain handle (0) and an unknown
event handle (4294967295). Both native variables read back zero afterwards.

## Run fingerprints

| Artifact | SHA-256 |
|---|---|
| OBScriptBridge.dll | `845659002c8cfb5489d85ff49fc6daf1589827382bf6d61d14f6d6851bedbf39` |
| Local test ESP | `3cacf3ee32384a09dcc41faa515f87526cd64a784799f84d44922e5781ac2f12` |
| Classic live trace | `dd9b589ff8ae902bd57877887bf6615f7cb07fbed4a1eca40f9c20f6c9578908` |
| Classic regression trace | `249f4fa7cf3a9470d3a3c52868c6c00941d8b3648f39ba848a01f42506d10ac6` |
| p2a quest.txt | `ede531696b5d6dd6b6fbd47d888a80da8071d62df8336f6c7952603df22361db` |
| p2b quest.txt | `beaacb91907e5cf6f7671d8a3a4e49adac44ced90ee7cddeb344ec045dddf2ca` |
| Absent bridge.log | `7f6e6fd22b2f03aad4c58d250fa2b16933d366055fe9463b098bb5130800b31d` |

**Unverified.** This is a one-shot compatibility test. It does not run
the original MOO quest or its world initialization. Persistent arrays,
cross-frame ownership, saves, native dispatch of arbitrary MOO scripts
and native Windows execution remain untested. The array implementation
covers the two packed numeric grids used here. Both pure comparison
operands are evaluated even if the first is false.
