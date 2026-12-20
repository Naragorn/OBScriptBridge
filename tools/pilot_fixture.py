"""Generate private Phase 1 inputs from a local MOO 5.0.7 ESP.

Run once before the probe. Keep the output directory outside the repository.
pair.bin contains original mod bytecode and must remain local.
cases.bin contains generated inputs and predictions derived from script semantics.
These predictions are not observations from either game.
"""

import argparse
import hashlib
import itertools
import struct
import zlib
from pathlib import Path

ESP_SHA256 = "705bff0d1c2405bb25a2b22201741ce6412ff97d9c452a5fa71dd82e14d98297"
QUEST = 0x01000ED3
QUEST_SCRIPT = 0x01000ED4
SIDES = 0x0151BF49
TILE = 0x0151BF4A
RECORD = struct.Struct("<4s4I")
FIELD = struct.Struct("<4sH")


def records(data):
    """Read TES4 record headers. Group lengths include their own header."""
    cursor = 0
    while cursor < len(data):
        if len(data) - cursor < RECORD.size:
            raise ValueError("Incomplete record header")
        tag, length, flags, form, _ = RECORD.unpack_from(data, cursor)
        begin = cursor + RECORD.size
        cursor = (cursor if tag == b"GRUP" else begin) + length
        if not begin <= cursor <= len(data):
            raise ValueError("Invalid record size")
        if tag == b"GRUP":
            yield from records(data[begin:cursor])
        elif tag in (b"SCPT", b"QUST"):
            body = data[begin:cursor]
            if flags & 0x40000:
                decoded = zlib.decompress(body[4:])
                if len(decoded) != int.from_bytes(body[:4], "little"):
                    raise ValueError("Wrong expanded record size")
                body = decoded
            yield tag.decode("ascii"), form, body


def fields(body):
    cursor = 0
    while cursor < len(body):
        if cursor + FIELD.size > len(body):
            raise ValueError("Incomplete field header")
        key, size = FIELD.unpack_from(body, cursor)
        cursor += FIELD.size
        if key == b"XXXX":
            # The quest script has an 85,327-byte source field.
            if size != 4 or cursor + 4 + FIELD.size > len(body):
                raise ValueError("Invalid extended field")
            size, key, _ = struct.unpack_from("<I4sH", body, cursor)
            cursor += 4 + FIELD.size
        if cursor + size > len(body):
            raise ValueError("Incomplete field payload")
        yield key, body[cursor : cursor + size]
        cursor += size


def single(parts, tag):
    matches = [data for key, data in parts if key == tag]
    if len(matches) != 1:
        raise ValueError(f"Expected one {tag!r}, found {len(matches)}")
    return matches[0]


def grid_slots(parts):
    slots = {}
    slot = None
    for key, data in parts:
        if key == b"SLSD":
            (slot,) = struct.unpack_from("<I", data)
        elif key == b"SCVR":
            name = data.rstrip(b"\0").lower()
            if name in (b"dungeonmap", b"dungeonmapevent"):
                if not slot or name in slots:
                    raise ValueError("Ambiguous quest array slot")
                slots[name] = slot
            slot = None
    if len(set(slots.values())) != 2:
        raise ValueError("Missing or repeated quest array slot")
    return slots[b"dungeonmap"], slots[b"dungeonmapevent"]


def section(parts, form, target):
    code = single(parts, b"SCDA")
    _, refs, size, locals_count, kind = struct.unpack("<5I", single(parts, b"SCHR"))
    if refs != 1 or size != len(code) or not code or kind:
        raise ValueError(f"Unexpected function header in {form:08X}")
    if single(parts, b"SCRO") != struct.pack("<I", target):
        raise ValueError(f"Unexpected target in {form:08X}")
    return struct.pack("<4I", form, target, locals_count, size) + code


def encode_pair(rows):
    """MOO1, three u32s, then two four-u32 headers followed by raw SCDA each."""
    selected = {}
    for kind, form, body in rows:
        if form not in (QUEST, QUEST_SCRIPT, SIDES, TILE):
            continue
        if form in selected or kind != ("QUST" if form == QUEST else "SCPT"):
            raise ValueError(f"Ambiguous record {form:08X}")
        selected[form] = list(fields(body))
    if len(selected) != 4:
        raise ValueError("Missing pilot record")
    if single(selected[QUEST], b"SCRI") != struct.pack("<I", QUEST_SCRIPT):
        raise ValueError("Unexpected quest script")
    return (
        struct.pack("<4s3I", b"MOO1", QUEST, *grid_slots(selected[QUEST_SCRIPT]))
        + section(selected[SIDES], SIDES, TILE)
        + section(selected[TILE], TILE, QUEST)
    )


def extract(data):
    if hashlib.sha256(data).hexdigest() != ESP_SHA256:
        raise ValueError("Expected the pinned MOO 5.0.7 ESP")
    return encode_pair(records(data))


def expected(x, y, direction, size, grid, events):
    """Predict return value and nested calls independently of the bytecode reader."""

    def blocked(i, j):
        return (
            0 <= i < size and 0 <= j < size and (grid | events) & (1 << (i * size + j))
        )

    if direction == 0:
        return int(not blocked(x, y)), 0
    dx, dy = (1, 0) if direction in (1, 4) else (0, 1)
    if blocked(x - dx, y - dy):
        return 0, 1
    return int(not blocked(x + dx, y + dy)), 2


def inputs():
    # Direct calls at every tile of a 5x5 map, with asymmetric occupancy.
    for x, y in itertools.product(range(5), repeat=2):
        yield x, y, 0, 5, 0x1412014, 0x0028048
    for size in range(1, 6):
        full = (1 << (size * size)) - 1
        mid = size // 2
        for x, y in ((-1, mid), (size, mid), (mid, -1), (mid, size), (mid, mid)):
            yield x, y, 0, size, full, full
        for direction in (1, 2, 4, 8):
            # Corners distinguish a skipped second call from an out-of-range first.
            for x, y in sorted({(0, 0), (size - 1, size - 1)}):
                yield x, y, direction, size, full, full
            yield mid, mid, direction, size, 0, 0

    # Every combination of terrain and event occupancy on both adjacent tiles.
    for direction in (1, 2, 4, 8):
        for first, second in ((2, 128), (8, 32)):
            masks = (0, first, second, first | second)
            for grid, events in itertools.product(masks, repeat=2):
                if grid or events:
                    yield 1, 1, direction, 3, grid, events


def cases():
    """MOC1 and u32 count. Coordinates are signed, the other six words unsigned."""
    rows = list(inputs())
    return struct.pack("<4sI", b"MOC1", len(rows)) + b"".join(
        struct.pack("<ii6I", *row, *expected(*row)) for row in rows
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--esp", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    pair = extract(args.esp.read_bytes())
    vectors = cases()
    args.out.mkdir(mode=0o700, parents=True, exist_ok=True)
    for name, payload in (("pair.bin", pair), ("cases.bin", vectors)):
        (args.out / name).write_bytes(payload)
        print(name, len(payload), hashlib.sha256(payload).hexdigest())


if __name__ == "__main__":
    main()
