"""Verify one in-game layout, its fixed reference pool and the walk to its wall."""

import argparse
import math
from pathlib import Path

import pool_fixture
import verify_quest
import verify_rooms
import verify_world
import world_fixture

SEEDS = (1871, 66468)
# Phase 7 measured the stop 81.08 units beyond the center of the junction.
# Allow 16 units either side of that stop, well below a 512-unit tile.
WALL = (3153.08 - 16, 3153.08 + 16)


def predict(seed, quest):
    if seed not in SEEDS:
        raise ValueError("Unsupported layout seed")
    model = verify_rooms.Probe((15, 23), 1, seed=seed)
    while model.active:
        model.step()
    # These two rooms start one tile inside the south wall, aligned with
    # their keyed exit. The T junction lies one tile north of the plate.
    ax, plate_y = model.plate
    ay = model.bounds[1] + 1
    pitch = world_fixture.PITCH
    ox, oy, oz = world_fixture.ORIGIN
    tiles, pieces = [], []
    for (x, y), terrain in sorted(model.tiles.items()):
        height = model.height.get((x, y), 0)
        event = model.events.get((x, y), 0)
        tiles.append(f"tile {x} {y} {terrain} {height} {event}")
        pieces.extend(
            world_fixture.tile_parts((x - ax) * pitch, (y - ay) * pitch, terrain)
        )
    if len(tiles) != 53 or len(pieces) != 91:
        raise ValueError("Unexpected layout size")
    first = (quest & 0xFF000000) | 0xED6
    refs = []
    for form, p in enumerate(sorted(pieces, key=lambda p: p.base), first):
        yaw = verify_rooms.float32(math.radians(p.yaw))
        refs.append(f"ref {form} {p.base} {ox + p.x} {oy + p.y} {oz + p.z} {yaw:.9g}")
    return tiles + refs, (plate_y + 1 - ay - 6) * pitch


def check_world(text, nonce, pid, tid, quest, seed):
    lines = text.split("\n")
    if len(lines) < 2 or lines[0] != f"WORLD8 {nonce} {pid} {tid} {quest} {seed}":
        raise ValueError("Missing world trace or wrong identity")
    tag, *roots = lines[1].split(" ")
    if (
        tag != "roots"
        or len(roots) != 3
        or len(set(map(verify_quest.word, roots))) != 3
    ):
        raise ValueError("Expected distinct terrain, height and event arrays")
    expected, offset = predict(seed, quest)
    expected.extend(["PASS 91", "INSPECT 91", ""])
    for line, (got, want) in enumerate(zip(lines[2:], expected, strict=True), 3):
        if got != want:
            raise ValueError(f"World line {line} differs, expected {want!r}")
    return offset


def verify(root, nonce, esp, altar, seed, quickload=None):
    verify_rooms.verify(root, nonce)
    if esp.read_bytes() != pool_fixture.generate(altar):
        raise ValueError("Staged ESP disagrees with the parked pool")
    if (root / "pool.log").read_text(encoding="ascii").splitlines() != [
        "parked refs=91 paired=0 entries=0 3d=0",
        "readback refs=91 paired=0 entries=0 3d=0",
        "inspect refs=91 paired=91 entries=91 3d=91",
    ]:
        raise ValueError("Expected 91 parked objects and 91 live pairs after loading")
    header = (root / "quest.txt").read_text(encoding="ascii").splitlines()[0]
    _, _, pid, quest, _, _ = header.split(" ")
    log = (root / "bridge.log").read_text(encoding="ascii").splitlines()
    (delivery,) = (row for row in log if row.endswith(" OBSE DataLoaded"))
    process, tid = delivery.split(" ")[:2]
    if process != pid:
        raise ValueError("Wrong DataLoaded process")
    offset = check_world(
        (root / "world.txt").read_bytes().decode("ascii"),
        nonce,
        pid,
        tid,
        int(quest),
        seed,
    )
    return verify_world.check(
        (root / "state.log").read_bytes().decode("ascii"),
        nonce,
        pid,
        tid,
        quickload,
        commands=(f"build {seed} 91", "inspect 91"),
        offset=offset,
        wall=WALL,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--nonce", required=True)
    parser.add_argument("--esp", required=True, type=Path)
    parser.add_argument("--altar", required=True, type=Path)
    parser.add_argument("--seed", required=True, type=int, choices=SEEDS)
    parser.add_argument(
        "--quickload",
        type=int,
        nargs=4,
        metavar=("BEFORE", "AWAY", "LOADED", "AFTER"),
        help="Check trial step numbers around a private quickload",
    )
    args = parser.parse_args()
    try:
        count = verify(
            args.directory, args.nonce, args.esp, args.altar, args.seed, args.quickload
        )
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(
        f"Seed {args.seed} matches 53 tiles, 91 references and {count} in-cell positions"
    )
    if args.quickload:
        print("Displacement, exact restore and post-load movement match")


if __name__ == "__main__":
    main()
