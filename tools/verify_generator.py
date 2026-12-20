"""Model the fixed Phase 5 tunnel probes independently of the interpreter.

The scheduler covers the straight probes and one seeded route with no
retries. The gate model covers one digger without a key room.
"""

import argparse
import hashlib
import struct
from pathlib import Path

import generator_fixture
import verify_chain

STAIRS = (24, 20, 33, 15)
GATES = (25, 20, 33, 14)
PLAIN = (25, 20, 33, 15)
SECRET = (25, 19, 32, 14)
CASES = (
    *((path, STAIRS) for path in ("11", "22", "44", "88", "111", "1142")),
    *((path, GATES) for path in ("111", "222", "444", "888", "11111")),
    ("111", PLAIN),
    ("1142", SECRET),
    ("222", (25, 19, 33, 14)),
    ("1248", PLAIN),
    ("11248222", GATES),
)
AUTOMATIC = (GATES, STAIRS, SECRET)
SEED = 6


def percentages(state):
    """Reproduce the probe's unsigned xorshift32 stream."""
    while True:
        state ^= (state << 13) & 0xFFFFFFFF
        state ^= state >> 17
        state ^= (state << 5) & 0xFFFFFFFF
        yield state % 100


def rotate(mask):
    return ((mask << 1) & 15) | (mask >> 3)


def registry():
    # Rotate the two four-bit direction masks independently, keeping the
    # flags above bit seven. Symmetric masks retain their first angle.
    result = {}
    for key, tile in (
        (1, 0),
        (5, 1),
        (3, 7),
        (7, 10),
        (15, 13),
        (16, 15),
        (48, 18),
        (240, 21),
        (49, 24),
        (277, 25),
        (281, 26),
        (275, 27),
        (513, 28),
        (1025, 29),
    ):
        low, high = key & 15, (key >> 4) & 15
        for angle in range(0, 360, 90):
            rotated = (key & ~255) | (high << 4) | low
            result.setdefault(rotated, (tile, angle, 0))
            low, high = rotate(low), rotate(high)
    return result


TILES = registry()


def digest(values):
    result = 2166136261
    for byte in struct.pack(f"<{len(values)}i", *values):
        result = ((result ^ byte) * 16777619) & 0xFFFFFFFF
    return result


def map_digest():
    return digest([n for key in sorted(TILES) for n in (key, *TILES[key])])


class Tunnel:
    def __init__(self, rolls, start, *, seed=None):
        self.stairs, self.alcove, self.secret, self.gate = rolls
        self.stream = percentages(seed) if seed is not None else None
        self.position = start
        self.direction = 1
        self.tiles = {}
        self.height = {}
        self.events = {}
        self.pending = None
        self.stair_calls = self.advances = self.gates = self.misses = self.draws = 0

    def draw(self, fixed=99):
        self.draws += 1
        return fixed if self.stream is None else next(self.stream)

    def place_alcove(self, point):
        if self.draw(self.alcove) >= 20:
            return
        x, y = point
        dx, dy = (1, 0) if self.tiles[point] == 5 else (0, 1)
        sides = [(x - dx, y - dy), (x + dx, y + dy)]
        if any(cell in self.tiles or cell in self.events for cell in sides):
            return
        self.events[point] = 14 if self.draw(self.secret) < 33 else 13
        for i, j in sides:
            if 0 <= i < 30 and 0 <= j < 30:
                self.events[i, j] = 15

    def place_gate(self, point, roll):
        if self.pending is None:
            if roll < 15:
                self.events[point] = 20
                self.pending = point
            return

        # A later connection can turn the activator tile into a junction.
        # An invalid pair clears gate status but keeps both reservations.
        first, self.pending = self.pending, None
        self.events[point] = 20
        if (
            self.events.get(first) == 20
            and self.tiles[first] in (5, 10)
            and self.gates < 15
        ):
            self.gates += 1
            self.events[first] = self.gates * 32 + 6
            self.events[point] = self.gates * 32 + 5

    def move(self, direction):
        origin = self.position
        old = self.tiles.get(origin, 0)
        tile = old | direction
        reserved = self.events.get(origin, 0)
        if old != tile and reserved and (reserved & 31) != 3:
            self.direction = 0
            return
        if tile not in TILES:
            self.direction = 0
            self.misses += 1
            return

        self.advances += 1
        x, y = origin
        dx, dy = verify_chain.MOVES[direction]
        target = (x + dx, y + dy)
        reverse = rotate(rotate(direction))
        self.tiles[origin] = tile
        if self.draw(self.stairs) < 25:
            self.stair_calls += 1
            if (
                tile in (5, 10)
                and not reserved
                and target not in self.tiles
                and self.tiles.get((x - dx, y - dy)) != tile
            ):
                self.tiles[origin] = 1024 + reverse
                self.height[origin] = self.height.get(origin, 0) - 128
        if target in self.tiles:
            self.direction = 0
        else:
            self.direction = direction
            self.height[target] = self.height.get(origin, 0)
        self.position = target
        self.tiles[target] = self.tiles.get(target, 0) | reverse
        straight = self.tiles[origin] in (5, 10)
        if straight and not reserved:
            self.place_alcove(origin)
        # Even a corner, stair or pending gate consumes the gate roll.
        gate = self.draw(self.gate)
        if straight and origin not in self.events:
            self.place_gate(origin, gate)

    def sparse(self):
        grids = (self.tiles, self.height, self.events)
        for point in sorted(
            self.tiles.keys() | self.height.keys() | self.events.keys()
        ):
            values = tuple(grid.get(point, 0) for grid in grids)
            if any(values):
                yield ",".join(map(str, (*point, *values)))

    def checksum(self):
        cells = [
            grid.get((x, y), 0)
            for grid in (self.tiles, self.height, self.events)
            for x in range(30)
            for y in range(30)
        ]
        vectors = [0] * 180
        vectors[1], vectors[31], vectors[61] = *self.position, self.direction
        return digest(cells + vectors)

    def result(self, calls):
        return (
            calls,
            self.stair_calls,
            self.advances,
            self.advances,
            self.gates,
            self.misses,
            self.draws,
            *self.position,
            self.direction,
            2 if self.pending else 0,
            self.gates,
            self.checksum(),
        )


def seeded_run(seed):
    """Predict a single uninterrupted route terminating at the map edge."""
    model = Tunnel(PLAIN, (10, 10), seed=seed)
    route = []
    for steps in range(251):
        direction = model.direction
        turn = model.draw()
        if turn < 15:
            direction = rotate(direction)
        elif turn < 30:
            direction = (direction >> 1) or 8
        elif turn == 30 and steps > 50:
            raise ValueError("Unexpected stop on seeded route")
        x, y = model.position
        dx, dy = verify_chain.MOVES[direction]
        target = (x + dx, y + dy)
        if not all(0 <= coordinate < 30 for coordinate in target):
            if steps < 50 or model.position in model.events:
                raise ValueError("Unexpected blocked exit on seeded route")
            model.events[model.position] = 4
            return "".join(route), model
        if target in model.tiles or target in model.events:
            raise ValueError("Unexpected retry or connection on seeded route")
        route.append(str(direction))
        model.move(direction)
        if steps + 1 > 5:
            model.draw()  # Split chance is zero but still tested.
            model.draw()  # Room chance is zero as well.
    raise ValueError("Seeded route did not terminate at the edge")


def rows():
    for path, rolls in CASES:
        model = Tunnel(rolls, (10, 10))
        for move in path:
            model.move(int(move))
        yield "case", path, *rolls, *model.result(len(path))
        yield "cells", *model.sparse()
    for rolls in AUTOMATIC:
        model = Tunnel(rolls, (10, 25))
        steps = 29 - model.position[1]
        for _ in range(steps):
            model.move(1)
        # One more pick at the border, then a completed route at max level.
        picks = steps + 1
        model.draws += picks
        model.events[model.position] = 4
        yield (
            "auto",
            "1" * steps,
            *rolls,
            *model.result(steps),
            picks,
            picks,
            int(steps > 3),
            1,
            0,
            steps,
        )
        yield "cells", *model.sparse()
    path, model = seeded_run(SEED)
    steps = len(path)
    picks = steps + 1
    yield "seed", path, SEED, *model.result(steps), picks, picks, 0, 1, 0, steps
    yield "cells", *model.sparse()


def check(text, nonce, pid, quest):
    count = len(CASES) + len(AUTOMATIC) + 1
    expected = [f"GEN5 {nonce} {pid} {quest} {len(TILES)} {map_digest()} 16"]
    expected.extend(" ".join(map(str, row)) for row in rows())
    expected.extend(["restored 63", f"PASS {count}", ""])
    for line, (got, want) in enumerate(zip(text.split("\n"), expected, strict=True), 1):
        if got != want:
            raise ValueError(f"Generator line {line} differs, expected {want!r}")
    return count


def verify(root, nonce, *, host=False):
    verify_chain.verify(root, nonce, host=host)
    data = (root / "generator.bin").read_bytes()
    if hashlib.sha256(data).hexdigest() != generator_fixture.DIGEST:
        raise ValueError("Unexpected Phase 5 input digest")
    header = (root / "quest.txt").read_text(encoding="ascii").splitlines()[0]
    _, _, pid, quest, _, _ = header.split(" ")
    text = (root / "generator.txt").read_bytes().decode("ascii")
    return check(text, nonce, pid, quest)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--nonce", required=True, help="Independent launch nonce")
    parser.add_argument("--host", action="store_true", help="Require a host trace")
    args = parser.parse_args()
    try:
        count = verify(args.directory, args.nonce, host=args.host)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    mode = "Host" if args.host else "DataLoaded"
    print(f"{mode} matches the chain suite and {count} generator traces")


if __name__ == "__main__":
    main()
