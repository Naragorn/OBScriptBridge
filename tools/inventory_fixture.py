"""Extract the original MOO keyhole opener or verify both inventory sweeps."""

import argparse
import hashlib
from pathlib import Path

import chain_fixture as chain
import compatibility as audit
import model_fixture
import pilot_fixture as pilot
import ref_fixture

CASES = 40
DIGEST = "0ef55132709d1591e4a4af0480f259ef91460a852bdf15c3d2863427da03b61d"


def check_digest(raw):
    if hashlib.sha256(raw).hexdigest() != DIGEST:
        raise ValueError("Unexpected inventory input digest")


def inventory_inputs(data):
    if hashlib.sha256(data).hexdigest() != pilot.ESP_SHA256:
        raise ValueError("Expected the pinned MOO 5.0.7 ESP")
    rows = (row for row in pilot.records(data) if row[1] == audit.OPEN)
    raw = ref_fixture.binding_inputs(audit.collect(rows, expected=1))
    check_digest(raw)
    return raw


def check(text, nonce, pid, quest, *, host):
    mode = "host" if host else "native"
    if host != (pid == "0"):
        raise ValueError("Unexpected inventory mode")
    prefix = int(quest) & 0xFF000000
    expected = [f"INVENTORY15 {nonce} {pid} {quest} {mode}"]
    for sweep in (1, 2):
        for slot in range(5):
            owner = prefix | (0xF80 + slot)
            for color in range(4):
                hole = prefix | (0xF60 + color)
                key = prefix | (0xF40 + color)
                result = f"{color + 1} stop198" if slot == color else "0 return0"
                expected.append(f"{sweep} {owner} {hole} {key} {result}")
    expected.append("PASS 40 32 8")
    if text != "\n".join(expected) + "\n":
        raise ValueError("Unexpected inventory trace")
    return CASES


def verify(root, nonce, *, host=False):
    if model_fixture.verify(root, nonce, host=host) != 8:
        raise ValueError("Incomplete model evidence")
    check_digest((root / "inventory.bin").read_bytes())
    header = (root / "quest.txt").read_text(encoding="ascii").partition("\n")[0]
    _, _, pid, quest, _, _ = header.split(" ")
    text = (root / "inventory.txt").read_bytes().decode("ascii")
    return check(text, nonce, pid, quest, host=host)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--esp", type=Path)
    mode.add_argument("--verify", type=Path)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--nonce")
    parser.add_argument("--host", action="store_true")
    args = parser.parse_args()
    try:
        if args.esp:
            if not args.out or args.nonce is not None or args.host:
                parser.error("Use --esp FILE --out DIR for extraction")
            raw = inventory_inputs(args.esp.read_bytes())
            chain.write_private(args.out, {"inventory.bin": raw})
            print("inventory.bin", len(raw), DIGEST)
        else:
            if not args.nonce or args.out:
                parser.error("Use --verify DIR --nonce NONCE [--host] for verification")
            count = verify(args.verify, args.nonce, host=args.host)
            source = "Host" if args.host else "DataLoaded"
            print(f"{source} verified {count} inventory probes")
    except (OSError, ValueError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
