# Phase 4 · From empty quest slots to a tunnel alcove

The bridge runs a guarded block of original MOO 5.0.7 bytecode that creates
the dungeon arrays. A digger then carves a tunnel in them. A second script
uses the two [Phase 2 functions](PHASE2.md) to check adjacent tiles before
writing an alcove and reserving space beside it.

## In-game evidence

**Measured on 2026-12-20.** [Code 8f330a8](https://github.com/Naragorn/OBScriptBridge/commit/8f330a8f40a8fd888b422218df90cb2ea8fc1c16)
ran in Steam Remastered 1.512.105.0 under Proton with OBSE64 0.2.2.
The tested Win64 bridge DLL had SHA-256
`7e6c2586579c237b5c3cf170bbac3f32b993ad8bd2cef678fcf06a74b7aa0660`.
The original function payloads came from the pinned local MOO 5.0.7 ESP.

| Launch nonce | Windows PID | DataLoaded thread | Native quest | Exit |
|---|---:|---:|---|---:|
| 26dc19046fe02d8656ac143198efa1b8 | 488 | 1512 | 0D000ED3 | 0 |
| 7fc6c00bfa58f63e800a212e848080e7 | 480 | 1388 | 0 |

**Measured.** The first run appended the test plugin. The second placed
it before AltarESPMain.esp. All lines following the chain.txt header
were byte-identical across the two quest indices. Each Proton trace
recorded the shipping executable, core and plugin in the corresponding
Windows process. Both OBSE64 logs confirmed delivery of message 2 to
plugin 1. The installed Plugins.txt, settings save and quicksave had the
same hashes before and after the runs.

**Measured.** In each process the 12 paths performed 49 digger moves. Eight reached the
sides function and made 14 nested tile calls. Four successful placements
wrote ten event cells in total. The 13 host slots returned to zero.
The table summarizes the observed branches.

| Input | Cases | Outcome |
|---|---:|---|
| Straight tile on a map edge | 2 | One secret and one ordinary alcove, one reserved neighbor each |
| Straight tile inside the map | 2 | One ordinary and one secret alcove, two reserved neighbors each |
| Chance draw equal to 20 | 1 | No sides call or event |
| Corner or dead end | 3 | No random draw or event |
| Occupied neighbor on either axis | 4 | First or second tile call blocks the placement |

For example, the path right, up, up creates a vertical tunnel through
(1,1). At chance draw 19 and secret draw 33 the center becomes event 13
and the two horizontal neighbors become 15. With the same path and a
chance draw of 20, no events are written. A draw of 32 on the secret
decision selected 14 in the corresponding successful cases.

**Scope of comparison.** The retained classic xOBSE run from Phase 2 checks
the 4,935 base decisions and twelve mutable array probes. The new tunnel
and alcove results were compared with an independent Python model.
A full classic-versus-Remastered replay of the new scripts remains
unverified. Neither a player save nor a full MOO load was required.

## Execution boundaries

**Read** from the pinned local ESP by [the extractor](tools/chain_fixture.py).
Offsets below are decimal positions within the original SCDA payloads,
with the end excluded. The test ESP contains only declarations.

| File-local ID | Script | Executed bytes | Role |
|---|---|---:|---|
| 014BF478 | MOOGetGameLoadedDungeonMapFunctionScript | 392–5959 | Entire conditional array initialization block |
| 01513625 | MOOInitDungeonEventsFunctionScript | 188–233 | Three numeric event ID assignments |
| 014C986F | MOODungeonSetCurrentLocationTunnelFunctionScript | 0–577 | One digger move per invocation |
| 0151BF48 | MOOOutpostSetCurrentLocationTunnelAlcoveFunctionScript | 0–775 | Checks current tile, chooses an axis and places the event |
| 0151BF49 | MOOOutpostCheckTileEmptyToSidesFunctionScript | 0–294 | Checks one or two neighbors |
| 0151BF4A | MOOOutpostCheckTileEmptyFunctionScript | 0–226 | Reads terrain and events |

**Read.** The initializer's quest is reference 4. The third reference is
a variable and counts toward that index. The block starts with a guard on
the size of slot 1465. Its skip count is 195 statements. There are 99
`Let` assignments with `ar_Construct Array` followed by 96 `ar_Resize`
commands, then the matching `endif`. The bridge evaluates the instructions
in order. The initializer has no loop in this block.

**Derived.** The [test driver](src/chain.cpp) sequences initialization, event
ID setup, digger moves and the alcove entry point. The digger starts at
(0,0) from zero-filled vectors. Its original instructions write the terrain
and advance its position. The test supplies direction inputs, the target
coordinate, chance 20 from the tested MOO INI and deterministic percent
draws. It never writes a terrain tile or an event directly. The last three
functions form the actual nested call chain. At offsets 209 and 506 the
alcove script has alternative conditions containing `Call` through reference
2 to the sides function. That function calls the tile function through
reference 1. Each call gets its own [frame](src/frame.hpp).

**Read.** The outpost parent 0150BF96 checks tile availability using
`ar_HasKey` on outposttileid. It references the stairs function 0150CD47,
alcove function 0151BF48 and gate function 01518845. The tile registry is
initialized separately in 0150BF95. These calls explain the boundary of
the test. The separate dungeon digger 014C986F shares the same arrays.
It does not call the alcove function itself. The rest of the loading
script, inventory operations, batch files, object references and visual
placement in the world are excluded.

## Array and quest invariants

* The [native adapter](src/quest_native.cpp) checks all 13 engine-owned
  locals by ID, name and type. Each read through GetQuestVariable must
  agree with the live record. The original two-slot test remains supported.
* The three grid roots at 1465, 1673 and 1694 have 90 distinct child
  arrays. Six additional vectors at 1476–1481 hold digger state. All 99 IDs
  must be unique. Each array has length 30. The 2,880 numeric entries
  start at zero. The other four quest slots hold the chance (1819) and the
  codes for ordinary alcoves (1735), reserved neighbors (1736) and secret
  alcoves (1737).
* At the guard a zero handle has size −1 and a valid empty array has size
  0. The host rejects foreign nonzero handles. A repeated initialization
  after the walk must allocate and resize nothing and retain the same IDs
  and digest. An occupied center must return before any additional draw.
* The [interpreter](src/chain_vm.cpp) supports packed child appends, numeric
  resizing, indexed assignments, bitwise OR, nested conditionals, early
  return and the two expression encodings used here. Root and row IDs
  refer to the same [registry](src/arrays.hpp) used by the original pair.
  All 13 slots must initially be zero and are restored before releasing the
  registry, including on script errors.
* This one-shot experiment runs at DataLoaded. It adds no per-frame work.
  Its arrays are transient. The separate [Phase 3 save test](PHASE3.md)
  covers terrain and events only. Persistent digger state, general xOBSE
  arrays and live MOO gameplay remain unverified.

**Read** in the pinned classic xOBSE implementation for comparison,
[construction and size](https://github.com/llde/xOBSE/blob/99930e168e73843f412dcd3fdfae8a04f4d3bbad/obse/obse/Commands_Array.cpp#L151-L192),
[packed insertion](https://github.com/llde/xOBSE/blob/99930e168e73843f412dcd3fdfae8a04f4d3bbad/obse/obse/ArrayVar.cpp#L287-L318)
and [resize](https://github.com/llde/xOBSE/blob/99930e168e73843f412dcd3fdfae8a04f4d3bbad/obse/obse/ArrayVar.cpp#L736-L751).

## Reproduce

Use the [build instructions](README.md#run-locally) and [private Proton
procedure](PROTON.md). Use a new directory and a fresh launch nonce.
Do not install MOO, load player saves or save with the test quest. Retain
the private pair.bin, expanded cases.bin and nonce.txt from staging. In the
private quest step replace the quest generator command with the two lines
below, keeping the same private Data overlay and Plugins.txt procedure.

```bash
python3 tools/quest_fixture.py --esp "$esp" --chain --out "$w/live"
python3 tools/chain_fixture.py --esp "$esp" --out "$pilot"
```

Launch the private copy and wait for `suite completed` in bridge.log. Then run

```bash
python3 tools/verify_chain.py "$pilot" --nonce "$nonce"
```

Keep the independent loader logs and verify the PID and exit status as
in PROTON.md. The optional chain is enabled by the additional files.
The plugin checks their hashes before using them, refuses partial sets
and never runs arbitrary replacement scripts. The [trace verifier](tools/verify_chain.py)
checks the same hashes, the base suite and the full chain.txt trace for the
specified launch. A host trace cannot pass the in-game check.

| Private input | Size | SHA-256 |
|---|---:|---|
| OBScriptBridge.esp | 1,256 | `6ec85a67fcc28a748f22915fa0844bbde22fc57804240a89678ba95e2ff7dfe7` |
| chain.bin | 8,419 | `fb3baa2eb99e776ddfea24b533d146c530965b0fb2e1c931512bdcd5d1556203` |
| tunnel.bin | 593 | `b88e52fdda2ed91d63ffd03ea4664d0a7c746460a74236ece9fc28449bedd10e` |
| events.bin | 45 | `6caff5d90d0049a7614ea5376e11a9cd01f9c24ce24dc24c9d2fb8f4f18914b9` |

**Measured on the host.** Both `./test.sh "$esp"` and
`SANITIZE=1 ./test.sh "$esp"` passed. A [seeded comparison](tests/chain_walks.py)
checked 526 paths and input combinations covering 36,608 moves. The
independent model builds an undirected graph and sums distinct exits at
each tile, while the interpreter executes the original instructions.
It compares random draw counts, axis, nested calls and result, writes,
center event and a checksum over all 2,880 values. The test trace hashes
one byte per cell with 32-bit FNV-1a. Its order is terrain, height, events
(x then y), then tunnel and room vectors by slot and index.

**Measured on the host.** Negative controls include a skip into a nested
endif, a skip past an elseif, first child at index 1, a wrong quest
reference and a different call target. A changed guard operand reversed
the empty-array check. Changing only the final resize fill affected the
final room vector. Changing the normal event ID operand changed the event
written by the alcove function. These mutations run below the production
input checks and stay in memory.
