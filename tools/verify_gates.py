"""Verify one generated gate, its native key consumption, timed plate and passage."""

import argparse
import math
from pathlib import Path
from typing import NamedTuple

import gate_fixture
import verify_dynamic
import verify_gate_objects
import verify_rooms
import world_fixture

POOL = [
    "parked refs=91 paired=0 entries=0 3d=0",
    "readback refs=91 paired=0 entries=0 3d=0",
    "inspect refs=91 paired=91 entries=91 3d=91",
]


class State(NamedTuple):
    gold: int
    silver: int
    opened: int
    attempts: int
    denied: int
    gate: int
    stage: int
    front: int
    back: int
    markers: int
    requested: int
    released: int
    supply_gold: int
    supply_silver: int


class Reading(NamedTuple):
    tick: int
    x: float
    y: float
    z: float
    state: State | None


def readings(text, nonce, pid, tid, seed, *, position_cell=world_fixture.CELL):
    prefix = f"{nonce} {pid} {tid} "
    rows = text.split("\n")
    header = ["armed", "ready", f"1 build {seed} 91", "2 inspect 91"]
    if rows[:4] != [prefix + line for line in header] or rows[-2:] != [
        prefix + f"{len(rows) - 3} stop",
        "",
    ]:
        raise ValueError("Missing or stale gate trial controls")
    last = 0
    for step, row in enumerate(rows[4:-2], 3):
        identity = prefix + f"{step} "
        if not row.startswith(identity):
            raise ValueError("Wrong trial identity, step or game thread")
        command, tick, player, cell, x, y, z, yaw, *values = row[len(identity) :].split(
            " "
        )
        if command not in ("position", "sample") or len(values) != (
            14 if command == "sample" else 0
        ):
            raise ValueError("Unexpected gate sample format")
        if (
            not tick.isdecimal()
            or not last < int(tick) < 2**64
            or player != "20"
            or cell
            != str(position_cell if command == "position" else world_fixture.CELL)
        ):
            raise ValueError("Invalid clock, player or host cell")
        last = int(tick)
        coords = tuple(map(float, (x, y, z, yaw)))
        if not all(map(math.isfinite, coords)):
            raise ValueError("Nonfinite gate position")
        state = State(*map(int, values)) if values else None
        if state and list(map(str, state)) != values:
            raise ValueError("Invalid state value")
        yield Reading(last, *coords[:3], state)


def check_lock(samples, gold, gate_y):
    missing = wrong = both = False
    previous = State(*([0] * 14))
    for sample in samples:
        s = sample.state
        for changed, x, y in (
            (s.attempts != previous.attempts, 512, gate_y + 88),
            (s.supply_gold != previous.supply_gold, 1024, 512),
            (s.supply_silver != previous.supply_silver, 1536, 512),
        ):
            if changed and (
                math.hypot(sample.x - x, sample.y - y) > 160
                or not 2040 <= sample.z <= 2100
            ):
                raise ValueError("Activation outside the switch approach")
        required, other = (s.gold, s.silver) if gold else (s.silver, s.gold)
        delivered, spare = (
            (s.supply_gold, s.supply_silver)
            if gold
            else (s.supply_silver, s.supply_gold)
        )
        if (
            s.opened not in (0, 1)
            or s.gate != s.opened
            or s.opened < previous.opened
            or not previous.denied <= s.denied <= 32767
            or s.attempts != s.denied + s.opened
            or (previous.opened and s.attempts != previous.attempts)
        ):
            raise ValueError("Invalid keyhole attempt or repeated opening")
        if (
            not previous.supply_gold <= s.supply_gold <= 1
            or not previous.supply_silver <= s.supply_silver <= 1
            or required < 0
            or required + s.opened != delivered
            or other != spare
        ):
            raise ValueError("Inventory disagrees with key supplies or consumption")
        if s.denied > previous.denied:
            if required or s.opened:
                raise ValueError("Refusal while holding the matching key")
            had_other = previous.silver if gold else previous.gold
            if other and had_other and missing:
                wrong = True
            elif not other:
                missing = True
        if required and other and wrong:
            both = True
        if s.opened and not (both and other):
            raise ValueError("Expected refusals and both keys before consuming one")
        previous = s
    if not previous.opened:
        raise ValueError("Missing successful native activation")


def check_plate(samples, gate_y):
    previous = 0
    start = None
    change = None
    idle = samples[0].tick
    for tick, x, y, z, s in samples:
        stage = 7 if s.stage == -1 else s.stage
        if not previous <= stage <= min(7, max(2, previous + 1)) or s.stage == 7:
            raise ValueError("Invalid or regressing plate stage")
        expected = (
            stage >= 2,
            2 <= stage <= 6,
            stage in (3, 4),
            stage >= 4,
            stage == 7,
        )
        if (s.front, s.back, s.markers, s.requested, s.released) != expected:
            raise ValueError("Gate states disagree with plate stage")
        if stage != previous and stage >= 2:
            # Transitions are observed on a one-second timer with scheduling jitter.
            if change is not None and tick - change < 1900:
                raise ValueError("Plate stages advanced too quickly")
            change = tick
        if stage <= 1:
            idle = tick
        elif stage == 7 and (tick - idle < 15000 or tick - start < 14000):
            raise ValueError("Plate released before five three-second timers")
        elif stage == 2 and start is None:
            # At one sample per second the player can already be past the plate.
            if (
                abs(x - 1024) > 100
                or abs(y - (gate_y - 512)) > 360
                or not 2040 <= z <= 2100
            ):
                raise ValueError("No entry near the expected pressure plate")
            start = tick
        previous = stage
    if start is None or previous != 7 or samples[-1].tick - start < 15000:
        raise ValueError("Missing closed back gate or delayed plate release")
    check_return(samples, gate_y)


def check_return(samples, gate_y):
    entered = False
    last = None
    for tick, x, y, z, s in samples:
        if abs(x - 1024) > 100 or not 2040 <= z <= 2100:
            last = None
            continue
        if s.front and s.back and y < gate_y - 800:
            entered = True
        if not entered or not s.released:
            continue
        if last and (tick - last[0] > 1700 or not -2 <= y - last[1] <= 350):
            last = None
        if last or y < gate_y - 800:
            last = tick, y
            if y > gate_y - 200:
                return
    raise ValueError(
        "No entry past the front gate and return through both released gates"
    )


def check_walk(route, gate_y):
    closed = True
    approach = blocked = crossed = False
    last_x = None
    open_start = None
    for tick, x, y, z, state in route:
        if state:
            closed = not state.gate
        if abs(y - gate_y) > 115 or not 2040 <= z <= 2100:
            last_x = None
            open_start = None
            continue
        if closed:
            if x < 0:
                raise ValueError("Already beyond the closed gate")
            if x >= 230:
                approach = True
            if approach and x < 160 and last_x is not None and abs(last_x - x) < 2:
                blocked = True
            last_x = x
        elif blocked:
            if open_start and (
                tick - open_start[0] > 1700 or not -450 <= x - open_start[1] <= 2
            ):
                open_start = None
            if x >= 230 or open_start:
                open_start = tick, x
                if x < -230:
                    crossed = True
    if not crossed:
        raise ValueError(
            "Expected repeated contact at the closed gate and passage beyond it"
        )


def check(text, nonce, pid, tid, seed, gold, gate_y):
    route = list(readings(text, nonce, pid, tid, seed))
    samples = [r for r in route if r.state]
    if not samples or any(samples[0].state):
        raise ValueError("Expected a fresh closed gate, empty inventory and idle plate")
    check_lock(samples, gold, gate_y)
    check_plate(samples, gate_y)
    check_walk(route, gate_y)
    return len(samples)


def verify(root, nonce, esp, moo, altar, seed):
    verify_rooms.verify(root, nonce)
    if esp.read_bytes() != gate_fixture.generate(altar, moo):
        raise ValueError("Wrong staged interaction fixture")
    if (root / "pool.log").read_text(encoding="ascii").splitlines() != POOL:
        raise ValueError("Missing live world pairings")
    header = (root / "quest.txt").read_text(encoding="ascii").partition("\n")[0]
    _, _, pid, quest, _, _ = header.split(" ")
    log = (root / "bridge.log").read_text(encoding="ascii").splitlines()
    (delivery,) = (row for row in log if row.endswith(" OBSE DataLoaded"))
    process, tid = delivery.split(" ")[:2]
    if process != pid:
        raise ValueError("Wrong gate process")
    world = (root / "world.txt").read_bytes().decode("ascii")
    offset = verify_dynamic.check_world(world, nonce, pid, tid, int(quest), seed)
    verify_gate_objects.check(
        (root / "gate.txt").read_bytes().decode("ascii"), nonce, pid, tid, quest, seed
    )
    (key,) = (
        row.split(" ")[-1]
        for row in world.splitlines()
        if row.startswith("tile ") and row.endswith((" 43", " 44"))
    )
    return check(
        (root / "state.log").read_bytes().decode("ascii"),
        nonce,
        pid,
        tid,
        seed,
        key == "44",
        4096 + offset,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    for name in ("esp", "moo", "altar"):
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument("--nonce", required=True)
    parser.add_argument("--seed", required=True, type=int, choices=verify_dynamic.SEEDS)
    args = parser.parse_args()
    try:
        count = verify(
            args.directory, args.nonce, args.esp, args.moo, args.altar, args.seed
        )
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(f"Seed {args.seed} passed key, gate and plate checks across {count} samples")


if __name__ == "__main__":
    main()
