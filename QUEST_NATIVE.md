# Remastered quest access

The adapter borrows two numeric slots in the base quest, 13 in the
[Phase 4 quest](PHASE4.md), 63 in the [Phase 5 quest](PHASE5.md) or
90 in the [Phase 6 quest](PHASE6.md).
The game owns their storage. The bridge owns
the arrays and temporarily places numeric handles in those slots. The test
ESP does not run the original MOO quest script. The bridge reads the original
function bodies separately.

## Scope and evidence

**Read** applies to the Steam 1.512.105.0 Win64 shipping executable, SHA-256
`b7be7e6ebe9424f6fdf274f5e7a59372de103e043ab5b66c60e021c0c89df457`.
The addresses below are preferred virtual addresses at base `0x140000000`.
The adapter adds each RVA to the process image base. The plugin checks the
executable digest before registering the listener.

The table describes instructions and data in the installed executable.
[OBSE64][obse] and [CommonLibOB64][common] are independent layout references.
No code from the game or either project is embedded here.

| Evidence | Address | Check |
| --- | --- | --- |
| **Read** | `0x1465D2A3B–0x1465D2A42` | Loads the singleton at `0x149480018` before the call intercepted by OBSE64. See [GameData.cpp][data] and [Hooks_Data.cpp][hook]. |
| **Read** | `0x146625C7B–0x146625CA6`, `0x14662BAE0–0x14662BAFA` | The data handler has a file count at +0x1040 and eight-byte file pointers at +0x1048. The lookup accepts indices 0 through 254. See [GameData.h][layout]. |
| **Read** | `0x1467D132B–0x1467D133A`, `0x1466300AB`, `0x1467D1574–0x1467D1588` | File name at +0x28 is separate from the path at +0x12C. The compile index at +0x440 becomes the upper byte of the form ID. See [TESFile][file]. |
| **Read** | `0x1466114B0–0x14661151F` | A 32-bit ID selects a bucket. The matching node contributes its pointer at +0x10. A miss returns null. See [GameForms.cpp][lookup] and its [declaration][forms]. |
| **Read** | `0x1468CB148–0x1468CB165`, `0x1468CB19A`, `0x14662FDD1`, `0x1466EB2CB` | Form type is at +8, form ID at +0x10. Script and quest type codes are 0x0D and 0x3B. See [GameForms.h][forms]. |
| **Read** | `0x1466EACE0–0x1466EACF5`, `0x146A1CB4E–0x146A1CB6F` | The quest's editor ID string pointer is at +0xC0, its attached script at +0x38 and locals at +0xB0. See [TESQuest][quest], [TESScriptableForm][scriptable] and the quest initialization path below. |
| **Read** | `0x14662FF34–0x14662FF5D`, `0x14662FF62–0x14662FF74`, `0x146630068–0x146630072` | The script loader places the SCHR header at +0x30 and SCDA data pointer at +0x50. See [Script][script] and [SCRIPT_HEADER][header]. |
| **Read** | `0x1466EB0C3–0x1466EB0D1`, `0x14662EBB5–0x14662EBC1` | Quest initialization allocates locals for an attached script. The result stores its owning script at +0 and the live list pointer at +0x18. See [ScriptLocals][locals]. |
| **Read** | `0x14662EF41–0x14662EF96`, `0x146630057`, `0x146A1CC2D–0x146A1CC66` | Script definitions start at +0x78. Definition names are at +0x18. Each definition produces a separate 0x18-byte live record with a 32-bit ID at +0, double at +8 and integer flag at +0x10. See [ScriptVariable][variable] and [SCRIPT_LOCAL][local]. |
| **Read** | `0x1466302AE–0x1466302FA`, `0x14662F68F–0x14662F6DB` | Independent store and load paths traverse nodes with record pointer at +0 and next pointer at +8. They compare by ID and access the double at record +8. |
| **Read** | `0x148FBA4A0`, `0x148FBBD50`, `0x148FBB530` | The original command table contains GetQuestVariable (0x104F) and GetScriptVariable (0x1035). Both point to condition `0x1468CB120` at entry +0x40. GetQuestVariable has no execute pointer. See [GameScript.cpp][commands] and [GameScript.h][abi]. |
| **Read** | `0x1468CB120–0x1468CB204`, `0x146A1CC66` | The condition takes the quest as argument two, slot number as argument three and output double pointer as argument four. The quest path calls `0x14662F660`, also used by ShowQuestVars. It can return success with a zero result on an invalid target. |
| **Read** | `0x14662F66B–0x14662F68D`, `0x14662F6C2–0x14662F6CF` | The getter caches the last owner and record globally. The adapter passes the actual attached quest and never replaces an engine list. |

**Derived** from quest initialization and the list copy above, sparse slot
IDs do not require allocating thousands of dummy entries. The adapter
requires exactly two definitions for the base host, 13 for the chain,
63 for the generator or 90 for rooms,
with a separate live entry per definition. It checks
both lists by ID, including name and numeric type on the definitions, and
rechecks that the same live records are still linked before every access.
The generator layout has 15 array handles and 48 scalar slots. Its highest
ID is 1828. Signed terrain heights live inside the bridge arrays. Their
native handle fields keep the same unsigned range as the base host.
The [room layout](src/rooms_slots.hpp) preserves the 63 existing slots
and adds the difficulty array in slot 1797 and 26 scalars. Its highest
ID is 1905. Each layout is identified by its maximum ID and then checked
against the complete set of definitions and live records.

**Read** at `0x14662FF20–0x14662FF29`, the script loader delegates EDID
handling to vtable slot 0x36. For Script the vtable at `0x148620FF0`
points to `0x140D81BE0`, which returns success without storing the string.
Its slot 0x35 points to `0x1464D1B70`, a constant string getter. In contrast,
the TESQuest vtable at `0x1486352F0` selects `0x1466EACE0` for slot 0x35.
The RTTI names agree with [GameRTTI.inl][rtti].

**Derived** from these checks, script identity must come from the loaded
file index, attached script pointer, runtime ID, inert body and variable
definitions. The adapter also checks the quest's editor ID. It refuses to
bind if locals are absent. It never borrows a vanilla quest or fabricates
a replacement event list. Each binding lives for one synchronous
invocation at DataLoaded or during a [private save trial](PHASE3.md). It assumes valid engine pointers in the pinned build.

## Verification

The native reader cross-checks each returned value against its corresponding
live field. Require distinct nonzero handles and restoration to zero in the
game run. The adapter accepts only whole values in the unsigned 32-bit range.
The caller owns restoration. The host test exercises layout mismatches,
stale links, mismatched native readback and invalid writes. The host uses
synthetic records and supplies no in-game evidence on its own.

[obse]: https://github.com/ianpatt/obse64/tree/09bdc6155032c19045feba876886465de0c71743/obse64
[common]: https://github.com/libxse/commonlibob64/tree/3e5ee4fcf96593125339d0035e92be9280eb3acd/include/RE
[data]: https://github.com/ianpatt/obse64/blob/09bdc6155032c19045feba876886465de0c71743/obse64/GameData.cpp
[hook]: https://github.com/ianpatt/obse64/blob/09bdc6155032c19045feba876886465de0c71743/obse64/Hooks_Data.cpp
[layout]: https://github.com/ianpatt/obse64/blob/09bdc6155032c19045feba876886465de0c71743/obse64/GameData.h
[lookup]: https://github.com/ianpatt/obse64/blob/09bdc6155032c19045feba876886465de0c71743/obse64/GameForms.cpp
[forms]: https://github.com/ianpatt/obse64/blob/09bdc6155032c19045feba876886465de0c71743/obse64/GameForms.h
[commands]: https://github.com/ianpatt/obse64/blob/09bdc6155032c19045feba876886465de0c71743/obse64/GameScript.cpp
[abi]: https://github.com/ianpatt/obse64/blob/09bdc6155032c19045feba876886465de0c71743/obse64/GameScript.h
[rtti]: https://github.com/ianpatt/obse64/blob/09bdc6155032c19045feba876886465de0c71743/obse64/GameRTTI.inl
[file]: https://github.com/libxse/commonlibob64/blob/3e5ee4fcf96593125339d0035e92be9280eb3acd/include/RE/T/TESFile.h
[quest]: https://github.com/libxse/commonlibob64/blob/3e5ee4fcf96593125339d0035e92be9280eb3acd/include/RE/T/TESQuest.h
[scriptable]: https://github.com/libxse/commonlibob64/blob/3e5ee4fcf96593125339d0035e92be9280eb3acd/include/RE/T/TESScriptableForm.h
[script]: https://github.com/libxse/commonlibob64/blob/3e5ee4fcf96593125339d0035e92be9280eb3acd/include/RE/S/Script.h
[header]: https://github.com/libxse/commonlibob64/blob/3e5ee4fcf96593125339d0035e92be9280eb3acd/include/RE/S/SCRIPT_HEADER.h
[locals]: https://github.com/libxse/commonlibob64/blob/3e5ee4fcf96593125339d0035e92be9280eb3acd/include/RE/S/ScriptLocals.h
[variable]: https://github.com/libxse/commonlibob64/blob/3e5ee4fcf96593125339d0035e92be9280eb3acd/include/RE/S/ScriptVariable.h
[local]: https://github.com/libxse/commonlibob64/blob/3e5ee4fcf96593125339d0035e92be9280eb3acd/include/RE/S/SCRIPT_LOCAL.h
