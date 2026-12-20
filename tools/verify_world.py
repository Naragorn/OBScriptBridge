"""Verify the private ESP against the new live map and check an out-and-back walk."""

import argparse
import math
from itertools import pairwise
from pathlib import Path

import world_fixture


def positions(text, nonce, pid, tid, *, commands=(), offset=0):
    prefix = f"{nonce} {pid} {tid} "
    rows = text.split("\n")
    start = [prefix + "armed", prefix + "ready"]
    start.extend(prefix + f"{i} {cmd}" for i, cmd in enumerate(commands, 1))
    if rows[: len(start)] != start or rows[-2:] != [
        prefix + f"{len(rows) - 3} stop",
        "",
    ]:
        raise ValueError("Incomplete trial or wrong identity")
    last = 0
    for step, line in enumerate(rows[len(start) : -2], len(commands) + 1):
        header = prefix + f"{step} position "
        if not line.startswith(header):
            raise ValueError("Wrong step or game thread")
        tick, player, cell, *coords = line[len(header) :].split(" ")
        if int(tick) <= last or player != "20" or cell != str(world_fixture.CELL):
            raise ValueError("Stale tick, wrong player or wrong cell")
        last = int(tick)
        x, y, z, yaw = map(float, coords)
        if not all(map(math.isfinite, (x, y, z, yaw))):
            raise ValueError("Nonfinite position")
        x, y, z = (v - o for v, o in zip((x, y, z), world_fixture.ORIGIN, strict=True))
        if abs(x) > 110 or abs(math.remainder(yaw, math.tau)) > 0.08:
            raise ValueError("Expected the local +Y center line")
        if not -32 <= y <= 3328 + offset or not -8 <= z <= 50:
            raise ValueError("Outside the route or floor band")
        if (y < 1850 + offset and z < 15) or (y > 2400 + offset and z > 10):
            raise ValueError("Wrong floor elevation")
        yield x, y, z, yaw


def check_reload(samples, steps):
    before, away, loaded, after = steps
    if not 1 <= before < away < loaded < after <= len(samples):
        raise ValueError("Invalid quickload steps")
    saved, displaced, restored, moved = (samples[n - 1] for n in steps)
    if (
        saved != restored
        or saved[1] - displaced[1] < 512
        or moved[1] - restored[1] < 512
    ):
        raise ValueError("Expected displacement, exact restore and renewed movement")


def check(
    text, nonce, pid, tid, quickload=None, *, commands=(), offset=0, wall=(3100, 3328)
):
    samples = list(positions(text, nonce, pid, tid, commands=commands, offset=offset))
    if not samples or abs(samples[0][1]) > 32:
        raise ValueError("Missing origin")
    # Compare against a common corridor after accounting for room depth.
    ys = [point[1] - offset for point in samples]
    if max(ys) > wall[1]:
        raise ValueError("Past the expected wall")
    # Require observations in the room and in the passage before the closed
    # end of the junction, then repeated contact and a return.
    phase = 0
    for prev, y in pairwise(ys):
        if phase == 0 and 512 - offset < y < 1850:
            phase = 1
        elif phase == 1 and 2400 < y < 2816:
            phase = 2
        elif phase == 2 and min(prev, y) > wall[0] and abs(y - prev) < 2:
            phase = 3
        elif phase == 3 and y < 1850:
            phase = 4
    if phase != 4:
        raise ValueError("Expected room, hall, repeated wall contact and return")
    if quickload is not None:
        # The request numbers include any commands before the first position.
        check_reload(samples, [step - len(commands) for step in quickload])
    return len(ys)


def verify(root, nonce, esp, altar, quickload=None):
    if esp.read_bytes() != world_fixture.generate(root, nonce, altar):
        raise ValueError("Staged scene disagrees with this run")
    log = (root / "bridge.log").read_text(encoding="ascii").splitlines()
    (delivery,) = (row for row in log if row.endswith(" OBSE DataLoaded"))
    pid, tid = map(int, delivery.split(" ")[:2])
    return check(
        (root / "state.log").read_bytes().decode("ascii"), nonce, pid, tid, quickload
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--nonce", required=True)
    parser.add_argument("--esp", required=True, type=Path)
    parser.add_argument("--altar", required=True, type=Path)
    parser.add_argument(
        "--quickload",
        type=int,
        nargs=4,
        metavar=("BEFORE", "AWAY", "LOADED", "AFTER"),
        help="Check the four numbered samples around a private quickload",
    )
    args = parser.parse_args()
    try:
        count = verify(args.directory, args.nonce, args.esp, args.altar, args.quickload)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(f"Generated scene and {count} in-cell positions match the route")
    if args.quickload:
        print("Displacement, exact restore and post-load movement match")


if __name__ == "__main__":
    main()
