"""Check both sides of two quickloads and a cold return to the generated room.

The runner independently records save hashes and inputs. These observations
prove the state transitions, not which key the operator pressed to cause them.
"""

import argparse
import math
import re
from itertools import pairwise
from pathlib import Path

import verify_encounter as encounter

TESTING_HALL = 0x231AD


def settled(sample):
    """Compare durable fields. Rag doll poses and rendering flags can change."""
    state = sample.point.state
    if (
        state.stage != -1
        or not state.released
        or sample.living
        or any(a.disabled or not a.dead for a in sample.actors)
    ):
        raise ValueError("Expected a cleared room with the rear gate released")
    return (
        state,
        sample.potions,
        tuple((actor.gold, actor.silver, actor.potions) for actor in sample.actors),
    )


def at_switch(sample, gate_y):
    _, x, y, z, _ = sample.point
    return abs(x - 512) <= 2 and abs(y - gate_y) <= 2 and 2040 <= z <= 2100


def restored(saved, loaded, gate_y):
    if (
        settled(saved) != settled(loaded)
        or not at_switch(saved, gate_y)
        or not at_switch(loaded, gate_y)
        or math.dist(saved.point[1:4], loaded.point[1:4]) > 2
    ):
        raise ValueError("Save state or switch position did not return")


def closed_walk(samples, gate_y):
    """Require an approach and two stationary observations before re-looting."""
    initial = settled(samples[0])
    start = previous = None
    for sample in samples[1:]:
        point = sample.point
        if (
            settled(sample) != initial
            or abs(point.y - gate_y) > 40
            or not 2040 <= point.z <= 2100
            or point.x < 0
        ):
            break
        if previous is None:
            if point.x < 230:
                break
            start = point
        elif not (
            700 <= point.tick - previous.tick <= 1700
            and -450 <= point.x - previous.x <= 2
        ):
            break
        elif (
            point.x <= 60
            and abs(point.x - previous.x) <= 2
            and start.x - point.x >= 170
        ):
            return
        previous = point
    raise ValueError("No sustained stop in front of the restored gate")


def warm(scene):
    samples = scene.samples
    if len(samples) != len(scene.route) or len(samples) < 3:
        raise ValueError("Expected two complete in-cell passes")
    # Locate the only open -> closed transition and the original denial.
    (rewind,) = [
        i
        for i, (a, b) in enumerate(pairwise(samples), 1)
        if a.point.state.opened and not b.point.state.opened
    ]
    first = samples[:rewind]
    (denial,) = [
        i
        for i, (a, b) in enumerate(pairwise(first), 1)
        if a.point.state.denied < b.point.state.denied
    ]
    saved = first[denial]
    boss = saved.actors[scene.group.boss]
    if (
        saved.point.state.attempts != 1
        or encounter.keys(boss, scene.group.gold) != 1
        or boss.potions != 1
        or first[-1].point.x >= -230
        or samples[-2].point.x >= -230
    ):
        raise ValueError("Missing corpse loot, denial or displacement before load")
    restored(saved, samples[rewind], scene.gate_y)
    closed_walk(samples[rewind:], scene.gate_y)
    # Check each timeline independently, including the complete original fight.
    # No ticks are renumbered and every observation belongs to a timeline.
    second = first[:denial] + samples[rewind:-1]
    for branch in (first, second):
        encounter.check_run(
            scene._replace(route=[s.point for s in branch], samples=branch)
        )
    opened = next(s for s in samples[rewind:] if s.point.state.opened)
    restored(opened, samples[-1], scene.gate_y)
    return opened


def reentry(route, gate_y):
    """Observe a continuous walk from the entry through the plate to the arena."""
    start = None
    for point in route:
        _, x, y, z, _ = point
        if abs(x - 1024) > 100 or not 2040 <= z <= 2100:
            break
        if start is None:
            if abs(y - gate_y) > 12:
                break
        elif point.tick - start.tick > 1700 or not -450 <= y - start.y <= 10:
            break
        start = point
        if y < gate_y - 950:
            break
    if start is None or start.y >= gate_y - 950:
        raise ValueError("Missing walk through the plate after re-entry")
    previous = start
    for i, point in enumerate(route):
        if point.tick < start.tick:
            continue
        if (
            point.tick - previous.tick > 1700
            or point.y >= gate_y - 950
            or abs(point.x - 1024) > 100
            or not 2040 <= point.z <= 2100
        ):
            break
        previous = point
        if point.tick - start.tick >= 3800:
            encounter.passage(route[i + 1 :], gate_y)
            return
    raise ValueError("No sustained observation beyond the plate")


def cold(scene, saved):
    if not scene.samples or not scene.route[0].state:
        raise ValueError("Missing initial in-cell sample")
    restored(saved, scene.samples[0], scene.gate_y)
    reference = settled(saved)
    if any(settled(s) != reference for s in scene.samples):
        raise ValueError("Actor, loot or gate state changed after cold load")
    (away,) = [i for i, p in enumerate(scene.route) if p.state is None]
    encounter.passage(scene.route[:away], scene.gate_y)
    reentry(scene.route[away + 1 :], scene.gate_y)


def save_digests(root, nonce, labels):
    rows = (root / "save.log").read_bytes().decode("ascii").splitlines()
    for row, name in zip(rows, labels, strict=True):
        token, action, digest = row.split(" ")
        if token != nonce or action != name or not re.fullmatch("[0-9a-f]{64}", digest):
            raise ValueError("Invalid save record or stale trial")
        yield digest


def checkpoints(first, second, nonces):
    """Require two saves, a reload of each and a cold load of the second."""
    one, two = nonces
    if one == two:
        raise ValueError("Independent runs require distinct nonces")

    a, load_a, b, load_b = save_digests(
        first, one, ("save-a", "load-a", "save-b", "load-b")
    )
    (cold_b,) = save_digests(second, two, ("cold-b",))
    if a == b or a != load_a or b != load_b or b != cold_b:
        raise ValueError("Expected distinct saves and exact matching reloads")


def verify(first, second, nonces, seed, moo, altar):
    checkpoints(first, second, nonces)
    one, two = nonces

    def load(root, nonce, **options):
        return encounter.load_scene(
            root, nonce, root / "OBScriptBridge.esp", moo, altar, seed, **options
        )

    initial = load(first, one)
    saved = warm(initial)
    resumed = load(second, two, position_cell=TESTING_HALL)
    cold(resumed, saved)
    return len(initial.samples), len(resumed.samples)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("first", type=Path)
    parser.add_argument("second", type=Path)
    parser.add_argument("--nonces", nargs=2, required=True)
    parser.add_argument(
        "--seed", type=int, required=True, choices=tuple(encounter.GROUPS)
    )
    parser.add_argument("--moo", type=Path, required=True)
    parser.add_argument("--altar", type=Path, required=True)
    args = parser.parse_args()
    try:
        counts = verify(
            args.first, args.second, args.nonces, args.seed, args.moo, args.altar
        )
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(
        f"Seed {args.seed} passed two restores, cold load and re-entry ({counts[0]} + {counts[1]} samples)"
    )


if __name__ == "__main__":
    main()
