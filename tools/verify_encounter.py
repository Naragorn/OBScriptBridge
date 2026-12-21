"""Verify sampled native combat, corpse inventory, key spending and gate passage.

Samples cannot attribute a kill or reveal which UI action transferred loot.
The inventory proof does not depend on a particular distance to the corpse.
"""

import argparse
import math
from pathlib import Path
from typing import NamedTuple

import encounter_fixture
import verify_dynamic
import verify_gate_objects
import verify_gates
import verify_rooms
import world_fixture


class Group(NamedTuple):
    size: int
    boss: int
    grunt: int
    gold: bool


GROUPS = {1871: Group(7, 5, 0x1E5EA, True), 66468: Group(4, 1, 0x1E5F4, False)}


class Actor(NamedTuple):
    disabled: int
    dead: int
    gold: int
    silver: int
    potions: int
    paired: int
    has_3d: int
    combat: int
    x: float
    y: float
    z: float


class Sample(NamedTuple):
    point: verify_gates.Reading
    potions: int
    living: int
    actors: tuple[Actor, ...]


class Arena(NamedTuple):
    left: int
    right: int
    bottom: int
    top: int

    def contains(self, v):
        return (
            self.left <= v.x <= self.right
            and self.bottom <= v.y <= self.top
            and 2000 <= v.z <= 2400
        )


def placement(text, nonce, pid, tid, quest, seed, group):
    model = verify_rooms.Probe((15, 23), 1, seed=seed)
    while model.active:
        model.step()
    markers = sorted(xy for xy, event in model.events.items() if event == 40)
    if len(markers) != group.size or (44 in model.events.values()) != group.gold:
        raise ValueError("Unexpected encounter events")
    left, bottom, width, height = model.bounds
    ax, ay = model.plate[0], bottom + 1
    lines = [f"ACTOR10 {nonce} {pid} {tid} {quest} {seed}"]
    first = (int(quest) & 0xFF000000) | 0xF60
    for i, (x, y) in enumerate(markers):
        base = 0x1E5EC if i == group.boss else group.grunt
        px, py = 1024 + (x - ax) * 512, 1024 + (y - ay) * 512
        lines.append(f"actor {first + i} {base} {px} {py} 2100 0")
    if text != "\n".join(lines) + "\n":
        raise ValueError("Wrong encounter actor, base, pose or trial identity")
    # Nominal outer tile edges, half a pitch beyond the outermost tile centers.
    x0 = 1024 + (left - ax) * 512 - 256
    y0 = 1024 + (bottom - ay) * 512 - 256
    return Arena(x0, x0 + width * 512, y0, y0 + height * 512)


def quantity(text):
    value = int(text)
    if not 0 <= value <= 32767 or text != str(value):
        raise ValueError("Invalid encounter quantity")
    return value


def actor(fields):
    v = Actor(*map(quantity, fields[:8]), *map(float, fields[8:]))
    if max(v.disabled, v.dead, v.paired, v.has_3d, v.combat) > 1:
        raise ValueError("Invalid creature status flag")
    if not all(map(math.isfinite, (v.x, v.y, v.z))):
        raise ValueError("Nonfinite creature coordinates")
    return v


def readings(text, nonce, pid, tid, seed, group, *, position_cell=world_fixture.CELL):
    # Keep the Phase 9 control, step, player, cell and clock checks intact.
    lines = text.split("\n")
    extra = []
    for i in range(4, len(lines) - 2):
        fields = lines[i].split(" ")
        if fields[4:5] != ["sample"]:
            continue
        if len(fields) != 28 + 11 * group.size:
            raise ValueError("Wrong encounter sample width")
        lines[i] = " ".join(fields[:26])
        actors = tuple(actor(fields[j : j + 11]) for j in range(28, len(fields), 11))
        extra.append((quantity(fields[26]), quantity(fields[27]), actors))
    route = list(
        verify_gates.readings(
            "\n".join(lines), nonce, pid, tid, seed, position_cell=position_cell
        )
    )
    points = (r for r in route if r.state is not None)
    samples = [Sample(r, *data) for r, data in zip(points, extra, strict=True)]
    return route, samples


def plate(samples, gate_y):
    previous = 0
    changed = None
    for sample in samples:
        tick, x, y, z, s = sample.point
        stage = 7 if s.stage == -1 else s.stage
        if s.stage == 7 or not previous <= stage <= min(7, max(2, previous + 1)):
            raise ValueError("Missing or regressing plate stage")
        expected = (
            stage >= 2,
            2 <= stage <= 6,
            stage in (3, 4),
            stage >= 4,
            stage == 7,
        )
        if (s.front, s.back, s.markers, s.requested, s.released) != expected:
            raise ValueError("Plate and gate states disagree")
        if (
            stage == 2
            and previous < 2
            and (
                abs(x - 1024) > 100
                or abs(y - (gate_y - 512)) > 360
                or not 2040 <= z <= 2100
            )
        ):
            raise ValueError("No entry near the trigger plate")
        if stage != previous and stage >= 2:
            if changed is not None and tick - changed < 1900:
                raise ValueError("Compressed plate timers")
            changed = tick
        previous = stage
    if previous != 7:
        raise ValueError("Missing rear gate release")


def battle(samples, group, arena):
    previous = samples[0]
    deployed = False
    first_wait = None
    for sample in samples:
        s = sample.point.state
        for old, current in zip(previous.actors, sample.actors, strict=True):
            if current.disabled != (not s.requested) or current.dead < old.dead:
                raise ValueError("Creature hidden, enabled early or resurrected")
            if current.disabled and (current.dead or current.combat):
                raise ValueError("Creature active before spawn")
            # Opponents may leave via the doorway, but a live actor returning
            # to the inn below (observed Z around -130) invalidates the run.
            if deployed and not current.dead and current.z < 2000:
                raise ValueError("Living creature fell below the arena")
        alive = group.size - sum(v.dead for v in sample.actors)
        living = sample.living
        if s.stage == 5:
            # Slot 8 polls on a three-second timer. It can lag a death, never lead it.
            if not max(1, alive) <= living <= previous.living:
                raise ValueError("Living count inconsistent with native deaths")
            if first_wait is None:
                first_wait = sample.point.tick
            # Allow the first stage-5 interval for placement. Require one
            # simultaneous observation of the full live group after that.
            if (
                sample.point.tick - first_wait >= 3000
                and alive == group.size
                and 2000 <= sample.point.z <= 2400
                and all(
                    v.paired and v.has_3d and arena.contains(v) for v in sample.actors
                )
                and any(v.combat for v in sample.actors)
            ):
                deployed = True
        elif living != (group.size if s.stage == 4 else 0):
            raise ValueError("Wrong living count before or after combat")
        if s.stage in (6, -1) and alive:
            raise ValueError("Encounter released with surviving actors")
        previous = sample
    if not deployed:
        raise ValueError(
            "Missing live group in arena combat with sustained living lock"
        )


def keys(owner, gold):
    wanted, wrong = (owner.gold, owner.silver) if gold else (owner.silver, owner.gold)
    if wrong or wanted not in (0, 1):
        raise ValueError("Wrong or duplicated encounter key")
    return wanted


def loot(samples, group):
    initial = samples[0].potions
    corpse = False
    previous = samples[0]
    for sample in samples:
        s = sample.point.state
        for i, v in enumerate(sample.actors):
            if i != group.boss and (
                v.gold or v.silver or v.potions != samples[0].actors[i].potions
            ):
                raise ValueError("Unexpected grunt inventory change")
        boss = sample.actors[group.boss]
        old = previous.actors[group.boss]
        key, hand = keys(boss, group.gold), keys(s, group.gold)
        if s.supply_gold or s.supply_silver:
            raise ValueError("Supply switch used in an encounter")
        if key + hand + s.opened != s.requested:
            raise ValueError("Encounter key not conserved")
        gained = sample.potions - initial
        if gained not in (0, 1) or boss.potions + gained != s.requested:
            raise ValueError("Healing potion not conserved")
        if previous.point.state.requested and (
            keys(old, group.gold) < key or old.potions < boss.potions
        ):
            raise ValueError("Encounter loot returned to boss")
        if boss.dead and key and boss.potions:
            corpse = True
        if (hand or s.opened or gained) and not corpse:
            raise ValueError("Missing dead boss with both loot items before transfer")
        previous = sample
    if not corpse or samples[-1].potions != initial + 1:
        raise ValueError("Missing corpse or potion transfer")


def unlock(samples, group, gate_y):
    previous = samples[0].point.state
    for sample in samples:
        _, x, y, z, s = sample.point
        if (
            s.opened not in (0, 1)
            or s.opened != s.gate
            or s.attempts != s.denied + s.opened
            or not previous.denied <= s.denied <= 32767
            or (previous.opened and (not s.opened or previous.attempts != s.attempts))
        ):
            raise ValueError("Invalid gate activation")
        if s.attempts != previous.attempts and (
            math.hypot(x - 512, y - gate_y - 88) > 160 or not 2040 <= z <= 2100
        ):
            raise ValueError("Remote keyhole activation")
        if s.denied > previous.denied and (keys(s, group.gold) or s.opened):
            raise ValueError("Denied while holding the matching key")
        if (
            s.opened
            and not previous.opened
            and (
                not previous.released
                or not keys(previous, group.gold)
                or sample.potions != samples[0].potions + 1
            )
        ):
            raise ValueError("Expected loot and release before key use")
        previous = s
    if not previous.opened:
        raise ValueError("Missing keyed activation")


def passage(route, gate_y):
    opened = False
    last = None
    for tick, x, y, z, s in route:
        if s:
            opened = bool(s.opened)
        if abs(y - gate_y) > 115 or not 2040 <= z <= 2100:
            last = None
            continue
        if not opened:
            if x < 0:
                raise ValueError("Crossed the closed gate")
            continue
        if last and (tick - last[0] > 1700 or not -450 <= x - last[1] <= 2):
            last = None
        if last or x >= 230:
            last = (tick, x)
            if x < -230:
                return
    raise ValueError("Missing walk through the opened gate")


class Scene(NamedTuple):
    group: Group
    arena: Arena
    gate_y: int
    route: list[verify_gates.Reading]
    samples: list[Sample]


def load_scene(root, nonce, esp, moo, altar, seed, *, position_cell=world_fixture.CELL):
    if seed not in GROUPS:
        raise ValueError("Unknown encounter seed")
    group = GROUPS[seed]
    verify_rooms.verify(root, nonce)
    if esp.read_bytes() != encounter_fixture.generate(altar, moo, seed):
        raise ValueError("Wrong staged encounter fixture")

    def text(filename):
        return (root / filename).read_bytes().decode("ascii")

    if text("pool.log").splitlines() != verify_gates.POOL:
        raise ValueError("Missing paired layout")
    _, _, pid, quest, _, _ = text("quest.txt").splitlines()[0].split(" ")
    (delivery,) = (
        r for r in text("bridge.log").splitlines() if r.endswith(" OBSE DataLoaded")
    )
    process, tid = delivery.split(" ")[:2]
    if process != pid:
        raise ValueError("Wrong encounter process")
    offset = verify_dynamic.check_world(
        text("world.txt"), nonce, pid, tid, int(quest), seed
    )
    verify_gate_objects.check(text("gate.txt"), nonce, pid, tid, quest, seed)
    arena = placement(text("actor.txt"), nonce, pid, tid, quest, seed, group)
    route, samples = readings(
        text("state.log"), nonce, pid, tid, seed, group, position_cell=position_cell
    )
    return Scene(group, arena, 4096 + offset, route, samples)


def check_run(scene):
    group, arena, gate_y, route, samples = scene
    if not samples or any(samples[0].point.state):
        raise ValueError("Missing initial closed, idle gate with no keys")
    plate(samples, gate_y)
    battle(samples, group, arena)
    loot(samples, group)
    unlock(samples, group, gate_y)
    passage(route, gate_y)
    return len(samples)


def verify(root, nonce, esp, moo, altar, seed):
    return check_run(load_scene(root, nonce, esp, moo, altar, seed))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    for name in ("esp", "moo", "altar"):
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument("--nonce", required=True)
    parser.add_argument("--seed", required=True, type=int, choices=tuple(GROUPS))
    args = parser.parse_args()
    try:
        count = verify(
            args.directory, args.nonce, args.esp, args.moo, args.altar, args.seed
        )
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(
        f"Seed {args.seed} passed encounter, inventory and gate checks across {count} samples"
    )


if __name__ == "__main__":
    main()
