"""Model the digger's path and alcove outcomes independently of the interpreter.

Keep the loader and process records with each run. A matching trace alone
cannot establish that the game executed the scripts.
"""

import argparse
import hashlib
from pathlib import Path

import chain_fixture
import verify_quest

# Path, target x/y, chance roll, secret roll. The last four paths put a
# blocker on each side in turn, covering both possible nested call counts.
CASES = (
    ("11", 0, 1, 19, 32),
    ("22", 1, 0, 19, 33),
    ("211", 1, 1, 19, 33),
    ("122", 1, 1, 19, 32),
    ("211", 1, 1, 20, 0),
    ("12", 0, 1, 0, 0),
    ("111", 0, 0, 0, 0),
    ("121", 1, 1, 0, 0),
    ("1124411", 1, 1, 0, 0),
    ("2214811", 1, 1, 0, 0),
    ("2218822", 1, 1, 0, 0),
    ("1128422", 1, 1, 0, 0),
)
MOVES = {1: (0, 1), 2: (1, 0), 4: (0, -1), 8: (-1, 0)}


def terrain(path):
    """Treat the tunnel as an undirected graph. Sum distinct exits per vertex."""
    exits = {}
    x = y = 0
    for step in map(int, path):
        dx, dy = MOVES[step]
        reverse = 4 * step if step < 4 else step // 4
        exits.setdefault((x, y), set()).add(step)
        x, y = x + dx, y + dy
        exits.setdefault((x, y), set()).add(reverse)
    return {cell: sum(edges) for cell, edges in exits.items()}, (x, y, int(path[-1]))


def checksum(tiles, events, digger):
    # Three 30x30 grids followed by three tunnel and three room vectors.
    data = bytearray()
    for grid in (tiles, {}, events):
        data.extend(grid.get((x, y), 0) for x in range(30) for y in range(30))
    for value in (*digger, 0, 0, 0):
        data.append(value)
        data.extend(bytes(29))
    digest = 2166136261
    for cell in data:
        digest = ((digest ^ cell) * 16777619) & 0xFFFFFFFF
    return digest


def outcomes(case):
    path, x, y, chance, secret = case
    tiles, digger = terrain(path)
    tile = tiles.get((x, y))
    events = {}
    direction = calls = draws = 0
    result = -1
    if tile in (5, 10):
        draws = 1
        if chance < 20:
            direction = 1 if tile == 5 else 2
            sides = [(x - 1, y), (x + 1, y)] if tile == 5 else [(x, y - 1), (x, y + 1)]
            calls = 1 if sides[0] in tiles else 2
            result = int(all(point not in tiles for point in sides))
            if result:
                draws = 2
                events[x, y] = 14 if secret < 33 else 13
                for i, j in sides:
                    if 0 <= i < 30 and 0 <= j < 30:
                        events[i, j] = 15
    return (
        draws,
        direction,
        calls,
        result,
        len(events),
        events.get((x, y), 0),
        checksum(tiles, events, digger),
    )


def check(text, nonce, pid, quest):
    expected = [f"CHAIN4 {nonce} {pid} {quest} 99 96 2880 13 14 15 20"]
    for case in CASES:
        expected.append("case " + " ".join(map(str, (*case, *outcomes(case)))))
    expected.extend(["restored 13", f"PASS {len(CASES)}", ""])
    for line, (got, want) in enumerate(zip(text.split("\n"), expected, strict=True), 1):
        if got != want:
            raise ValueError(f"Chain line {line} differs, expected {want!r}")
    return len(CASES)


def verify(root, nonce, *, host=False):
    verify_quest.verify(root, nonce, host=host)
    for name, digest in chain_fixture.DIGESTS.items():
        if hashlib.sha256((root / name).read_bytes()).hexdigest() != digest:
            raise ValueError(f"Unexpected Phase 4 input digest for {name}")
    header = (root / "quest.txt").read_text(encoding="ascii").splitlines()[0]
    _, _, pid, quest, _, _ = header.split(" ")
    text = (root / "chain.txt").read_bytes().decode("ascii")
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
    print(f"{mode} matches the quest suite and {count} tunnel and alcove traces")


if __name__ == "__main__":
    main()
