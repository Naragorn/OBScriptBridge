"""Extract the pinned gate search and verify the full player trial and ACTI trace."""

import argparse
import hashlib
from pathlib import Path

import compatibility
import pilot_fixture as pilot
import ref_fixture
import verify_play

CASES = 1
SEARCH = compatibility.GET_GATE
DIGEST = "5a3c3110ced17083e71149841a83bc494fc68d2109f6b010fda13e5b49b50ed1"


def digest(data):
    if hashlib.sha256(data).hexdigest() != DIGEST:
        raise ValueError("Unexpected search script")


def extract(data):
    if hashlib.sha256(data).hexdigest() != pilot.ESP_SHA256:
        raise ValueError("Unexpected MOO ESP")
    rows = (row for row in pilot.records(data) if row[1] == SEARCH)
    raw = ref_fixture.binding_inputs(compatibility.collect(rows, expected=1))
    digest(raw)
    return raw


def check(line, quest):
    prefix = int(quest) & 0xFF000000
    button, gate = prefix | 0xF32, prefix | 0xF31
    values = list(map(int, line.split(" ")))
    if (
        # Require a nonmatching first candidate to prove GetNextRef ran.
        len(values) < 6
        or len(values) % 2
        or values[:2] != [button, 0x228B7]
        or values[-2:] != [gate, 0x1E7A5]
    ):
        raise ValueError("Wrong switch or successful gate")
    seen = set()
    for ref, base in zip(values[2::2], values[3::2], strict=True):
        if not 0 < ref <= 0xFFFFFFFF or not 0 < base <= 0xFFFFFFFF or ref in seen:
            raise ValueError("Bad enumerated form")
        if (ref == gate) != (base == 0x1E7A5) or (ref == button and base != 0x228B7):
            raise ValueError("Skipped gate or mismatched base")
        seen.add(ref)
    return len(seen)


def evidence(root, nonce, host):
    digest((root / "search.bin").read_bytes())
    header = (root / "quest.txt").read_text("ascii").splitlines()[0]
    _, _, pid, quest, _, _ = header.split()
    if host:
        thread = "0"
    else:
        _, _, _, thread, _ = verify_play.player.session(root, nonce)
    text = (root / "search.txt").read_bytes().decode("ascii")
    prefix = f"SEARCH18 {nonce} {pid} {thread} {quest}\n"
    if not text.startswith(prefix) or not text.endswith("\n") or text.count("\n") != 2:
        raise ValueError("Invalid search evidence")
    n = check(text[len(prefix) : -1], quest)
    if host and n != 2:
        raise ValueError("Bad host enumeration")
    return CASES


def verify_host(root, nonce):
    if verify_play.verify_host(root, nonce) != 3:
        raise ValueError("Incomplete host trial")
    return evidence(root, nonce, True)


def verify(root, nonce):
    if verify_play.verify(root, nonce) != 3:
        raise ValueError("Incomplete player trial")
    return evidence(root, nonce, False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--esp", type=Path)
    action.add_argument("--nonce")
    parser.add_argument("--host", action="store_true")
    args = parser.parse_args()
    if args.esp:
        data = extract(args.esp.read_bytes())
        with (args.directory / "search.bin").open("xb") as out:
            out.write(data)
        return
    (verify_host if args.host else verify)(args.directory, args.nonce)
    print("Verified original gate search and opening trial")


if __name__ == "__main__":
    main()
