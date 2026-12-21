"""Generate six private MOO reference probes or verify their run evidence."""

import argparse
import hashlib
import struct
from pathlib import Path

import chain_fixture as chain
import compatibility as audit
import pilot_fixture as pilot
import verify_quest

DIGEST = "c357c1d9a568d784e806570cf845afd17b10a58772fa07736e1babcf59a90d9c"


def binding_inputs(scripts):
    """Keep local declarations, the ordered mixed reference table and full SCDA."""
    data = bytearray(struct.pack("<I", len(scripts)))
    for form, script in sorted(scripts.items()):
        if script.error:
            raise ValueError(f"{form:08X}: {script.error}")
        data.extend(
            struct.pack("<3I", form, script.local_count, len(script.declarations))
        )
        for declaration in script.declarations:
            data.extend(struct.pack("<2I", *declaration))
        data.extend(struct.pack("<I", len(script.references)))
        for kind, index in script.references:
            data.extend(struct.pack("<2I", kind == b"SCRV", index))
        data.extend(struct.pack("<I", len(script.code)))
        data.extend(script.code)
    return bytes(data)


def ref_inputs(data):
    """Create the private six-function probe bundle from the original ESP."""
    if hashlib.sha256(data).hexdigest() != pilot.ESP_SHA256:
        raise ValueError("Expected the pinned MOO 5.0.7 ESP")
    probes = (row for row in pilot.records(data) if row[1] in audit.REF_PROBES)
    raw = binding_inputs(audit.collect(probes, expected=len(audit.REF_PROBES)))
    check_digest(raw)
    return raw


def check_digest(raw):
    if hashlib.sha256(raw).hexdigest() != DIGEST:
        raise ValueError("Unexpected Ref input digest")


def check(text, nonce, pid, quest):
    total = sum(audit.REF_PROBES.values())
    lines = [f"REF13 {nonce} {pid} {quest}"]
    lines.extend(f"{form} {count}" for form, count in sorted(audit.REF_PROBES.items()))
    lines.append(f"PASS {total}")
    if text != "\n".join(lines) + "\n":
        raise ValueError("Unexpected Ref probe trace")
    return total


def verify(root, nonce, *, host=False):
    verify_quest.verify(root, nonce, host=host)
    check_digest((root / "refs.bin").read_bytes())
    header = (root / "quest.txt").read_text(encoding="ascii").partition("\n")[0]
    _, _, pid, quest, _, _ = header.split(" ")
    text = (root / "refs.txt").read_bytes().decode("ascii")
    return check(text, nonce, pid, quest)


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
            raw = ref_inputs(args.esp.read_bytes())
            chain.write_private(args.out, {"refs.bin": raw})
            print("refs.bin", len(raw), DIGEST)
        else:
            if not args.nonce or args.out:
                parser.error("Use --verify DIR --nonce NONCE [--host] for verification")
            count = verify(args.verify, args.nonce, host=args.host)
            source = "Host" if args.host else "DataLoaded"
            print(
                f"{source} verified {count} calls to {len(audit.REF_PROBES)} Ref functions"
            )
    except (OSError, ValueError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
