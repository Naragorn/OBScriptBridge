"""Verify six read-only MOO keyhole calls on the player in the seed 1871 room."""

import argparse
import math
import re
from pathlib import Path

import inventory_fixture
import verify_dynamic
import verify_gate_objects
import verify_gates
import verify_rooms
import world_fixture

SEED = 1871
PAIRS = ((0, 0), (0, 1), (1, 1))
COORDINATE = re.compile(r"-?[0-9]+(?:\.[0-9]+)?(?:e[+-][0-9]+)?")


def sample(line, prefix, step, last):
    head = f"{prefix}{step} sample "
    if not line.startswith(head):
        raise ValueError(f"Missing gate sample at step {step}")
    tick, player, cell, x, y, z, yaw, *values = line[len(head) :].split(" ")
    if not re.fullmatch(r"[1-9][0-9]{0,19}", tick) or not last < int(tick) < 2**64:
        raise ValueError("Invalid sample clock")
    if player != "20" or cell != str(world_fixture.CELL):
        raise ValueError("Unexpected player or host cell")
    if not all(COORDINATE.fullmatch(v) for v in (x, y, z, yaw)):
        raise ValueError("Invalid player position")
    coords = tuple(map(float, (x, y, z, yaw)))
    if not all(map(math.isfinite, coords)):
        raise ValueError("Nonfinite player position")
    if len(values) != len(verify_gates.State._fields):
        raise ValueError("Expected a gate sample without encounters")
    state = verify_gates.State(*map(int, values))
    if list(map(str, state)) != values:
        raise ValueError("Invalid gate state")
    return verify_gates.Reading(int(tick), *coords[:3], state)


def check(text, nonce, pid, tid, quest):
    prefix = f"{nonce} {pid} {tid} "
    rows = text.split("\n")
    head = ("armed", "ready", f"1 build {SEED} 91", "2 inspect 91")
    if (
        len(rows) != 15
        or rows[:4] != [prefix + value for value in head]
        or rows[-2:] != [prefix + "12 stop", ""]
    ):
        raise ValueError("Unexpected player inventory trial controls")
    last = 0
    for step, pair, supply_x in zip((4, 7, 10), PAIRS, (None, 1536, 1024), strict=True):
        before = sample(rows[step], prefix, step - 1, last)
        after = sample(rows[step + 2], prefix, step + 1, before.tick)
        last = after.tick
        # Both supplies match the inventory. No lock attempt or plate event.
        idle = verify_gates.State(*pair, *([0] * 10), *pair)
        if before.state != idle or after.state != idle:
            raise ValueError(f"Inventory, gate or supplies changed at step {step}")
        if supply_x is not None and (
            math.hypot(before.x - supply_x, before.y - 512) > 160
            or not 2040 <= before.z <= 2100
        ):
            raise ValueError("Key acquisition outside the supply approach")
        expected = f"{prefix}{step} keys {quest} 20"
        for i, count in enumerate(pair):
            key = (int(quest) & 0xFF000000) | (0xF40 + i)
            expected += f" {key} {count} {198 if count else 141}"
        if rows[step + 1] != expected:
            raise ValueError(f"Wrong key identity, inventory or stop at step {step}")
    return 2 * len(PAIRS)


def session(root, nonce):
    # This includes the expanded pair run, native quest, nonce and loader checks.
    verify_rooms.verify(root, nonce)
    inventory_fixture.check_digest((root / "player.bin").read_bytes())
    if (root / "pool.log").read_text(
        encoding="ascii"
    ).splitlines() != verify_gates.POOL:
        raise ValueError("Missing world pairings")
    header = (root / "quest.txt").read_text(encoding="ascii").partition("\n")[0]
    _, _, pid, quest, _, _ = header.split(" ")
    log = (root / "bridge.log").read_text(encoding="ascii").splitlines()
    (delivery,) = (row for row in log if row.endswith(" OBSE DataLoaded"))
    process, tid = delivery.split(" ")[:2]
    if process != pid:
        raise ValueError("Wrong DataLoaded process")
    verify_dynamic.check_world(
        (root / "world.txt").read_bytes().decode("ascii"),
        nonce,
        pid,
        tid,
        int(quest),
        SEED,
    )
    verify_gate_objects.check(
        (root / "gate.txt").read_bytes().decode("ascii"), nonce, pid, tid, quest, SEED
    )
    return (root / "state.log").read_bytes().decode("ascii"), nonce, pid, tid, quest


def verify(root, nonce):
    return check(*session(root, nonce))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--nonce", required=True, help="Independent launch nonce")
    args = parser.parse_args()
    try:
        count = verify(args.directory, args.nonce)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(f"Verified {count} player key checks, three missing and three present")


if __name__ == "__main__":
    main()
