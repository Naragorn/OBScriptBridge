# Phase 12 · One audit for all MOO scripts

**Measured on the host.** The [audit](audit-moo.sh) at `aee892f`
read every SCPT record in the pinned local MOO 5.0.7 ESP, ran the
existing VM suite with a test-only observer and produced one result
per distinct FormID. No game files or script bodies are in this report.

| Question | Result |
|---|---:|
| Unique script records | 1,899 |
| Structurally decoded, including 11 header-only scripts | 1,899 |
| Bytes in all SCDA fields | 1,204,673 |
| Outer records including headers, delimiters and reference prefixes | 69,578 |
| Complete bodies entered by the host VM | 24 |
| Other scripts with selected fragments entered | 3 |
| Scripts skipped by the host VM | 1,872 |
| Distinct script and statement-offset pairs observed | 1,088 |
| Total statement dispatches | 169,076 |
| Functions with classic versus Remastered top-level checks | 2 |

The 24, 3 and 1,872 rows partition the script set. The last row is a
subset of the first 24. Entering a complete body establishes execution
of the observed paths only. A successful parse does not establish that
a script will work. There is no percentage estimate for playable MOO.

## What to implement next

**Read.** Reference arguments are the most frequent first obstacle.
The [xOBSE variable type enum](https://github.com/llde/xOBSE/blob/master/obse/obse/Script.h#L62-L70)
and [function binder](https://github.com/llde/xOBSE/blob/master/obse/obse/FunctionScripts.cpp#L132-L152)
identify type 4 as a form reference. The bridge's [frame](src/frame.hpp)
accepts numeric parameters. In the scan, 999 records first fail this
type check. They include the creature spawner (01521171), key lookup
(01517A98) and opening function (01521173). Test reference identity,
missing forms, argument forwarding, load-index changes and stale handles
before adding calls that modify the game. Other dependencies can remain
after the first obstacle is removed.

**Derived from the first static gap per row.** These categories count the
first recognized obstacle under the current outpost VM's restrictions.
They are ordered by the scan, independent of which branch a playthrough takes.

| First finding | Scripts |
|---|---:|
| Parameter type 4 / 2 / 3 (reference / string / array) | 999 / 10 / 2 |
| No binding for the complete invocation | 223 |
| Unsupported outer opcode | 242 |
| Unbound direct call target | 154 |
| Event block outside the function runner | 148 |
| Reference-prefixed statement | 70 |
| Argument limit | 19 |
| No executable block | 11 |
| No gap identified on this scan of an entered body | 21 |

**Read and measured.** Three full bodies contain outer commands that
the tested paths never reached. 0150A417 has 176F at byte 600,
0150BF96 has 1406 at byte 615 and 0152DF52 has 1406 at byte 1185.
These correspond to Continue and two PrintC sites in the local scripts.
Keep the static warning even when the tested path succeeds.

## Reproduce

Run from the repository root with the [host prerequisites](README.md#run-locally).
Use an empty output directory. The regular `test.sh` includes the host audit
in a disposable directory. This standalone command keeps the result.

```bash
./audit-moo.sh --esp "$ESP" --out build/my-audit
```

For the additional comparison, supply the retained [classic pair and
inputs](classic/README.md), complete [Phase 11](PHASE11.md) probe
directory, classic PID and independently recorded Remastered launch nonce.

```bash
./audit-moo.sh --esp "$ESP" --out build/compared \
  --game "$second" --nonce "$second_nonce" \
  --classic "$classic" --classic-pid "$classic_pid"
```

**Measured with game evidence.** The compared report used classic PID
448 and cold Remastered PID 456 (nonce prefix `11e9a7f7`). The earlier
pair returned the same values across 4,152 direct sides calls and 783
direct tile calls. The comparison also rechecked 12 live probes. These
are separate from the 4,935 top-level calls. The game evidence covers
the earlier fixture results. The per-offset counters come from the host.
A host-only run reports zero classic cases.

The private `compatibility.json` reproduced byte for byte with SHA-256
`a68f6f40da0a7c619cd96b759a5a8bb6922a88aa483201213b0f5c629656ac98`.
Changing the expected nonce stopped the comparison. Reusing an output
file failed and preserved the original. Clang, GCC, ASan/UBSan with leak
detection, 177 Python tests, lint and the Win64 build passed. Outside
the PE timestamp the DLL matched the Phase 11 binary.

## Reading the evidence

- [The parser](tools/compatibility.py) checks record sizes, block ends,
  reference indices and outer statement boundaries. It treats opcode
  001C's second word as a reference index. It records direct 1883
  statement calls. It does not recursively decode all arguments,
  expression commands or dynamic targets. A gap at offset N identifies
  a structural candidate, not an observed crash.
- [The host observer](tests/dispatch.hpp) hashes the exact code span
  entered by each VM and tracks statement offsets before dispatch.
  A branch skipped by a jump produces no hits for the skipped body.
  A visited conditional may short-circuit. The report aggregates visits
  per offset across cases and does not record their chronological order.
  Fragment offsets are translated to full SCDA offsets. The observer
  is compiled out of the game DLL.
- [The report](tools/audit_moo.py) checks the ESP digest, exact sorted
  FormID digest, expected body set and fragment evidence. A parse error
  gets its own row and fails the audit. Missing or duplicate identities
  invalidate the run. The seven `private_adapter` labels mark source
  material used by the private gate and encounter translations. Six of
  those records were skipped by the VM and one supplied a fragment.
  The translations receive no additional original-script execution credit.
