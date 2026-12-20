# Phase 3 · Persistent quest arrays

The experiment asks whether the two original MOO 5.0.7 functions can recover
their inputs from a Remastered save. The game owns the save and the quest
variables. The bridge owns the interpreter and the temporary array objects.

## Result

**Measured on 2026-12-20.** Code [5bda442](https://github.com/Naragorn/OBScriptBridge/commit/5bda442dddbf15ae4d8fba372eaacdffeccef194)
ran under OBSE64 0.2.2 with the same DLL in both processes, SHA-256
`eaf7dff2fe97b4c8a0b38357d9a2917137bb9ed414b45546ddf361013f7f8d7f`.
The original copied save had no bridge state. The first process saved A,
changed to B, then quickloaded A. It saved B, changed to A and quickloaded
B. The second process loaded A in a fresh Proton profile. A was its only
gameplay save. The first command in that process was a query.

| Read after load | Terrain [28,29] | Event [29,29] | Tile results | Sides results with nested calls | Checksum |
|---|---:|---:|---|---|---:|
| A after B | 7.5 | 0 | 0, 1 | 0 (1), 1 (2) | 2909906702 |
| B after A | 0 | −2.25 | 1, 0 | 1 (2), 0 (2) | 2655584914 |
| A after restart | 7.5 | 0 | 0, 1 | 0 (1), 1 (2) | 2909906702 |

Tile calls used (28,29) and (29,29). Sides calls used (29,29,1) and
(29,28,2). Each observation was repeated with fresh arrays. The plugin
checked both host slots had returned to zero. The quicksave files differed,
and A matched byte for byte before and after the second process. Hashes of
the source quicksave, settings save and installed Plugins.txt were unchanged.

| Launch nonce | Wine PID | DataLoaded and trial thread | Exit |
|---|---:|---:|---:|
| cc1272c5ba33830a4d858df1d554c2a0 | 488 | 1392 | 0 |
| 5b066a479e3912bd62a0610dd59d3d9b | 484 | 1388 | 0 |

Both Proton traces recorded the shipping executable, OBSE64 and the bridge
in the matching process. Both OBSE64 logs recorded message 2 for plugin 1.
The bridge resolved the host at 0D000ED3. Both runs also matched the
[retained classic comparison](PHASE2.md) for all 4,935 cases and 12 probes,
including both rejection checks on the Remastered side.

**Unverified.** These trials did not exercise a save across a load-order
change, a full MOO install or an update to a different game build. Dense
storage was checked only off-line. No performance measurements were taken.

## Storage contract

* Generate the [test ESP](tools/quest_fixture.py) with `--storage` in a fresh
  directory. This retains the Phase 2 host quest and adds the inert quest
  `OBScriptBridgeStorage` (local ED5, script ED6). Both use the current
  plugin index. The test ESP is 97,772 bytes, SHA-256
  `c80919d838edbfa91fc89ea4f57cc07aa69a9c827d3d841084de73aed9619095`.
* The [storage adapter](src/storage.cpp) checks the quest, script and 1,806
  numbered numeric locals. It indexes by variable ID, independently of list
  order. The [format](src/persistence.hpp) reserves six numbers for magic,
  version, two side lengths, a shared-root flag and a consistency checksum.
  The next 900 numbers hold terrain, followed by 900 for events. The cell
  offset is `30*x + y`. Unused cells are zero. Zero of either sign is canonical.
  The checksum detects accidental changes and provides no authentication.
* Each [transaction](src/state.hpp) reads the current locals and reconstructs
  both grids. The interpreter gets its temporary handles through engine quest
  slots 1465 and 1694 as in [Phase 2](QUEST_NATIVE.md). Both slots are restored
  before a changed image is written and the storage quest marked for saving.
  An all-zero bank is empty. Only an explicit edit initializes it. Invalid
  versions, cell values, dimensions and checksums stop the operation.
* No pointers, handles, sidecar files or process cache carry values across
  loads. Only the two supported numeric grids and their possible shared root
  are represented. General xOBSE arrays, MOO initialization, events and
  unrelated scripts are outside this test.

## Why this should survive a save

**Read** in Steam 1.512.105.0, image base `0x140000000`, executable SHA-256
`b7be7e6ebe9424f6fdf274f5e7a59372de103e043ab5b66c60e021c0c89df457`.
The TESQuest vtable at `0x1486352F0` and the
[CommonLibOB64 TESForm declaration](https://github.com/libxse/commonlibob64/blob/3e5ee4fcf96593125339d0035e92be9280eb3acd/include/RE/T/TESForm.h)
agree on the following virtual slots. All slot numbers are hexadecimal.

| Slot | Entry | Observation |
|---|---|---|
| 10 | 0x146610450 | AddChange forwards to 0x146703160. The adapter checks both the table and this entry before writing. |
| 13 | 0x1466EAF40 | GetSaveSize tests bit 27 at 0x1466EAFD0. In 0x14662F240 zero is skipped at 0x14662F288 and a numeric entry costs 12 bytes at 0x14662F2BD. |
| 14 | 0x1466EBD30 | SaveGame tests bit 27 at 0x1466EBF02 and passes quest +0xB0 to 0x146631220. The numeric path skips zero at 0x1466312D8 and writes a four-byte ID and an eight-byte value at 0x14663131C–33A. |
| 15 | 0x1466EB6D0 | LoadGame at 0x1466EBA01–A67 calls 0x1466300F0. The loop at 0x1466302AE–2FA finds the ID and writes the value. |
| 18 | 0x1466EBB50 | Revert checks bit 27 and uses the locals at +0xB0 at 0x1466EBC03–C20 on the path to 0x146630E70. |

**Derived** from the independent size, save and load paths, the script change
flag is `0x08000000`. The bridge marks only an edited bank. A numeric record
with N nonzero slots occupies `3 + 12*N` bytes in this path. This excludes the
rest of the save and any container overhead.

## Offline check

Use an isolated Python environment with `unicorn==2.1.4`, the local shipping
EXE and a private pair.bin from the [extractor](tools/pilot_fixture.py).

```bash
./test.sh "$esp"
SANITIZE=1 ./test.sh "$esp"
python tests/engine/roundtrip.py "$exe"
mkdir -p build
clang++ -std=c++20 -Wall -Wextra -Werror -Isrc -Itests tests/engine/exchange.cpp src/vm.cpp -o build/exchange
python tests/engine/differential.py "$exe" build/exchange "$pilot/pair.bin"
```

**Measured in emulation.** [The harness](tests/engine/native_save.py) executes
the pinned game's size, save and load code with synthetic objects. It supplies
the thread ID and byte-copy services. It compares all output bytes, reverses
the list order on load and checks full input consumption. Empty, two-cell
and dense records used 3, 27 and 21,675 bytes respectively. The two test
images each used 75 bytes. Fresh C++ processes recovered A, B and A and
rejected a one-byte change in an occupied cell. This check alone does not
exercise the game change manager, save selection or an actual save file.

## Private in-game procedure

Follow [PROTON.md](PROTON.md) including the read-only installation, fresh
Proton prefix and separate display. Keep the two loader binaries from the
same build. Run without other performance measurements. Use a disposable
copy of a compatible quicksave, never a shared save directory or cloud sync.
Before launching, check that the resolved SaveGames path is inside the new
prefix. In these runs only copies of quicksave.sav and Save_Settings.sav were
supplied there. Let the game generate the save index.

Add `--storage` to the quest generation command. After generating a fresh
nonce, run `cp "$pilot/nonce.txt" "$pilot/trial.txt"` before launch. The
plugin arms the trial only after the normal in-game suite succeeds.
A [thread timer](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-settimer)
polls once per second while armed. **Read** in the game message loop at
`0x1465D32E0` and `0x1465D32FE` are the PeekMessageA and DispatchMessageA
calls. The driver accepts work only on the DataLoaded thread. Wait for
`ready` in state.log and for the loaded world to be visible before issuing
a request. Never issue one during a save, load or transition.

```bash
number=0
request_step() {
  number=$((number+1))
  test ! -e "$pilot/step-$number.txt" || return 1
  printf '%s %s\n' "$nonce" "$1" > "$pilot/request.tmp"
  mv "$pilot/request.tmp" "$pilot/step-$number.txt"
  for attempt in {1..20}; do
    if grep -Fq " $number $1" "$pilot/state.log"; then
      tail -1 "$pilot/state.log"
      return 0
    fi
    sleep 0.25
  done
  tail -1 "$pilot/state.log"
  return 1
}
```

1. Load a copied save from before the experiment. Run `request_step query`
   and require `empty`. Use `request_step edit-a` and `request_step query`.
   Quicksave with F5. Wait for completion and retain a private copy of A.
2. Issue `edit-b`, then `query`. Quickload with F9 and wait for gameplay.
   Issue only `query` to observe A.
3. Issue `edit-b`, then `query`. Use F5, wait and retain B. Issue `edit-a`,
   then `query`. Use F9, wait and issue only `query` to observe B.
4. Issue `stop`, close the private game normally and archive its probe
   directory as `$first`, including both input files. Keep the loader and
   Proton logs separately. Check the original files against their initial
   hashes.
5. Start with a new prefix, the same test ESP and DLL, a clean probe
   directory and an independent nonce. Supply A as the only gameplay save.
   Reset `number=0`, load A, issue `query` then `stop`, exit and keep this
   probe directory as `$cold`. Check the two recorded launch nonces.

```bash
python3 tools/verify_state.py "$first" "$cold" --nonces "$first_nonce" "$cold_nonce"
```

The [verifier](tools/verify_state.py) checks both Phase 2 suites, thread and
process consistency, the exact order of commands, the contents of both cells,
all four function results, the nested call counts and the image checksums.
A trace alone does not establish that F5 or F9 occurred. Keep the launch
records and compare the private save hashes independently.
