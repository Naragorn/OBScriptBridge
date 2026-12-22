"""Extract the original OnActivate pair and verify four activations of one switch."""

import argparse
import hashlib
from pathlib import Path

import compatibility
import pilot_fixture as pilot
import ref_fixture
import verify_play as play
import verify_search

CASES = 4
OPENINGS = 3
EVENT = compatibility.ACTIVATE
DIGEST = "f60dd94113f52cd46a60717383afc4d1fc7d0727de4810ce9e662155bbf0716b"
PATH = b"MOO\\Architecture\\Event\\KeyholeGold.nif"
BASE = 0x228B7
# Gold and silver before, gold and silver after, open before and after,
# PlayGroup calls and the one effect the original scripts requested.
TRIAL = (
    (play.EMPTY, play.EMPTY, 0, 0, 0, "message"),
    (play.SILVER, play.SILVER, 0, 0, 0, "message"),
    (play.BOTH, play.SILVER, 0, 1, 2, "remove"),
    (play.SILVER, play.SILVER, 1, 1, 0, "idle"),
)


def digest(data):
    if hashlib.sha256(data).hexdigest() != DIGEST:
        raise ValueError("Unexpected activation scripts")


def extract(data):
    if hashlib.sha256(data).hexdigest() != pilot.ESP_SHA256:
        raise ValueError("Unexpected MOO ESP")
    wanted = (compatibility.GET_KEY, EVENT)
    rows = (row for row in pilot.records(data) if row[1] in wanted)
    raw = ref_fixture.binding_inputs(compatibility.collect(rows, expected=2))
    digest(raw)
    return raw


def expected(quest, trial=TRIAL):
    prefix = int(quest) & 0xFF000000
    target = f"{quest} 20 {prefix | 0xF32} {prefix | 0xF31} {prefix | 0xF40}"
    for before, after, was, now, plays, effect in trial:
        counts = " ".join(map(str, (*before, *after, was, now, plays)))
        yield f"activate {target} {BASE} 1 {PATH.hex()} {counts} {effect}"


def verify_host(root, nonce):
    if verify_search.verify_host(root, nonce) != verify_search.CASES:
        raise ValueError("Incomplete host search evidence")
    digest((root / "activate.bin").read_bytes())
    header = (root / "quest.txt").read_text(encoding="ascii").partition("\n")[0]
    _, _, pid, quest, _, _ = header.split(" ")
    text = (root / "activate.txt").read_bytes().decode("ascii")
    head = "\n".join(
        [f"ACTIVATE19 {nonce} 0 {quest} host", *expected(quest), "search "]
    )
    tail = "\nPASS 4 2 1 1\n"
    if pid != "0" or not text.startswith(head) or not text.endswith(tail):
        raise ValueError("Unexpected host activation trial")
    if verify_search.check(text[len(head) : -len(tail)], quest) != 2:
        raise ValueError("Bad host enumeration from the event")
    return CASES


def outcomes(parts):
    initial, missing, wrong, opened, repeated = parts
    play.refusals(initial, missing, wrong)
    for part in (opened, repeated):
        if any(obs.reading.state != play.state(play.SILVER, play.BOTH) for obs in part):
            raise ValueError("Expected only one gold key consumed by the event")
    play.walk(repeated, closed=False)
    return CASES


def check(text, nonce, pid, tid, quest):
    return outcomes(
        play.segments(
            text, f"{nonce} {pid} {tid} ", quest, requests=list(expected(quest))
        )
    )


def session(root, nonce, token, others):
    """Read one live event session authorized by its own launch token."""
    if any((root / name).exists() for name in others) or (
        root / token
    ).read_bytes() != (nonce + "\n").encode("ascii"):
        raise ValueError("Require a separate launch with a fresh activation token")
    digest((root / "activate.bin").read_bytes())
    return play.player.session(root, nonce)


def capture(root, nonce, trial, token, others):
    """Check one live event capture that opened the gate."""
    result = trial(*session(root, nonce, token, others))
    if verify_search.evidence(root, nonce, False) != verify_search.CASES:
        raise ValueError("Incomplete gate search from the event")
    return result


def verify(root, nonce):
    return capture(
        root, nonce, check, "activate19.txt", ("effects16.txt", "play17.txt")
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--esp", type=Path)
    action.add_argument("--nonce")
    parser.add_argument("--host", action="store_true")
    args = parser.parse_args()
    try:
        if args.esp:
            data = extract(args.esp.read_bytes())
            with (args.directory / "activate.bin").open("xb") as out:
                out.write(data)
            return
        (verify_host if args.host else verify)(args.directory, args.nonce)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print("Verified 2 refusals, 1 opening and 1 repeat through the original event")


if __name__ == "__main__":
    main()
