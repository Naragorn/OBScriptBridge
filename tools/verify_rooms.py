"""Check the exact Phase 6 maps, digger traces and keyed room events.

The independent model covers the controlled room probes and straight,
unobstructed branches only. No actor, treasure or room is spawned in-world.
"""

import argparse
import hashlib
import struct
from collections import Counter
from pathlib import Path

import rooms_fixture
import verify_generator
from verify_chain import MOVES

KEY_ROLLS = {"iron": 0, "bronze": 0.1, "silver": 0.3, "gold": 0.8}
SEED = 1871
DIRECT = (
    "front",
    "blocked",
    "border",
    "pending",
    "plate",
    "halfsplit",
    "nosplit",
    "north",
    "south",
    "west",
)
CALLS = (
    "parent",
    "split",
    "side",
    "front",
    "at",
    "fit",
    "create",
    "entrance",
    "addkey",
    "keyhole",
    "actors",
    "treasure",
    "red",
    "draws",
    "rand",
)
REVERSE = {1: 4, 2: 8, 4: 1, 8: 2}


def float32(value):
    return struct.unpack("<f", struct.pack("<f", value))[0]


def advance(point, direction):
    x, y = point
    dx, dy = MOVES[direction]
    return x + dx, y + dy


def inside(point):
    return all(0 <= n < 30 for n in point)


def rectangle(x, y, width, height):
    # Wall masks intersect at the corners. The low nibble holds entrances.
    for i in range(width):
        horizontal = 6 if i == 0 else 9 if i == width - 1 else 15
        for j in range(height):
            vertical = 3 if j == 0 else 12 if j == height - 1 else 15
            yield (x + i, y + j), (horizontal & vertical) << 4


class Probe:
    def __init__(self, point, heading, *, seed=None):
        self.state = seed
        self.since_room = 0
        self.diggers = {1: (point, heading)}
        self.active = 1
        self.moves = []
        self.calls = Counter()
        self.tiles = {}
        self.height = {}
        self.events = {}
        self.gates = self.status = self.difficulty = 0

    def random_word(self):
        # A single stream supplies every draw across all diggers and callees.
        n = self.state
        n ^= (n << 13) & 0xFFFFFFFF
        n ^= n >> 17
        n ^= (n << 5) & 0xFFFFFFFF
        self.state = n
        return n

    def percent(self, value=99):
        self.calls["draws"] += 1
        return value if self.state is None else self.random_word() % 100

    def rand(self, low, high, fraction=0):
        self.calls["rand"] += 1
        if self.state is not None:
            fraction = self.random_word() / 2**32
        # xOBSE converts both bounds and their difference to float before
        # combining the range with the double-precision draw.
        low, high = sorted((float32(low), float32(high)))
        return int(low + float32(high - low) * fraction)

    def room(self, point, direction, key, fractions=(0, 0, 0, 0)):
        self.calls["at"] += 1
        width = self.rand(3, 6.999, fractions[0])
        height = self.rand(3, 6.999, fractions[1])
        ox = self.rand(1, width - 2, fractions[2])
        oy = self.rand(1, height - 2, fractions[3])
        plate = advance(point, direction) if key else point
        x, y = plate
        offset = {1: (-ox, 1), 2: (1, -oy), 4: (-ox, -height), 8: (-width, -oy)}
        dx, dy = offset[direction]
        bounds = (x + dx, y + dy, width, height)
        room = dict(rectangle(*bounds))
        self.calls["fit"] += 1
        if not all(map(inside, room)) or room.keys() & (
            self.tiles.keys() | self.events.keys()
        ):
            return 0
        if plate in (self.tiles if key else self.events):
            return 0

        level = self.height.get(point, 0)
        if key:
            self.tiles[plate] = direction | REVERSE[direction]
            self.height[plate] = level
            self.calls["addkey"] += 1
            if not self.status and plate not in self.events:
                self.plate, self.bounds = plate, bounds
                self.events[plate] = 20
                self.status = 1
        self.calls["create"] += 1
        self.tiles.update(room)
        self.height.update(dict.fromkeys(room, level))
        self.calls["entrance"] += 1
        self.tiles[point] |= direction
        self.tiles[advance(plate, direction)] |= direction
        return 1

    def side(self):
        self.calls["side"] += 1
        point, heading = self.diggers[self.active]
        choices = (2, 8) if heading in (1, 4) else (1, 4)
        direction = choices[self.percent() >= 50]
        key = self.percent(0) < 75 and not self.status & 1
        return self.room(point, direction, key)

    def split(self, rolls=(99, 99)):
        self.calls["split"] += 1
        point, heading = self.diggers[self.active]
        if self.status or point in self.events:
            return 0
        before = self.active
        choices = (2, 8) if heading in (1, 4) else (1, 4)
        for direction, roll in zip(choices, rolls, strict=True):
            if self.percent(roll) >= 50:
                self.active += 1
                self.diggers[self.active] = point, direction
        return int(self.active > before)

    def keyhole(self, fraction):
        self.calls["keyhole"] += 1
        # Level four of four, normal settings. Truncate each weight before
        # calculating the next total, as the integer locals do.
        penalties = [abs(4 - target) * 100 // 4 for target in range(1, 5)]
        scores = [(25 * (100 - p)) ** 2 for p in penalties]
        weights = [100 * score // sum(scores) for score in scores]
        roll = self.rand(0, sum(weights), fraction)
        for key, weight in enumerate(weights, 9):
            if roll < weight:
                return key
            roll -= weight
        raise ValueError("Invalid keyhole draw")

    def populate(self, key, group):
        self.calls["actors"] += 1
        x, y, width, height = self.bounds

        def location(fx, fy):
            return self.rand(x, x + width - 0.01, fx), self.rand(
                y, y + height - 0.01, fy
            )

        count = self.rand(3, 5 + key - 9 + 0.99)
        # Fixed probes force the first treasure only. Random probes draw all.
        attempts = ((2,), (1, 2), (2, 3, 1), (3, 4, 2, 1))[key - 9]
        first = True
        for event, total in zip((17, 16, 18, 19), attempts):
            self.calls["treasure"] += 1
            for _ in range(total):
                if self.percent(0 if first else 99) < 50:
                    self.events[location(0.9, 0)] = event
                first = False
        for i in range(count):
            offset = (0, 0.5, 0.9)[i] if self.state is None else 0
            self.events[location(offset, offset)] = group + 8
        for point, _ in rectangle(*self.bounds):
            self.tiles[point] += 2048

    def gate(self, point, fraction):
        if self.status == 1:
            self.activator = point
            self.events[point] = 20
            self.status = 3
        elif self.status == 3:
            if self.events[self.activator] != 20 or self.events[self.plate] != 20:
                raise ValueError("Gate reservations lost")
            self.gates += 1
            group = self.gates << 5
            self.difficulty = self.keyhole(fraction)
            self.populate(self.difficulty, group)
            self.events[self.plate] = group + 7
            self.events[self.activator] = group + self.difficulty
            self.events[point] = group + 5
            self.status = 0

    def branch(self):
        self.since_room += 1
        if self.state is not None:
            if self.since_room <= 4:
                return
            split = self.percent() < 5
            room = not split and self.percent() < 10
        else:
            split = self.percent(0 if len(self.moves) == 4 else 99) < 25
            room = not split and self.percent(0 if len(self.moves) == 1 else 99) < 25
        if (split and self.split()) or (room and self.side()):
            self.since_room = 0

    def step(self, fraction=0):
        point, heading = self.diggers[self.active]
        self.percent()  # Straight pick.
        target = advance(point, heading)
        if not inside(target):
            if self.status or self.tiles[point] not in REVERSE or point in self.events:
                raise ValueError("Expected a closed tile for the red teleporter")
            self.calls["red"] += 1
            self.events[point] = 4
            self.active -= 1
            return
        if target in self.tiles or target in self.events:
            raise ValueError("Unexpected scheduler retry")
        self.moves.append(f"{self.active}:{heading}")
        self.calls["parent"] += 1
        self.tiles[point] = self.tiles.get(point, 0) | heading
        self.tiles[target] = REVERSE[heading]
        self.diggers[self.active] = target, heading
        self.percent()  # Stairs.
        straight = self.tiles[point] in (5, 10)
        if straight:
            self.percent()  # Alcove.
        gate = self.percent()  # Also consumed with a pending key.
        if straight and point not in self.events:
            if gate < 15 and not self.status:
                raise ValueError("Unexpected lever gate in keyed room probe")
            self.gate(point, fraction)
        self.branch()

    def rows(self, name, result):
        yield (
            "case",
            name,
            result,
            len(self.diggers),
            self.active,
            self.gates,
            self.status,
            self.difficulty,
            *(self.calls[c] for c in CALLS),
        )
        yield "moves", *self.moves
        points = sorted(self.tiles.keys() | self.height.keys() | self.events.keys())
        cells = []
        for point in points:
            fields = [g.get(point, 0) for g in (self.tiles, self.height, self.events)]
            if any(fields):
                cells.append(",".join(map(str, (*point, *fields))))
        yield "cells", *cells
        diggers = [f"{i}:{x},{y},{d}" for i, ((x, y), d) in self.diggers.items()]
        yield "diggers", *diggers


def direct(name):
    point = (28, 10) if name == "border" else (10, 10)
    heading = {"north": 1, "south": 4, "west": 8, "plate": 1, "pending": 1}.get(name, 2)
    model = Probe(point, heading)
    model.tiles[point] = REVERSE[heading]
    if name in ("pending", "plate"):
        if name == "plate":
            model.events[9, 10] = 15
        result = model.side()
        if name == "pending":
            result = model.split()
    elif name in ("halfsplit", "nosplit"):
        result = model.split((49, 50 if name == "halfsplit" else 49))
    else:
        model.calls["front"] += 1
        fractions = (0, 0, 0, 0)
        if name in ("front", "blocked"):
            fractions = (0.5, 0.8, 0.9, 0.9)
            model.height[point] = -128
        if name == "blocked":
            model.events[14, 12] = 15
        result = model.room(point, heading, False, fractions)
    return model.rows(name, result)


def rows():
    for name, fraction in KEY_ROLLS.items():
        model = Probe((15, 23), 1)
        while model.active:
            model.step(fraction)
        yield from model.rows(name, 0)
    for name in DIRECT:
        yield from direct(name)
    model = Probe((15, 23), 1, seed=SEED)
    while model.active:
        model.step()
    yield from model.rows(f"seed{SEED}", 0)


def check(text, nonce, pid, quest):
    count = len(KEY_ROLLS) + len(DIRECT) + 1
    expected = [f"ROOM6 {nonce} {pid} {quest} 16"]
    expected.extend(" ".join(map(str, row)) for row in rows())
    expected.extend(["restored 90", f"PASS {count}", ""])
    for line, (got, want) in enumerate(zip(text.split("\n"), expected, strict=True), 1):
        if got != want:
            raise ValueError(f"Room line {line} differs, expected {want!r}")
    return count


def verify(root, nonce, *, host=False):
    verify_generator.verify(root, nonce, host=host)
    data = (root / "rooms.bin").read_bytes()
    if hashlib.sha256(data).hexdigest() != rooms_fixture.DIGEST:
        raise ValueError("Unexpected Phase 6 input digest")
    header = (root / "quest.txt").read_text(encoding="ascii").splitlines()[0]
    _, _, pid, quest, _, _ = header.split(" ")
    text = (root / "rooms.txt").read_bytes().decode("ascii")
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
    print(f"{mode} matches the generator suite and {count} room traces")


if __name__ == "__main__":
    main()
