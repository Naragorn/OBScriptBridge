"""Correlate the classic live array probes and a verified native quest run.

The two engines allocate independent handle IDs. Require a consistent bijection
for each symbolic root and exact cell mutations throughout the classic trace.
The game logs alone cannot establish provenance. Keep the launch records.
"""

import argparse
from pathlib import Path

import compare_classic
import verify_quest

# Name, selected roots, input, and classic cell values at A[28,29] and B[29,29].
PROBES = (
    ("clear", "AB", "28 29 0", "0 0"),
    ("terrain", "AB", "28 29 0", "7.5 0"),
    ("replace", "CB", "28 29 0", "7.5 0"),
    ("event", "AB", "29 29 0", "7.5 -2.25"),
    ("replaceEvent", "AC", "29 29 0", "7.5 -2.25"),
    ("smaller", "SB", "29 29 0", "7.5 -2.25"),
    ("first", "AB", "29 29 1", "7.5 -2.25"),
    ("both", "CB", "29 29 1", "7.5 -2.25"),
    ("second", "AB", "29 28 2", "7.5 -2.25"),
    ("both2", "AC", "29 28 2", "7.5 -2.25"),
    ("cleared", "AB", "29 28 2", "0 0"),
    ("recheck", "AB", "28 29 0", "0 0"),
)


def rows(classic, quest, classic_pid):
    """Check individual classic rows against an already verified native trace."""
    lines = classic.split("\n")
    if len(lines) != len(PROBES) + 3 or lines[-2:] != ["restored=1 ok=1", ""]:
        raise ValueError("Incomplete live trace or missing restoration")
    if lines[0] != f"classic-live-v1 pid={classic_pid}":
        raise ValueError("Unexpected classic live PID")
    game = quest.splitlines()
    if len(game) != len(PROBES) + 8:
        raise ValueError("Unexpected native trace length")
    tag, *ids = game[3].split(" ")
    if tag != "arrays" or len(ids) != 4 or len(set(ids)) != 4:
        raise ValueError("Expected distinct native roots")
    native = dict(zip("ABCS", map(verify_quest.word, ids), strict=True))
    handles = {}
    for i, (name, roots, coords, cells) in enumerate(PROBES):
        line = lines[i + 1]
        fields = line.split(" ")
        if len(fields) != 11 or fields[-1] not in ("0", "1"):
            raise ValueError(f"Bad classic live row {name}")
        left, right = roots
        for label, number in zip(roots, fields[6:8], strict=True):
            handles.setdefault(label, verify_quest.word(number))
        expected = (
            f"{name} {left} {right} {coords} {handles[left]} {handles[right]} "
            f"{cells} {fields[-1]}"
        )
        if line != expected:
            raise ValueError(f"Classic probe {name} has unexpected inputs")
        result = f"{name} {native[left]} {native[right]} {coords} {fields[-1]}"
        if not game[i + 4].startswith(result + " "):
            raise ValueError(f"Classic and native probes differ on {name}")
    if len(set(handles.values())) != 4:
        raise ValueError("Aliased classic live roots")
    return len(PROBES)


def compare(classic_dir, remastered_dir, classic_pid, nonce):
    # Correlate PID with the bytecode checks and verify both full expanded runs.
    compare_classic.compare(
        classic_dir / "MooClassicResults.txt",
        remastered_dir,
        classic_pid=classic_pid,
        nonce=nonce,
    )
    verify_quest.verify(remastered_dir, nonce)
    return rows(
        (classic_dir / "MooClassicLive.txt").read_text(encoding="ascii"),
        (remastered_dir / "quest.txt").read_text(encoding="ascii"),
        classic_pid,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("classic_dir", type=Path)
    parser.add_argument("remastered_dir", type=Path)
    parser.add_argument("--classic-pid", type=int, required=True)
    parser.add_argument(
        "--nonce", required=True, help="Independent Remastered launch nonce"
    )
    args = parser.parse_args()
    try:
        count = compare(**vars(args))
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(
        f"Classic and Remastered agree on {count} live probe returns and root bindings"
    )


if __name__ == "__main__":
    main()
