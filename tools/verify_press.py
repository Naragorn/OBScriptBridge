"""Verify four engine activations of one switch by the player."""

import argparse
import re
from pathlib import Path

import verify_activate as activate
import verify_play as play

CASES = activate.CASES
# Milliseconds between a press and the samples that place the player.
GAP = 10000
TICK = re.compile(r"[1-9][0-9]{0,19}")


def pressed(row, head, request, last):
    """Return the tick of the one press that may follow the last sample."""
    tail = f" {request}"
    if not row.startswith(head) or not row.endswith(tail):
        raise ValueError("Unexpected press number, identity or event result")
    tick = row[len(head) : -len(tail)]
    if not TICK.fullmatch(tick) or not last <= int(tick) < 2**64:
        raise ValueError("Invalid press clock")
    if int(tick) - last > GAP:
        raise ValueError("Press too far from the last sample")
    return int(tick)


def segments(text, prefix, quest, trial=activate.TRIAL, observe=play.observe):
    """Split the samples at the presses, which have no step number."""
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
        raise ValueError("Unexpected press trial controls")
    requests = list(activate.expected(quest, trial))
    result = [[]]
    last, step = 0, 3
    for row in rows[5:-2]:
        n = len(result)
        if row.startswith(prefix + "press "):
            if n > len(requests):
                raise ValueError("Unexpected extra press")
            tick = pressed(row, f"{prefix}press {n} ", requests[n - 1], last)
            # The next sample may share this tick but not precede it.
            last = tick - 1
            result.append([])
            continue
        obs = observe(row, prefix, step, last)
        if not result[-1] and n > 1 and obs.reading.tick - last > GAP + 1:
            raise ValueError("Press too far from the next sample")
        last = obs.reading.tick
        result[-1].append(obs)
        step += 1
    if rows[-2] != f"{prefix}{step} stop":
        raise ValueError("Missing stop or wrong sample count")
    return play.approaches(result, len(requests))


def check(text, nonce, pid, tid, quest):
    # Every sample must show idle private switch counters. The engine's own
    # OnActivate handler would count each press on a closed private latch, so
    # idle counters prove that the attached private script never ran.
    return activate.outcomes(segments(text, f"{nonce} {pid} {tid} ", quest))


def verify(root, nonce):
    others = ("effects16.txt", "play17.txt", "activate19.txt")
    return activate.capture(root, nonce, check, "activate20.txt", others)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--nonce", required=True, help="Independent launch nonce")
    args = parser.parse_args()
    try:
        verify(args.directory, args.nonce)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print("Verified 2 refusals, 1 opening and 1 repeat through engine activations")


if __name__ == "__main__":
    main()
