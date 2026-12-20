# Phase 1 evidence

The question is whether two original MOO functions can run in a Remastered
process on controlled inputs. This test exercises a small interpreter inside
an OBSE64 plugin. All runs below are functional checks. No frame times or
gameplay compatibility were measured.

## Inputs

**Read.** The local MOO 5.0.7 ESP links 0151BF49 to 0151BF4A, which refers
to quest 01000ED3. Its script 01000ED4 declares dungeonmap at slot 1465 and
dungeonmapevent at 1694. [The extractor](tools/pilot_fixture.py) checks the
records and writes the two compiled bodies without translation.

| File or payload | SHA-256 |
|---|---|
| MOO ESP | `705bff0d1c2405bb25a2b22201741ce6412ff97d9c452a5fa71dd82e14d98297` |
| 0151BF49 SCDA | `b160c16c229576b3615a8cb83790527f89a72c9261bb3ae7a6ae0e2588bccb4e` |
| 0151BF4A SCDA | `759c3a28c2ef5bd6da5083016fbd76c174a54f9ac67c5b3ebbe577caf942f9f7` |
| pair.bin, 568 bytes including metadata | `b7f0c9f9537496f368e1d77476a8c71990b681d1ab968ed71df1e2c87b901167` |
| cases.bin, expanded | `77441444ab4c38eb617358e2d2ed28faa767859d7019500ac153a1cb4c1d22f2` |
| Remastered Steam EXE 1.512.105.0 | `b7be7e6ebe9424f6fdf274f5e7a59372de103e043ab5b66c60e021c0c89df457` |

**Read.** At VA `0x1465D2A42` the pinned EXE calls `0x14662E470`.
The site agrees with the loading-complete call in upstream
[Hooks_Data.cpp](https://github.com/ianpatt/obse64/blob/09bdc6155032c19045feba876886465de0c71743/obse64/Hooks_Data.cpp).
The bridge uses the published messaging interface. It does not patch this site.

## Remastered under Proton, 2026-12-20

**Measured.** The upstream OBSE64 0.2.2 cross-build with ThinLTO stopped
before DataLoaded. See [Proton notes](PROTON.md) for the failure and the
working build with interprocedural optimization off.

**Measured, run 4.** Proton logged the shipping executable, OBSE64 core
and bridge DLL in process `01e0` (480). OBSE64 logged plugin registration
and initialization. The bridge logged registration on thread 484 and
DataLoaded and suite completion on thread 1516. The result header recorded
the fresh launch identifier, process 480, runtime `12000690` and event 2.
The external 300-second timeout ended this session **after** the completed
result had been written. OBSE64's own log ended at initialization. This
run supplies no evidence of a clean shutdown.

| Run 4 artifact | SHA-256 |
|---|---|
| Bridge before the invalid-direction check | `31598c83c8628998d2d0d4bc949713456ae6e9ff02fc32fba7ef512c4cfd1ca8` |
| Complete result including launch header | `f2c7556bc57736b1171771e4c7ae3b1acceecee2d992bcddd42e27fce12bd038` |

## Classic comparison

**Measured, run `20261220-144207-slot1`.** An isolated classic 1.2.0416
process loaded xOBSE 22.13 and the original MOO plugin (load index 36).
After PostLoadGame, the comparison plugin checked both in-memory script
bodies against the extracted bytes, followed both references and found
the matching quest slots. The xOBSE function interface reported three
and two arguments respectively.

The probe created two xOBSE arrays for each grid size, read back the cell
values and temporarily bound the arrays in the quest. It called the two
original functions through xOBSE. After the calls the original numeric
quest slot values were restored. The hashes of the test save and its
xOBSE companion file were unchanged before and after the session.

**Measured.** The two games used identical pair and case files. The
[comparator](tools/compare_classic.py) matched **4,935 of 4,935 top-level
returns** from classic process 444 to Remastered run 4, in order. Classic
result log SHA-256 was
`2cf5df10135bb0669d61af1ad76a54ee010938093aa3c4427a366d5386ea397b`.

**Unverified.** The classic probe did not observe nested calls or check
every internal xOBSE state transition. The nested call checks below
compare the bridge to an independent model.

## Independent checks

**Measured.** The expanded run returned 2,538 free and 2,397 occupied
results. All 4,935 results and ordered nested coordinates matched the
[separate set-based model](tools/refute.py). A trace row includes the case
index, result, visit count and two coordinate pairs. Unused pairs are zero.

| Execution path | Cases | Nested calls |
|---|---:|---:|
| Direct tile check | 783 | 0 |
| First neighbor blocked, second call skipped | 1,532 | 1,532 |
| Both neighbors visited | 2,620 | 5,240 |
| Total | 4,935 | 6,772 |

**Derived.** The two hashes below omit process-specific metadata. To reproduce
the first, hash one byte per top-level result, 0x00 or 0x01, in case order.
For the second, hash just the ASCII case rows with an LF after every row.
The expanded verifier checks the measured classic input and return hashes
even when the original classic log is unavailable.

| Output | SHA-256 |
|---|---|
| Return bytes | `07ded9450bf85c73d91cc706029c195480f60e5c87ce66da9c36a14112c61546` |
| Trace rows | `a3e6c56fcf946e91a5f0868390721647a969b3454763c7f4423646c5932b82b1` |

**Measured on the host.** The base and expanded suites passed with and
without AddressSanitizer and UndefinedBehaviorSanitizer. Changing a comparison
constant in a private copy of the caller changed the outcome of an asymmetric
board. The game entry point refuses an input pair with a different hash.
Tests include truncated inputs, wrong references, stale output and bad traces.

**Unverified.** Live Remastered quest storage, general xOBSE dispatch, other
MOO functions, save persistence, other game versions and native Windows
execution remain outside the experiment.
