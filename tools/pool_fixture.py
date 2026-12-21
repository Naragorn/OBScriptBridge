"""Create a private bank of parked persistent references with no room layout."""

import argparse
import hashlib
from pathlib import Path

import quest_fixture
import world_fixture as world


def generate(altar, *, extras=(), pathgrid=b""):
    counts = {
        world.FLOOR: 12,
        world.WALL: 13,
        world.EXIT: 1,
        world.CORNER: 4,
        world.HALL: 21,
        world.TEE: 2,
        world.CAP: 3,
        world.LIGHT: 35,
    }
    parts = []
    ox, oy, oz = world.ORIGIN
    for base, count in sorted(counts.items()):
        for _ in range(count):
            i = len(parts)
            x, y = (i % 16 - 8) * 1024, i // 16 * 1024
            parts.append(world.Part(base, x - ox, y - oy, -8192 - oz, 0))
    return world.encode(
        parts, world.read_cell(altar), persistent=True, extras=extras, pathgrid=pathgrid
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--altar", required=True, type=Path)
    args = parser.parse_args()
    try:
        payload = generate(args.altar)
        path = quest_fixture.write_private(args.out, payload)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(path.name, len(payload), hashlib.sha256(payload).hexdigest())


if __name__ == "__main__":
    main()
