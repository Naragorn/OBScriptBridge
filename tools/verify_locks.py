"""Verify the four kinds of MOO lock and an endurance run in Remastered.

Every press must follow from the state that the rows before it left behind.
The samples show loads and console gifts by their result, not by their cause.
"""

import argparse
import math
import re
from pathlib import Path
from typing import NamedTuple

import model_overlay
import verify_activate as activate
import verify_play as play
import verify_press as press
import verify_resume as resume
import verify_saves as saves

KINDS = model_overlay.COLORS
# The keyhole selector compares gold, silver and iron. Bronze is the fallback.
READS = (1, 2, 3, 3)
TOKEN = "activate22.txt"
OTHERS = (*saves.OTHERS, saves.TOKEN)
TRIAL = ("message", "message", "remove", "idle")
ENDURANCE = "bronze"
# Openings, loads, presses, and stretches at a blocked or open gate.
LEAST = (20, 20, 200, 4)
SUPPLY = 1024


class Seen(NamedTuple):
    obs: play.Observation
    keys: tuple
    opened: int
    supply: int


class Run(NamedTuple):
    effects: list
    # Samples as (opened, list), split at each refusal and state change.
    phases: list
    held: list
    loads: int
    ignored: list


def tick(text, last, first=False):
    if not press.TICK.fullmatch(text) or not last <= int(text) < 2**64:
        raise ValueError("Invalid event clock")
    if not first and int(text) - last > press.GAP:
        raise ValueError("Event too far from the last row")
    return int(text)


def observe(row, prefix, step, last):
    """Read a sample that ends with the iron and bronze counts."""
    head, *more = row.rsplit(" ", 2)
    if len(more) != 2 or any(not re.fullmatch("0|[1-9][0-9]*", n) for n in more):
        raise ValueError("Invalid iron or bronze count")
    obs = play.observe(head, prefix, step, last)
    state = obs.reading.state
    # The private switch, the plate and the second supply stay unused.
    rest = state._replace(gold=0, silver=0, opened=0, supply_gold=0)
    if any(rest) or state.opened not in (0, 1) or state.supply_gold not in (0, 1):
        raise ValueError("Unexpected switch, gate or supply state")
    keys = (state.gold, state.silver, *map(int, more))
    return Seen(obs, keys, state.opened, state.supply_gold)


def expected(quest, kind, keys, opened):
    """Predict one press from the state before it."""
    prefix = int(quest) & 0xFF000000
    effect = "idle" if opened else "remove" if keys[kind] else "message"
    after = list(keys)
    after[kind] -= effect == "remove"
    values = (
        quest,
        20,
        prefix | 0xF32,
        prefix | 0xF31,
        prefix | (0xF40 + kind),
        activate.BASE,
        READS[kind],
        model_overlay.PATHS[kind].hex(),
        *keys,
        *after,
        opened,
        int(effect != "message"),
        2 * (effect == "remove"),
        effect,
    )
    return "activate " + " ".join(map(str, values)), tuple(after), effect


def at_lock(seen):
    if not seen.obs.near(512, play.GATE_Y + 88) or not seen.obs.facing(0):
        raise ValueError("Press outside the lock approach")


class Machine:
    def __init__(self, kind, quest):
        self.kind, self.quest = kind, quest
        self.now = self.saved = None
        self.pressed = self.refused = False
        self.run = Run([], [], [], 0, [])
        self.loads = 0

    def press(self, line):
        if self.now is None:
            raise ValueError("Missing sample before the first press")
        # The save was made before the first press. No row shows its moment.
        self.saved = self.saved or self.now
        at_lock(self.now)
        keys, opened = self.now.keys, self.now.opened
        want, after, effect = expected(self.quest, self.kind, keys, opened)
        if line != want:
            raise ValueError("Press result does not follow from the state before it")
        self.run.effects.append(effect)
        self.run.held.append(keys)
        self.now = self.now._replace(keys=after, opened=int(effect != "message"))
        self.pressed, self.refused = True, effect == "message"

    def ignore(self, form):
        if form != str((int(self.quest) & 0xFF000000) | 0xF31) or self.now is None:
            raise ValueError("Unexpected foreign activator")
        self.run.ignored.append(self.now.opened)
        # The next sample must confirm the state that this row is credited to.
        self.pressed = True

    def grown(self, seen):
        """Accept a key from its supply, or one wrong key from the console."""
        gains = [b - a for a, b in zip(self.now.keys, seen.keys, strict=True)]
        if seen.opened != self.now.opened or self.now.opened:
            return False
        own = [int(i == self.kind) for i in range(4)]
        if seen.supply != self.now.supply:
            return seen.supply == 1 and gains == own and seen.obs.near(SUPPLY, 512)
        first = self.saved is None or self.run.effects == ["message"]
        return first and not gains[self.kind] and sorted(gains) == [0, 0, 0, 1]

    def loaded(self, seen):
        saved = self.saved
        if not saved or seen[1:] != saved[1:] or not self.now.opened:
            return False
        saves.restored(saved.obs, seen.obs)
        self.loads += 1
        return True

    def sample(self, seen):
        if self.now is None:
            if any(seen.keys) or seen.opened or seen.supply:
                raise ValueError("Expected no keys and a closed lock at the start")
        elif seen[1:] == self.now[1:]:
            if self.pressed:
                at_lock(seen)
        elif self.pressed or not (self.grown(seen) or self.loaded(seen)):
            raise ValueError("State changed without a press, supply or load")
        if not seen.opened and seen.obs.reading.x < 0:
            raise ValueError("Player was beyond the closed gate")
        phases = self.run.phases
        # A press already moved "now" on, so compare the lock with the phase.
        changed = self.now is None or seen[1:] != self.now[1:]
        if changed or self.refused or phases[-1][0] != seen.opened:
            phases.append((seen.opened, []))
        self.refused = False
        phases[-1][1].append(seen.obs)
        self.now, self.pressed = seen, False


def replay(text, nonce, pid, tid, quest, kind):
    prefix = f"{nonce} {pid} {tid} "
    rows = text.split("\n")
    button = (int(quest) & 0xFF000000) | 0xF32
    head = (
        "armed",
        "ready",
        f"1 build {play.player.SEED} 91",
        "2 inspect 91",
        f"listen {button}",
    )
    if rows[:5] != [prefix + line for line in head] or rows[-1] != "":
        raise ValueError("Unexpected lock trial controls")
    machine = Machine(kind, quest)
    last, step, near = 0, 3, False
    for row in rows[5:-2]:
        n = len(machine.run.effects) + 1
        m = len(machine.run.ignored) + 1
        if row.startswith(f"{prefix}press {n} "):
            clock, _, line = row[len(f"{prefix}press {n} ") :].partition(" ")
            last, near = tick(clock, last), True
            machine.press(line)
        elif row.startswith(f"{prefix}ignored {m} "):
            clock, _, form = row[len(f"{prefix}ignored {m} ") :].partition(" ")
            last, near = tick(clock, last), True
            machine.ignore(form)
        else:
            # A sample may share the tick of a press, never of another sample.
            seen = observe(row, prefix, step, last - near)
            if near and seen.obs.reading.tick - last > press.GAP:
                raise ValueError("Event too far from the next sample")
            last, near = seen.obs.reading.tick, False
            machine.sample(seen)
            step += 1
    if near or rows[-2] != f"{prefix}{step} stop":
        raise ValueError("Missing stop or final sample")
    return machine.run._replace(loads=machine.loads)


def blocked(part):
    play.walk(part, closed=True)
    # Only the samples at the gate line matter here, not the walk to a supply.
    saves.stopped([obs for obs in part if obs.facing(-math.pi / 2)])


def passes(check, part):
    try:
        check(part)
    except ValueError:
        return False
    return True


def crossed(part):
    play.walk(part, closed=False)


def unobstructed(part):
    """Reject an opened gate that holds the player for two seconds."""
    run, last = 0, None
    for obs in part:
        r = obs.reading
        held = (
            obs.facing(-math.pi / 2)
            and abs(r.y - play.GATE_Y) <= 115
            and 0 <= r.x <= 80
        )
        run = run + 1 if held and last and abs(r.x - last.x) < 2 else 0
        if run >= 2:
            raise ValueError("The opened gate still stops the player")
        last = r if held else None


def trial(run, kind):
    """One lock: nothing, then every wrong key, then its own key."""
    wrong = tuple(int(i != kind) for i in range(4))
    if tuple(run.effects) != TRIAL or run.loads or run.ignored:
        raise ValueError("Expected two refusals, one opening and one repeat")
    if run.held != [(0,) * 4, wrong, (1,) * 4, wrong]:
        raise ValueError("Expected no key, the three wrong keys, then all four")
    shut = [part for opened, part in run.phases if not opened]
    # The gate must hold after the second refusal and before the pickup.
    blocked(shut[-2])
    for part in shut[:-2] + shut[-1:]:
        if passes(blocked, part):
            raise ValueError("Unexpected walk against the closed gate")
    opened = [obs for state, part in run.phases if state for obs in part]
    unobstructed(opened)
    crossed(opened)
    return len(run.effects)


def endurance(run, kind):
    wrong = tuple(int(i != kind) for i in range(4))
    for effect, held in zip(run.effects, run.held, strict=True):
        if effect == "message" and held != wrong:
            raise ValueError("Expected the three wrong keys at every refusal")
    least_open, least_loads, least_presses, least_walks = LEAST
    shut = [part for opened, part in run.phases if not opened]
    opened = [part for opened, part in run.phases if opened]
    for part in opened:
        unobstructed(part)
    if (
        run.effects.count("remove") < least_open
        or run.effects.count("message") < least_open
        or run.loads < least_loads
        or len(run.effects) < least_presses
        or sum(passes(blocked, part) for part in shut) < least_walks
        or sum(passes(crossed, part) for part in opened) < least_walks
        or not {0, 1} <= set(run.ignored)
    ):
        raise ValueError(
            "Too few openings, refusals, loads, presses, walks or activators"
        )
    return len(run.effects)


def digests(root, nonce, loads):
    rows = (root / "save.log").read_text("ascii").splitlines()
    if len(rows) != loads + 1:
        raise ValueError("Loads in the samples and in save.log differ")
    hashes = set(resume.save_digests(root, nonce, ("save-a", *["load-a"] * loads)))
    if len(hashes) != 1:
        raise ValueError("A load used another save")


def verify(root, nonce, kind, long=False):
    index = KINDS.index(kind)

    def check(*session):
        return replay(*session, index)

    run = activate.capture(root, nonce, check, TOKEN, OTHERS)
    if long:
        digests(root, nonce, run.loads)
        return endurance(run, index)
    if (root / "save.log").exists():
        raise ValueError("A lock trial must not save or load")
    return trial(run, index)


def verify_all(roots, nonces):
    """Four trials in the order of KINDS, then the endurance run."""
    if len(roots) != 5 or len(nonces) != 5:
        raise ValueError("Expected four lock trials and one endurance run")
    if len({root.resolve() for root in roots}) != 5 or len(set(nonces)) != 5:
        raise ValueError("Independent runs require distinct directories and nonces")
    plan = [(kind, False) for kind in KINDS] + [(ENDURANCE, True)]
    return sum(
        verify(root, nonce, kind, long)
        for root, nonce, (kind, long) in zip(roots, nonces, plan, strict=True)
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--nonce", required=True, help="Independent launch nonce")
    parser.add_argument("--kind", required=True, choices=KINDS)
    parser.add_argument("--endurance", action="store_true")
    args = parser.parse_args()
    try:
        count = verify(args.directory, args.nonce, args.kind, args.endurance)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    mode = "endurance run" if args.endurance else "trial"
    print(f"Verified {count} presses in the {args.kind} lock {mode}")


if __name__ == "__main__":
    main()
