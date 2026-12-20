"""Compare the C++ host with a graph model on fixed and seeded tunnel paths."""

import argparse
import random
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

from verify_chain import CASES, MOVES, outcomes, terrain

EDGE_PATHS = (
    ("2" * 29 + "11", 29, 1),
    ("1" * 29 + "22", 1, 29),
    ("2" * 29 + "1" * 29, 29, 28),
    ("1" * 29 + "2" * 29, 28, 29),
)


def walk(rng):
    x = y = 0
    steps = []
    for _ in range(rng.randint(5, 150)):
        directions = [
            direction
            for direction, (dx, dy) in MOVES.items()
            if 0 <= x + dx < 30 and 0 <= y + dy < 30
        ]
        move = rng.choice(directions)
        dx, dy = MOVES[move]
        x += dx
        y += dy
        steps.append(str(move))
    return "".join(steps)


def samples():
    yield from CASES
    for path, x, y in EDGE_PATHS:
        for chance in (0, 19, 20, 99):
            for secret in (0, 32, 33, 99):
                yield path, x, y, chance, secret
    rng = random.Random(20261220)
    for _ in range(150):
        path = walk(rng)
        tiles, _ = terrain(path)
        # Prefer straight tiles where the alcove branch can reach the sides call.
        targets = [cell for cell, exits in tiles.items() if exits in (5, 10)] or list(
            tiles
        )
        for _ in range(3):
            x, y = rng.choice(targets)
            yield (
                path,
                x,
                y,
                rng.choice((0, 5, 19, 20, 99)),
                rng.choice((0, 32, 33, 99)),
            )


def encode(fields):
    return (" ".join(map(str, fields)) + "\n").encode("ascii")


def compare(executable, root):
    cases = list(samples())
    run = subprocess.run(
        [executable, root],
        input=b"".join(map(encode, cases)),
        stdout=subprocess.PIPE,
        check=True,
    )
    lines = run.stdout.splitlines(keepends=True)
    if len(lines) != len(cases):
        raise ValueError(f"Expected {len(cases)} host responses, got {len(lines)}")
    for number, (case, line) in enumerate(zip(cases, lines, strict=True), 1):
        expected = encode(outcomes(case))
        if line != expected:
            raise ValueError(
                f"Case {number} {case} returned {line!r}, expected {expected!r}"
            )
    moves = sum(len(case[0]) for case in cases)
    print(f"Host matches {len(cases)} tunnel cases covering {moves} moves")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("executable", type=Path)
    parser.add_argument(
        "root", type=Path, help="Local directory with the four bytecode inputs"
    )
    args = parser.parse_args()
    try:
        compare(args.executable.resolve(), args.root)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
