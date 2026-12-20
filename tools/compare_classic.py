"""Compare classic xOBSE and Remastered top-level return values.

The classic probe logs no nested call trace, nonce or input hashes. Keep its
original pair.bin and expanded.bin, launch record and loader log from that run.
This tool compares the retained inputs and verifies the Remastered trace.
"""

import argparse
import re
from pathlib import Path

import refute

POINTER = r"([0-9A-Fa-f]{8})"


def parse_classic(text, count, pid=None):
    lines = text.splitlines()
    if count <= 0 or len(lines) != count + 6:
        raise ValueError(f"Expected {count} classic cases and six log markers")
    load = re.fullmatch(
        r"plugin loaded game=010201A0 xOBSE=22 pid=([1-9][0-9]{0,9}) listener=1",
        lines[0],
    )
    if not load or int(load[1]) > 0xFFFFFFFF or lines[1] != "PostLoadGame success":
        raise ValueError("Missing classic plugin or save-load confirmation")
    if pid is not None and int(load[1]) != pid:
        raise ValueError("Unexpected classic process ID")
    scripts = re.fullmatch(
        rf"byte-identical caller 294 callee 226 idx=([1-9][0-9]{{0,2}}) quest={POINTER} script={POINTER}",
        lines[2],
    )
    variables = re.fullmatch(
        rf"refs match, quest vars {POINTER} {POINTER} arities 3 2", lines[3]
    )
    if not scripts or int(scripts[1]) > 254 or not variables:
        raise ValueError("Missing script identity, references or expected arities")
    pointers = {int(p, 16) for p in (*scripts.groups()[1:], *variables.groups())}
    if len(pointers) != 4 or 0 in pointers:
        raise ValueError("Null or aliased classic quest, script or variable addresses")
    values = []
    for i, line in enumerate(lines[4:-2]):
        if line not in (f"{i} 0", f"{i} 1"):
            raise ValueError(f"Case {i} has invalid classic index or value")
        values.append(int(line[-1]))
    if lines[-2:] != ["mismatches 0", "restored=1 ok=1"]:
        raise ValueError("Missing zero mismatches or quest slot restoration")
    return values


def compare(
    classic_log, remastered_dir, classic_inputs=None, classic_pid=None, nonce=None
):
    inputs = classic_inputs or classic_log.parent
    for classic, game in (("expanded.bin", "cases.bin"), ("pair.bin", "pair.bin")):
        if (inputs / classic).read_bytes() != (remastered_dir / game).read_bytes():
            raise ValueError(f"Different classic input {classic}")
    count = refute.verify(
        remastered_dir,
        require_expanded=True,
        plugin_log=True,
        expected_nonce=nonce,
    )
    values = parse_classic(classic_log.read_text(encoding="ascii"), count, classic_pid)
    trace = (remastered_dir / "result.txt").read_text(encoding="ascii").splitlines()
    for i, (value, row) in enumerate(zip(values, trace[1:-1], strict=True)):
        if row.split(" ", 2)[:2] != [str(i), str(value)]:
            raise ValueError(
                f"Case {i} returned {value} in classic, Remastered row {row!r}"
            )
    return count


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("classic_log", type=Path, help="Classic MooClassicResults.txt")
    parser.add_argument("remastered_dir", type=Path, help="Completed plugin run")
    parser.add_argument(
        "--classic-inputs", type=Path, help="Defaults to the classic log directory"
    )
    parser.add_argument("--classic-pid", type=int, help="Expected classic Windows PID")
    parser.add_argument("--nonce", help="Expected Remastered launch nonce")
    args = parser.parse_args()
    try:
        count = compare(**vars(args))
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(f"Classic and Remastered agree on {count} top-level return values")


if __name__ == "__main__":
    main()
