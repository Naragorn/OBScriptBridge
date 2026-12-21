"""Verify the original opening function's six player effects in the private trial."""

import argparse
import math
from pathlib import Path

import inventory_fixture
import verify_player_inventory as player
from verify_gates import State

CASES = 6
# Index of requested key, quantities before and after, supply latches.
EMPTY, SILVER, BOTH = (0, 0), (0, 1), (1, 1)
TRIAL = (
    (2, EMPTY, EMPTY, EMPTY),
    (0, SILVER, SILVER, SILVER),
    (0, BOTH, SILVER, BOTH),
    (0, SILVER, SILVER, BOTH),
    (1, SILVER, EMPTY, BOTH),
    (1, EMPTY, EMPTY, BOTH),
)


def expected(quest):
    for i, (color, before, after, _) in enumerate(TRIAL):
        name = ("gold", "silver", "iron")[color]
        key = (int(quest) & 0xFF000000) | (0xF40 + color)
        if before == after:
            article = "an" if color == 2 else "a"
            result = f"message You need {article} {name.title()} Key to open this lock."
        else:
            result = "remove 1 stop227"
        counts = " ".join(map(str, (*before, 0, *after, 0)))
        yield f"{4 + 3 * i} effect {name} {quest} 20 {key} {counts} {result}"


def verify_host(root, nonce):
    if inventory_fixture.verify(root, nonce, host=True) != 40:
        raise ValueError("Incomplete host inventory evidence")
    header = (root / "quest.txt").read_text(encoding="ascii").partition("\n")[0]
    _, _, pid, quest, _, _ = header.split(" ")
    lines = [f"EFFECT16 {nonce} 0 {quest} host", *expected(quest), "PASS 6 4 2", ""]
    if pid != "0" or (root / "effects.txt").read_bytes() != "\n".join(lines).encode(
        "ascii"
    ):
        raise ValueError("Unexpected host effects")
    return CASES


def check(text, nonce, pid, tid, quest):
    prefix = f"{nonce} {pid} {tid} "
    rows = text.split("\n")
    head = ("armed", "ready", f"1 build {player.SEED} 91", "2 inspect 91")
    if (
        len(rows) != 24
        or rows[:4] != [prefix + h for h in head]
        or rows[-2:] != [prefix + "21 stop", ""]
    ):
        raise ValueError("Unexpected effect trial controls")
    last = 0
    for i, (effect, (_, before, after, supply)) in enumerate(
        zip(expected(quest), TRIAL, strict=True)
    ):
        step = 4 + 3 * i
        first = player.sample(rows[step], prefix, step - 1, last)
        second = player.sample(rows[step + 2], prefix, step + 1, first.tick)
        last = second.tick
        if rows[step + 1] != prefix + effect:
            raise ValueError(f"Incorrect key, message or consumption at step {step}")
        for sample, pair in ((first, before), (second, after)):
            if sample.state != State(*pair, *([0] * 10), *supply):
                raise ValueError(f"Inventory or gate state mismatch at step {step}")
        if i in (1, 2):
            x = 1536 if i == 1 else 1024
            if (
                math.hypot(first.x - x, first.y - 512) > 160
                or not 2040 <= first.z <= 2100
            ):
                raise ValueError("Key acquisition outside the supply approach")
    return CASES


def verify(root, nonce):
    if (root / "effects16.txt").read_bytes() != (nonce + "\n").encode("ascii"):
        raise ValueError("Missing or stale effect authorization")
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
            print("Host verified 6 effects and 40 inventory probes")
            return
        verify(args.directory, args.nonce)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print("Verified 4 native message requests and 2 single-key removals")


if __name__ == "__main__":
    main()
