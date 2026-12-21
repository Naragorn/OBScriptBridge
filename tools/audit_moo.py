"""Audit all 1,899 MOO 5.0.7 scripts against an instrumented local VM run."""

import argparse
import hashlib
import json
import secrets
import subprocess
import tempfile
from collections import Counter
from pathlib import Path

import chain_fixture as chain
import compare_live
import compatibility as audit
import encounter_rules
import generator_fixture as generator
import keyhole_script
import pilot_fixture as pilot
import refute
import rooms_fixture as rooms
import verify_rooms

ID_DIGEST = "249bb3f86968a67e70293763184b924c0dd68fcd76f0a6926c27e5f912608b98"


# These records inform specialization of a private native fixture. The
# adapter label is independent of observed original bytecode execution.
ADAPTERS = {
    keyhole_script.ACTIVATE: "keyhole",
    keyhole_script.GET_KEY: "key selection",
    keyhole_script.OPEN: "unlock",
    encounter_rules.PLATE: "plate",
    encounter_rules.SETUP: "creature tables",
    encounter_rules.SPAWN: "spawn and loot",
    encounter_rules.LIVING: "living count",
}


def check_coverage(scripts, visits):
    ids = b"".join(form.to_bytes(4, "little") for form in scripts)
    if len(scripts) != audit.TOTAL or hashlib.sha256(ids).hexdigest() != ID_DIGEST:
        raise ValueError("Incomplete or unexpected script set")
    if set(visits) != audit.FULL | audit.FRAGMENTS.keys():
        raise ValueError("Incomplete or unexpected VM dispatch set")


def rows(scripts, visits, counts, classic):
    for form, script in scripts.items():
        stats = visits.get(form, audit.Visits())
        status = "error" if script.error else "skipped"
        if stats.entries:
            status = "fragment" if form in audit.FRAGMENTS else "full-body"
        gap = script.blocker
        if status == "full-body" and gap == "missing-invocation-context":
            gap = ""
        yield {
            "form": f"{form:08X}",
            "editor_id": script.name,
            "bytes": len(script.code),
            "outer_records": len(script.ops),
            "error": script.error,
            "first_static_gap": gap,
            "direct_calls": [f"{i:08X}" for i in sorted(script.calls)],
            "vm": status,
            "private_adapter": ADAPTERS.get(form, ""),
            "entries": stats.entries,
            "dispatches": dict(sorted(stats.counts.items())),
            "classic_top_level_cases": counts.get(form, 0) if classic else 0,
        }


def exercise(data, host, work):
    nonce = secrets.token_hex(16)
    chain.write_private(
        work,
        {
            "nonce.txt": nonce.encode("ascii"),
            "pair.bin": pilot.extract(data),
            "cases.bin": refute.expanded(),
            **chain.extract(data),
            "generator.bin": generator.extract(data),
            "rooms.bin": rooms.extract(data),
        },
    )
    trace = subprocess.run(
        [host.resolve(), work], check=True, stdout=subprocess.PIPE, encoding="ascii"
    )
    verify_rooms.verify(work, nonce, host=True)
    refute.verify(work, host=True, require_expanded=True, expected_nonce=nonce)
    return trace.stdout.splitlines()


def validate_game(work, game, nonce, classic, classic_pid):
    for name in ("cases", "pair", "chain", "events", "tunnel", "generator", "rooms"):
        path = f"{name}.bin"
        if (game / path).read_bytes() != (work / path).read_bytes():
            raise ValueError(f"Different game input {path}")
    verify_rooms.verify(game, nonce)
    if compare_live.compare(classic, game, classic_pid, nonce) != 12:
        raise ValueError("Missing live comparison")
    counts = Counter(
        pilot.SIDES if row[2] else pilot.TILE
        for row in refute.read_cases((work / "cases.bin").read_bytes())
    )
    if sum(counts.values()) != 4935:
        raise ValueError("Unexpected top-level case count")
    return counts


def run(args):
    data = args.esp.read_bytes()
    if hashlib.sha256(data).hexdigest() != pilot.ESP_SHA256:
        raise ValueError("Expected the pinned MOO 5.0.7 ESP")
    scripts = audit.collect(pilot.records(data))
    with tempfile.TemporaryDirectory() as directory:
        work = Path(directory)
        trace = exercise(data, args.host, work)
        visited = audit.hits(trace, scripts)
        check_coverage(scripts, visited)
        counts = {}
        if args.game:
            counts = validate_game(
                work, args.game, args.nonce, args.classic, args.classic_pid
            )
    report = list(rows(scripts, visited, counts, bool(args.game)))
    if len(report) != audit.TOTAL:
        raise ValueError("Incomplete report")
    summary = {
        "esp_sha256": pilot.ESP_SHA256,
        "scripts": len(report),
        "vm": dict(Counter(r["vm"] for r in report)),
        "dispatch_source": "host",
        "game_nonce": args.nonce,
        "classic_pid": args.classic_pid,
        "classic_top_level_cases": sum(counts.values()),
        "first_static_gaps": dict(
            Counter(
                r["first_static_gap"].split("@")[0]
                for r in report
                if r["first_static_gap"]
            ).most_common()
        ),
    }
    payload = {"summary": summary, "scripts": report}
    chain.write_private(
        args.out,
        {"compatibility.json": (json.dumps(payload, indent=2) + "\n").encode("ascii")},
    )
    print(json.dumps({k: v for k, v in summary.items() if k != "first_static_gaps"}))
    print("Most common static gaps", list(summary["first_static_gaps"].items())[:8])
    return int(any(r["error"] for r in report))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--esp", type=Path, required=True)
    parser.add_argument("--host", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--game", type=Path)
    parser.add_argument("--nonce")
    parser.add_argument("--classic", type=Path)
    parser.add_argument("--classic-pid", type=int)
    args = parser.parse_args()
    evidence = (args.game, args.nonce, args.classic, args.classic_pid)
    if any(v is not None for v in evidence) and not all(evidence):
        parser.error("Provide all four comparison options or none")
    try:
        return run(args)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    raise SystemExit(main())
