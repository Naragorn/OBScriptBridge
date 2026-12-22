"""Verify three calls to the original opener and passage through the keyed gate."""

import argparse
import math
from itertools import pairwise
from pathlib import Path
from typing import NamedTuple

import verify_effects
import verify_player_inventory as player
from verify_gates import Reading, State

CASES = 3
EMPTY, SILVER, BOTH = (0, 0), (0, 1), (1, 1)
GATE_Y = 4096


def expected(quest):
    prefix = int(quest) & 0xFF000000
    switch, gate = prefix | 0xF32, prefix | 0xF31
    for gold, silver in (EMPTY, SILVER, BOTH):
        yield (
            f"unlock gold {quest} 20 {switch} {gate} "
            f"{gold} {silver} 0 {gold} {2 * gold}"
        )


def verify_host(root, nonce):
    if verify_effects.verify_host(root, nonce) != verify_effects.CASES:
        raise ValueError("Incomplete host effects evidence")
    header = (root / "quest.txt").read_text(encoding="ascii").partition("\n")[0]
    _, _, pid, quest, _, _ = header.split(" ")
    lines = [f"PLAY17 {nonce} 0 {quest} host", *expected(quest), "PASS 3 2 1", ""]
    if pid != "0" or (root / "play.txt").read_bytes() != "\n".join(lines).encode(
        "ascii"
    ):
        raise ValueError("Unexpected host opening trial")
    return CASES


class Observation(NamedTuple):
    reading: Reading
    yaw: float

    def facing(self, angle):
        return abs(math.remainder(self.yaw - angle, math.tau)) < 0.1

    def near(self, x, y):
        r = self.reading
        return math.hypot(r.x - x, r.y - y) <= 160 and 2040 <= r.z <= 2100


def observe(row, prefix, step, last):
    reading = player.sample(row, prefix, step, last)
    return Observation(reading, float(row[len(prefix) :].split(" ")[8]))


def approaches(parts, count):
    """Require samples at the lock directly before and after each opening."""
    if len(parts) != count + 1 or not all(parts):
        raise ValueError("Missing opening calls or surrounding samples")
    for before, after in pairwise(parts):
        for obs in (before[-1], after[0]):
            if not obs.near(512, GATE_Y + 88) or not obs.facing(0):
                raise ValueError("Opening request outside the lock approach")
    return parts


def segments(text, prefix, quest, requests=None):
    """Split the samples at the opening requests, preserving order and identity."""
    rows = text.split("\n")
    head = ("armed", "ready", f"1 build {player.SEED} 91", "2 inspect 91")
    if rows[:4] != [prefix + line for line in head] or rows[-2:] != [
        prefix + f"{len(rows) - 3} stop",
        "",
    ]:
        raise ValueError("Unexpected PlayGroup trial controls")
    if requests is None:
        requests = list(expected(quest))
    result = [[]]
    last = 0
    for step, row in enumerate(rows[4:-2], 3):
        i = len(result) - 1
        if i < len(requests) and row == f"{prefix}{step} {requests[i]}":
            result.append([])
            continue
        obs = observe(row, prefix, step, last)
        last = obs.reading.tick
        result[-1].append(obs)
    return approaches(result, len(requests))


def state(pair, supplies=None, opened=0):
    # Direct PlayGroup bypasses the Phase 9 switch and stock OnActivate scripts.
    # Their latches, counters and the plate must all remain idle. Since Phase 21
    # MOO's own latch lives in the first of these locals.
    return State(*pair, opened, *([0] * 9), *(supplies or pair))


def pickup(part, before, after, x):
    if part[0].reading.state != state(before):
        raise ValueError("Wrong inventory after refusal")
    acquired = None
    for i, obs in enumerate(part):
        if acquired is None and obs.reading.state == state(before):
            continue
        if obs.reading.state != state(after):
            raise ValueError("Unexpected inventory, supply or activation state")
        if acquired is None:
            if not obs.near(x, 512):
                raise ValueError("Acquired a key outside the supply approach")
            acquired = i
    if acquired is None:
        raise ValueError("Missing key pickup")
    return part[:acquired]


def walk(part, *, closed):
    # The native gate local is an OnActivate latch, not a collision sensor.
    # Require continuous westward movement on the same line in both trials.
    last = None
    length = 0
    for obs in part:
        r = obs.reading
        if (
            not obs.facing(-math.pi / 2)
            or abs(r.y - GATE_Y) > 115
            or not 2040 <= r.z <= 2100
        ):
            last = None
            continue
        if last and not (
            700 <= r.tick - last.tick <= 1700 and -450 <= r.x - last.x <= 2
        ):
            last = None
        if last is None:
            if r.x < 230:
                continue
            length = 0
        length += 1
        if closed:
            if length >= 5 and 0 <= r.x <= 80 and abs(r.x - last.x) < 2:
                return
        elif r.x < -230:
            return
        last = r
    raise ValueError("Missing blocked approach" if closed else "Missing passage")


def before_gate(parts):
    for part in parts:
        for obs in part:
            r = obs.reading
            if abs(r.y - GATE_Y) <= 115 and r.x < 0:
                raise ValueError("Already beyond the closed gate")


def refusals(initial, missing, wrong):
    if any(obs.reading.state != state(EMPTY) for obs in initial):
        raise ValueError("Expected an idle trial without keys")
    before_gate((initial, missing, wrong))
    pickup(missing, EMPTY, SILVER, 1536)
    walk(pickup(wrong, SILVER, BOTH, 1024), closed=True)


def check(text, nonce, pid, tid, quest):
    initial, missing, wrong, opened = segments(text, f"{nonce} {pid} {tid} ", quest)
    refusals(initial, missing, wrong)
    if any(obs.reading.state != state(SILVER, BOTH) for obs in opened):
        raise ValueError("Expected only the gold key consumed and no other activation")
    walk(opened, closed=False)
    return CASES


def verify(root, nonce):
    if (root / "effects16.txt").exists() or (root / "play17.txt").read_bytes() != (
        nonce + "\n"
    ).encode("ascii"):
        raise ValueError("Require a separate launch with a fresh PlayGroup token")
    return check(*player.session(root, nonce))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--nonce", required=True)
    parser.add_argument("--host", action="store_true")
    args = parser.parse_args()
    try:
        if args.host:
            verify_host(args.directory, args.nonce)
            print(
                "Host verified 3 opening calls, 6 effect cases and 40 inventory probes"
            )
            return
        verify(args.directory, args.nonce)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print("Verified 2 refusals, 1 gold key consumed and passage through the gate")


if __name__ == "__main__":
    main()
