"""Verify game traces for the two private save trials described in PHASE3.md."""

import argparse
import struct
from pathlib import Path

import verify_quest


def expected(key):
    # Recompute the numeric checksum independently in saved slot order.
    grid = [0.0] * 1800
    grid[869 if key == "a" else 1799] = 7.5 if key == "a" else -2.25
    payload = struct.pack("<1805d", 0x4F425341, 1, 30, 30, 0, *grid)
    digest = 2166136261
    for byte in payload:
        digest = ((digest ^ byte) * 16777619) & 0xFFFFFFFF
    calls = "7.5 0 0 1 0 1 1 2" if key == "a" else "0 -2.25 1 0 1 2 0 2"
    return f"{calls} {digest}"


def check(text, nonce, pid, tid, quest, plan):
    observed = {"0": "empty", "a": expected("a"), "b": expected("b")}
    lines = ["armed", "ready"]
    for index, key in enumerate(plan, 1):
        command = "edit-" + key.lower() if key.isupper() else "query"
        lines.append(f"{index} {command} {quest} {observed[key.lower()]}")
    lines.append(f"{len(plan) + 1} stop")
    actual = text.split("\n")
    for number, (row, want) in enumerate(zip(actual, lines + [""], strict=True), 1):
        if row != (f"{nonce} {pid} {tid} {want}" if want else ""):
            raise ValueError(
                f"Incorrect state evidence on line {number}, expected {want!r}"
            )


def verify(root, nonce, plan):
    verify_quest.verify(root, nonce)
    log = (root / "bridge.log").read_text(encoding="ascii").splitlines()
    (delivery,) = (row for row in log if row.endswith(" OBSE DataLoaded"))
    pid, tid = map(verify_quest.word, delivery.split(" ")[:2])
    header = (root / "quest.txt").read_text(encoding="ascii").splitlines()[0]
    quest = verify_quest.word(header.split(" ")[3])
    text = (root / "state.log").read_bytes().decode("ascii")
    check(text, nonce, pid, tid, quest, plan)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("first", type=Path)
    parser.add_argument("cold", type=Path)
    parser.add_argument("--nonces", nargs=2, required=True)
    args = parser.parse_args()
    if args.nonces[0] == args.nonces[1]:
        parser.error("Use a fresh nonce after a restart")
    try:
        verify(args.first, args.nonces[0], "0AaBbaBbAab")
        verify(args.cold, args.nonces[1], "a")
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print("Both DataLoaded suites and the A/B/A quest traces match")


if __name__ == "__main__":
    main()
