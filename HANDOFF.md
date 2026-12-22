# Handoff

Work stopped on 2026-12-22 after [Phase 22](PHASE22.md). Nothing is half
done. Start here, then read the phase you want to continue.

## State

- MOO's original lock runs in Remastered from pressing E to walking through
  the gate, for gold, silver, iron and bronze keys. It follows quicksaves.
- The host enters 34 whole script bodies and three fragments out of 1,899. The
  audit names the first known obstacle of each of the others.
- Every lock test used one switch and one gate in a private room. The full
  MOO plugin has never been in the Remastered load order.

| Topic | Read |
|---|---|
| Lock kinds, endurance run, other activators | [Phase 22](PHASE22.md) |
| Saving and loading the lock | [Phase 21](PHASE21.md) |
| How E reaches the bridge | [Phase 20](PHASE20.md) |
| MOO's activation event, gate search, key removal | [19](PHASE19.md), [18](PHASE18.md), [17](PHASE17.md), [16](PHASE16.md) |
| Rooms, gates and enemies built from MOO's generator | [Phases 6](PHASE6.md) to [11](PHASE11.md) |
| Engine layouts and slot access | [QUEST_NATIVE.md](QUEST_NATIVE.md) |
| Private game copy under Proton | [PROTON.md](PROTON.md) |

## Open work

Phase 23 has not been started or agreed on. The largest gap is a lock that
MOO's own code places.

**Read** in MOO 5.0.7: 60 activators carry the lock script `0151AA8C`, 15 for
each kind. None of the plugin's 1,783 placed references uses one of them. MOO
has no ready-made lock to test, so its scripts must place one at run time:

1. `01513625` fills the quest arrays with the 60 activators. The host runs
   only a fragment of it. Its first gap is `missing-invocation-context`.
2. `0151C61F` names keyholes and calls PlaceAtMe. `01518F1B` also names them
   and moves references. **Unverified:** that these two place the lock.
3. The six search arrays hold one row of test data today. They must come
   from MOO's own initialization.

Smaller open points:

- Autosaves and manual saves. Only quicksaves were tested.
- An activator other than the player that carries the right key. MOO would
  open the gate, the bridge does nothing.
- The optional XP call to `01538432`.
- The game's memory rose from 5.1 to 7.0 GB early in the endurance run. A run
  without the plugin would show whether the plugin plays a part.
- A failed check between the key removal and the lock change loses the key.
- `game_trial.cpp` has no host test, and the "incomplete activation" check
  has no test of its own.

## Working on it

1. Write a failing test first. Build with Clang and GCC, run the sanitizers
   and the Win64 build.
2. Let someone who did not write the change try to refute it, once for the
   C++ code and once for the verifier.
3. Test live only in an isolated Remastered copy with its own Proton
   profile. The installed game and its saves must hash the same afterwards.
4. Check all 1,899 scripts again after each phase. The audit must reproduce
   its report byte for byte from the retained captures.
5. Never publish files from Bethesda or MOO, captures, saves or OBSE64 builds.
6. Record results in a `PHASEnn.md` with its limits. Mark claims as read,
   measured, derived or unverified. Do not loosen a check to pass a capture.

Lessons that cost time:

- Do not request `inspect` before the save is loaded. It ends the trial.
- Hold keys for 150 ms at 15 frames per second. Wait for the fade after a
  cell change before pressing E.
- The console needs quotes around a leading reference, as in
  `"0D000F32".activate 0D000F31 1`. `prid` selects nothing.
- Do not experiment during a run that has to count. It breaks the
  sampling rules, and the run must be repeated.
- Run one game at a time. All copies share `/tmp/gamescope.png`.

## Private files

Git holds the code and the documents. The checkout used for this work also
has an ignored `build/` directory with 0.25 GB that a new clone lacks:

| Path | Content |
|---|---|
| `build/phase*/` | Retained captures and reports. `build/phase22/check.sh` replays them |
| `build/phase22/OBScriptBridge.dll` | The plugin tested in Phase 22 |
| `build/harness/` | Tools and inputs for live runs. Start with its `README.md` |

`bash build/harness/suites.sh` runs all suites and the full audit in about a
minute. `bash build/harness/drive.sh gold trial` runs one live trial. Both
were checked from that checkout after Phase 22.

## Another machine

A clone alone is enough to change code and, with your own MOO ESP, to run
`test.sh`. The rest depends on what you copy or install:

| Goal | Needed besides the clone |
|---|---|
| Host suites | Linux, Clang, GCC, Python 3.10+, OpenSSL headers, the MOO 5.0.7 ESP, optionally Remastered's `AltarESPMain.esp` and `Oblivion.esm` |
| Win64 build | The items above, the [OBSE64 source](PROTON.md#build-the-upstream-loader-and-core), lld and an xwin SDK |
| Full audit with the retained captures | The private `build/` directory |
| Live runs | `build/`, Steam with Remastered 1.512.105, Gamescope, Bubblewrap, xdotool, ImageMagick, the Steam Linux Runtime 4 and Proton as in [PROTON.md](PROTON.md) |

Copy `build/` directly between your own machines, for example:

```bash
rsync -a build/ other-machine:OBScriptBridge/build/
```

The tools expect Steam in `~/.local/share/Steam`, classic Oblivion with MOO
in that library and the SDK in `~/tools/xwin-x64`. `ESP`, `ALTAR`, `OBSE64` and
`XWIN` override these paths for the suites and the build. The audit script and
the live launcher contain fixed paths. Other compiler versions may give a
different DLL hash. Continuing on a second machine has not been tested, and
there is no live procedure for Windows.
