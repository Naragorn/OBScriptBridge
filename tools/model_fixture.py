"""Extract the original MOO key selector or verify the eight model probes."""

import argparse
import hashlib
from pathlib import Path

import chain_fixture as chain
import compatibility as audit
import pilot_fixture as pilot
import ref_fixture
from model_overlay import EXPECTED as SELECTION
from model_overlay import PATHS

DIGEST = "2a9c1e2f64b16ce2ae1a985b72926de6d4d314c582c80323934b5e836458a3df"


def check_digest(raw):
    if hashlib.sha256(raw).hexdigest() != DIGEST:
        raise ValueError("Unexpected model input digest")


def model_inputs(data):
    if hashlib.sha256(data).hexdigest() != pilot.ESP_SHA256:
        raise ValueError("Expected the pinned MOO 5.0.7 ESP")
    rows = (row for row in pilot.records(data) if row[1] == audit.GET_KEY)
    raw = ref_fixture.binding_inputs(audit.collect(rows, expected=1))
    check_digest(raw)
    return raw


def check(text, nonce, pid, quest, paths, *, host):
    mode = "host" if host else "native"
    if host != (pid == "0"):
        raise ValueError("Unexpected probe mode")
    prefix = int(quest) & 0xFF000000
    expected = [f"MODEL14 {nonce} {pid} {quest} {mode}"]
    comparisons = 0
    for i, (path, key) in enumerate(zip(paths, SELECTION, strict=True)):
        ref = prefix | (0xF60 + i)
        base = prefix | (0xF70 + i)
        result = prefix | (0xF40 + key)
        count = min(key + 1, 3)
        comparisons += count
        expected.append(f"{ref} {base} {result} {count} {path.hex()}")
    expected.append(f"PASS {len(SELECTION)} {comparisons}")
    if text != "\n".join(expected) + "\n":
        raise ValueError("Unexpected model probe trace")
    return len(SELECTION)


def verify(root, nonce, *, host=False):
    if ref_fixture.verify(root, nonce, host=host) != sum(audit.REF_PROBES.values()):
        raise ValueError("Incomplete Ref evidence")
    check_digest((root / "model.bin").read_bytes())
    header = (root / "quest.txt").read_text(encoding="ascii").partition("\n")[0]
    _, _, pid, quest, _, _ = header.split(" ")
    text = (root / "model.txt").read_bytes().decode("ascii")
    return check(text, nonce, pid, quest, PATHS, host=host)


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
            raw = model_inputs(args.esp.read_bytes())
            chain.write_private(args.out, {"model.bin": raw})
            print("model.bin", len(raw), DIGEST)
        else:
            if not args.nonce or args.out:
                parser.error("Use --verify DIR --nonce NONCE [--host] for verification")
            count = verify(args.verify, args.nonce, host=args.host)
            source = "Host" if args.host else "DataLoaded"
            print(f"{source} verified {count} model probes")
    except (OSError, ValueError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
