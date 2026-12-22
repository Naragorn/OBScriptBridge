"""Verify that the original lock follows the save through two loads and a cold start.

The runner records the save hashes independently. The samples show each load as
a jump back to the saved position and state, not which key caused it. A repeated
load of the same save looks the same. That includes the return to the room in the
second process, which ends at the saved position.
"""

import argparse
import math
from itertools import pairwise
from pathlib import Path

import verify_activate as activate
import verify_play as play
import verify_press as press
import verify_resume as resume
import verify_search
import world_fixture

REFUSE, _, OPEN, REPEAT = activate.TRIAL
FIRST = (REFUSE, REFUSE, OPEN, REPEAT, OPEN, REPEAT, REPEAT)
SECOND = (REPEAT, REPEAT)
CASES = len(FIRST) + len(SECOND)
TOKEN = "activate21.txt"
OTHERS = ("effects16.txt", "play17.txt", "activate19.txt", "activate20.txt")
KEYLESS = play.state(play.EMPTY)
CLOSED = play.state(play.BOTH)
OPENED = play.state(play.SILVER, play.BOTH, opened=1)
# Beyond this X the player has passed the gate, as in `play.walk`.
PASSED = -230


def constant(part, state):
    if any(obs.reading.state != state for obs in part):
        raise ValueError("Inventory, supplies or latch disagree with the presses")


def restored(saved, loaded):
    # The next press already places the saved sample at the lock.
    if math.dist(saved.reading[1:4], loaded.reading[1:4]) > 2 or not loaded.facing(0):
        raise ValueError("Load did not return to the saved position")


def supplies(part):
    """Take silver, then gold. Neither pickup may change anything else."""
    gold = next((i for i, o in enumerate(part) if o.reading.state == CLOSED), 0)
    if not gold:
        raise ValueError("Missing both keys before the opening")
    play.pickup(part[:gold], play.EMPTY, play.SILVER, 1536)
    play.pickup(part[gold - 1 :], play.SILVER, play.BOTH, 1024)


def stopped(part):
    """Require a closed gate to hold the player at the westernmost point."""
    end = min(obs.reading.x for obs in part)
    held = [obs.reading.x - end < 2 for obs in part]
    start = held.index(True)
    if not 0 <= end <= 80 or sum(held) < 3 or not all(held[start : start + sum(held)]):
        raise ValueError("Closed gate did not stop the player")


def reload(part, saved, state):
    """Return the samples since the return from beyond the open gate."""
    passed = [obs.reading.x < PASSED for obs in part]
    returns = [i for i, (a, b) in enumerate(pairwise(passed), 1) if a and not b]
    if len(returns) != 1:
        raise ValueError("Expected one return from beyond the gate")
    before, after = part[: returns[0]], part[returns[0] :]
    constant(before, OPENED)
    play.walk(before, closed=False)
    constant(after, state)
    restored(saved, after[0])
    return after


def warm(text, nonce, pid, tid, quest):
    """Check the first process and return the last sample before save B."""
    parts = press.segments(text, f"{nonce} {pid} {tid} ", quest, FIRST)
    initial, refused, keys, opened, load_a, reopened, load_b, final = parts
    constant(initial + refused, KEYLESS)
    supplies(keys)
    constant(opened + reopened + final, OPENED)
    # Press 5 can only open again if the latch followed the save. A latch in
    # process memory was already set by press 3.
    closed = reload(load_a, keys[-1], CLOSED)
    shut = (initial, refused, keys, closed)
    play.before_gate(shut)
    # The shared check covers only the corridor line.
    if any(obs.reading.x < 0 for part in shut for obs in part):
        raise ValueError("Player was beyond the closed gate")
    play.walk(closed, closed=True)
    stopped(closed)
    reload(load_b, reopened[-1], OPENED)
    return reopened[-1]


def locate(row, prefix, step, last):
    """Read a sample, or a position without state outside the room."""
    head = f"{prefix}{step} position "
    if not row.startswith(head):
        return play.observe(row, prefix, step, last)
    values = row[len(head) :].split(" ")
    if len(values) != 7 or values[2] != str(resume.TESTING_HALL):
        raise ValueError("Unexpected position outside the room")
    # Share the clock, player and coordinate checks with the samples.
    values[2] = str(world_fixture.CELL)
    padding = ["0"] * len(KEYLESS)
    line = f"{prefix}{step} sample {' '.join(values + padding)}"
    obs = play.observe(line, prefix, step, last)
    return obs._replace(reading=obs.reading._replace(state=None))


def cold(saved, text, nonce, pid, tid, quest):
    """Check the process that knows the opening only from save B."""
    prefix = f"{nonce} {pid} {tid} "
    initial, left, final = press.segments(text, prefix, quest, SECOND, locate)
    outside = [i for i, obs in enumerate(left) if obs.reading.state is None]
    if len(outside) != 1:
        raise ValueError("Expected exactly one position outside the room")
    before, after = left[: outside[0]], left[outside[0] + 1 :]
    if not after:
        raise ValueError("Missing sample after the return")
    constant(initial + before + after + final, OPENED)
    restored(saved, initial[0])
    play.walk(before, closed=False)


def verify(first, second, nonces):
    one, two = nonces
    if first.resolve() == second.resolve():
        raise ValueError("Independent runs require distinct directories")
    resume.checkpoints(first, second, nonces)
    saved = activate.capture(first, one, warm, TOKEN, OTHERS)
    # The bridge writes this file only when a press opens the gate.
    if (second / "search.txt").exists():
        raise ValueError("Unexpected gate search after the cold load")
    verify_search.digest((second / "search.bin").read_bytes())
    cold(saved, *activate.session(second, two, TOKEN, OTHERS))
    return CASES


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("first", type=Path)
    parser.add_argument("second", type=Path)
    parser.add_argument(
        "--nonces", nargs=2, required=True, help="Independent launch nonces"
    )
    args = parser.parse_args()
    try:
        count = verify(args.first, args.second, args.nonces)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(f"Verified {count} presses across two loads and a cold start")


if __name__ == "__main__":
    main()
