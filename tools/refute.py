"""Independently check the two MOO pilot functions and every nested call.

Run with a directory containing private pair.bin, cases.bin, nonce.txt and
result.txt. Default mode expects OBSE64 DataLoaded. Use --host for host-only
output. --emit-expanded creates a fresh cases.bin instead of checking a run.
An internally consistent trace cannot attest process identity by itself.
Keep the launcher's fresh nonce and independent game/loader logs as evidence.
"""

import argparse
import hashlib
import itertools
import random
import re
import struct
from pathlib import Path

# SHA-256 of MOO1 metadata + both original SCDA payloads from MOO 5.0.7.
PAIR_SHA256 = "b7f0c9f9537496f368e1d77476a8c71990b681d1ab968ed71df1e2c87b901167"
BASE_SHA256 = "fec9d77495b7fa8d093a5461dedcbf21dea3a2dfdc6f02d4b3a9ec2618ec2147"
# Original xOBSE run 20261220-144207-slot1. See EVIDENCE.md for the encoding.
EXPANDED_SHA256 = "77441444ab4c38eb617358e2d2ed28faa767859d7019500ac153a1cb4c1d22f2"
CLASSIC_RETURNS_SHA256 = (
    "07ded9450bf85c73d91cc706029c195480f60e5c87ce66da9c36a14112c61546"
)
ROW = struct.Struct("<ii6I")
MAX_ROWS = 100000
DIRECTIONS = (0, 1, 2, 4, 8)


def predict(x, y, direction, side, grid, events):
    """Model occupied cells as a set. Outside points never belong to it."""
    occupied = {
        divmod(index, side)
        for layer in (grid, events)
        for index in range(side * side)
        if (layer >> index) & 1
    }
    if direction == 0:
        return int((x, y) not in occupied), 0, 0, 0, 0, 0
    probes = (
        ((x - 1, y), (x + 1, y)) if direction in (1, 4) else ((x, y - 1), (x, y + 1))
    )
    first_block = next((i for i, p in enumerate(probes) if p in occupied), None)
    return (
        int(first_block is None),
        1 if first_block == 0 else 2,
        *probes[0],
        *(probes[1] if first_block != 0 else (0, 0)),
    )


def expanded_inputs():
    # The four cardinal neighbors can independently be clear, terrain, event or both.
    masks = sorted({n & 170 for n in range(256)})
    for direction, grid, event in itertools.product(DIRECTIONS[1:], masks, masks):
        yield 1, 1, direction, 3, grid, event
    # Exercise every cell and its outside perimeter. Complementary maps
    # isolate layer handling from apparent coverage in the fully occupied case.
    rng = random.Random(0x151BF49)
    for n in range(1, 6):
        full = (1 << (n * n)) - 1
        for x, y in itertools.product(range(-1, n + 1), repeat=2):
            a, b = rng.getrandbits(n * n), rng.getrandbits(n * n)
            for direction in DIRECTIONS:
                for grid, event in (
                    (a, b),
                    (b, a),
                    (full ^ a, 0),
                    (0, full ^ a),
                    (full, full),
                    (0, 0),
                ):
                    yield x, y, direction, n, grid, event


def expanded():
    rows = list(dict.fromkeys(expanded_inputs()))
    return struct.pack("<4sI", b"MOC1", len(rows)) + b"".join(
        ROW.pack(*row, *predict(*row)[:2]) for row in rows
    )


def read_cases(data):
    if len(data) < 8 or data[:4] != b"MOC1":
        raise ValueError("Invalid case header")
    (count,) = struct.unpack_from("<I", data, 4)
    if not 1 <= count <= MAX_ROWS or len(data) != 8 + ROW.size * count:
        raise ValueError("Invalid case count or size")
    for i, (*row, result, depth) in enumerate(ROW.iter_unpack(data[8:])):
        x, y, direction, side, grid, event = row
        if not (
            1 <= side <= 5 and direction in DIRECTIONS and max(abs(x), abs(y)) <= 1000
        ):
            raise ValueError(f"Case {i} outside pilot domain")
        if (grid | event) >> (side * side):
            raise ValueError(f"Case {i} mask exceeds board")
        if predict(*row)[:2] != (result, depth):
            raise ValueError(f"Case {i} has a wrong embedded prediction")
        yield tuple(row)


def check_header(header, nonce, case_digest, host):
    parts = header.split(" ")
    if len(parts) != 7 or parts[0] != "OBSB1" or parts[1] != nonce:
        raise ValueError("Invalid or stale trace header")
    if parts[5:] != [PAIR_SHA256, case_digest]:
        raise ValueError("Trace input hashes disagree")
    pid, runtime, message = parts[2:5]
    if not re.fullmatch(r"0|[1-9][0-9]{0,9}", pid) or int(pid) > 0xFFFFFFFF:
        raise ValueError("Invalid process ID")
    if not re.fullmatch(r"[a-fA-F0-9]{1,8}", runtime):
        raise ValueError("Invalid runtime")
    if host:
        if (int(pid), int(runtime, 16), message) != (0, 0, "0"):
            raise ValueError("Expected host trace")
    elif not int(pid) or int(runtime, 16) != 0x12000690 or message != "2":
        raise ValueError("Expected Remastered 1.512.105 OBSE64 DataLoaded trace")

    return pid


def check_log(path, pid):
    stages = [
        "Load",
        "verified OblivionRemastered-Win64-Shipping.exe 1.512.105",
        "registered",
        "OBSE DataLoaded",
        "suite completed",
    ]
    lines = path.read_text(encoding="ascii").splitlines()
    threads = []
    for line, stage in zip(lines, stages, strict=True):
        process_id, thread_id, actual = line.split(" ", 2)
        if (
            process_id != pid
            or actual != stage
            or not re.fullmatch(r"[1-9][0-9]{0,9}", thread_id)
        ):
            raise ValueError(f"Expected {stage!r} in plugin process {pid}")
        threads.append(thread_id)
    if len(set(threads[:3])) != 1 or threads[3] != threads[4]:
        raise ValueError("Inconsistent plugin thread IDs")


def verify(
    root,
    *,
    host=False,
    require_base=False,
    require_expanded=False,
    expected_nonce=None,
    plugin_log=False,
):
    if hashlib.sha256((root / "pair.bin").read_bytes()).hexdigest() != PAIR_SHA256:
        raise ValueError("Expected MOO 5.0.7 original pilot pair")
    nonce = (root / "nonce.txt").read_text(encoding="ascii").removesuffix("\n")
    if not re.fullmatch("[0-9a-f]{32}", nonce):
        raise ValueError("Invalid nonce")
    if expected_nonce is not None and expected_nonce != nonce:
        raise ValueError("Nonce does not match the launcher's expected value")
    data = (root / "cases.bin").read_bytes()
    case_digest = hashlib.sha256(data).hexdigest()
    if require_base and case_digest != BASE_SHA256:
        raise ValueError("Expected the complete base case set")
    if require_expanded and data != expanded():
        raise ValueError("Expected the complete expanded case set")
    if require_expanded and case_digest != EXPANDED_SHA256:
        raise ValueError("Inputs differ from the classic reference run")
    returns = bytearray()
    with (root / "result.txt").open(encoding="ascii") as proof:
        pid = check_header(
            proof.readline().removesuffix("\n"),
            nonce,
            case_digest,
            host,
        )
        if plugin_log:
            if host:
                raise ValueError("A host trace cannot establish plugin execution")
            check_log(root / "bridge.log", pid)
        count = 0
        for i, row in enumerate(read_cases(data)):
            expected = " ".join(map(str, (i, *predict(*row))))
            actual = proof.readline().removesuffix("\n")
            if actual != expected:
                raise ValueError(f"Case {i} returned {actual!r}, expected {expected!r}")
            if require_expanded:
                returns.append(int(actual.split(" ", 2)[1]))
            count += 1
        if proof.readline().removesuffix("\n") != f"PASS {count}" or proof.read(1):
            raise ValueError("Missing or invalid trailer or surplus rows")
    if (
        require_expanded
        and hashlib.sha256(returns).hexdigest() != CLASSIC_RETURNS_SHA256
    ):
        raise ValueError("Results differ from the classic reference run")
    return count


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    source = parser.add_mutually_exclusive_group()
    source.add_argument(
        "--plugin-log",
        action="store_true",
        help="Cross-check the plugin lifecycle in bridge.log",
    )
    source.add_argument("--host", action="store_true", help="Require host-only output")
    parser.add_argument("--nonce", help="Require the independent launch nonce")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--base", action="store_true", help="Require the exact base suite"
    )
    mode.add_argument(
        "--expanded", action="store_true", help="Require the exact expanded suite"
    )
    mode.add_argument(
        "--emit-expanded",
        action="store_true",
        help="Create cases.bin without overwriting existing files",
    )
    args = parser.parse_args()
    try:
        if args.emit_expanded:
            data = expanded()
            args.directory.mkdir(mode=0o700, parents=True, exist_ok=True)
            with (args.directory / "cases.bin").open("xb") as file:
                file.write(data)
            print(
                "Generated",
                sum(1 for _ in read_cases(data)),
                "cases",
                hashlib.sha256(data).hexdigest(),
            )
            return
        count = verify(
            args.directory,
            host=args.host,
            plugin_log=args.plugin_log,
            require_base=args.base,
            require_expanded=args.expanded,
            expected_nonce=args.nonce,
        )
        print(
            "Host" if args.host else "DataLoaded",
            "trace matches",
            count,
            "predictions and call traces",
        )
    except (OSError, ValueError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
