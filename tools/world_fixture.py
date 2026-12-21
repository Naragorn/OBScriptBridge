"""Build a private static scene above Olav's inn from a verified ROOM6 game run."""

import argparse
import hashlib
import math
import struct
import uuid
from pathlib import Path
from typing import NamedTuple

import pilot_fixture as pilot
import quest_fixture
import verify_rooms
from quest_fixture import field

CELL = 0x302F4
ORIGIN = (1024, 1024, 2048)
CELL_DIGEST = "c6c09bcc39de12dc05f3a9517e453f755dd7619f587422634e7fa84e16305c46"
SCENE = uuid.UUID("27ebead3-9867-4ecb-8263-18c3b1b2f8bc")
FIRST = 0x01000ED5
FLOOR, WALL, EXIT, CORNER = 0x28E57, 0x28D17, 0x2D5D6, 0x2D3B0
HALL, TEE, CAP, LIGHT = 0x2E4ED, 0x2D4D5, 0x1C088, 0x1C615
PITCH = 512
# Rotation is clockwise in degrees. Corner origins are inset by 64 units.
ROOM = {
    240: (FLOOR, 0, 0, 0),
    96: (WALL, 0, 0, 0),
    192: (WALL, 90, 0, 0),
    144: (WALL, 180, 0, 0),
    48: (WALL, 270, 0, 0),
    64: (CORNER, 0, 0, -64),
    128: (CORNER, 90, -64, 0),
    16: (CORNER, 180, 0, 64),
    32: (CORNER, 270, 64, 0),
    196: (EXIT, 90, 0, 0),
}
PASSAGE = {
    5: (HALL, 0),
    10: (HALL, 90),
    14: (TEE, 0),
    13: (TEE, 90),
    1: (HALL, 0),
    4: (HALL, 0),
    2: (HALL, 90),
}
ENDS = {1: (0, 0, -256), 2: (90, -256, 0), 4: (180, 0, 256)}


class Part(NamedTuple):
    base: int
    x: int
    y: int
    z: int
    yaw: int


def tile_parts(x, y, tile):
    if tile & 2048:
        base, yaw, dx, dy = ROOM[tile ^ 2048]
        yield Part(base, x + dx, y + dy, 0, yaw)
        if base == FLOOR:
            yield Part(LIGHT, x, y, 205, 0)
        return
    base, yaw = PASSAGE[tile]
    yield Part(base, x, y, 0, yaw)
    if tile in ENDS:
        angle, dx, dy = ENDS[tile]
        yield Part(CAP, x + dx, y + dy, 0, angle)
    yield Part(LIGHT, x, y, 160, 0)


def plan(trace):
    # Recheck the exact bytes being mapped, including the 15-case contract.
    _, nonce, pid, quest, _ = trace.split("\n", 1)[0].split()
    verify_rooms.check(trace, nonce, int(pid), int(quest))
    lines = trace.splitlines()
    case = next(i for i, s in enumerate(lines) if s.startswith("case seed1871 "))
    parts = []
    for row in lines[case + 2].split()[1:]:
        x, y, tile, level, _event = map(int, row.split(","))
        if level:
            raise ValueError("This kit requires a flat level")
        parts.extend(tile_parts((x - 5) * PITCH, (y - 22) * PITCH, tile))
    return parts


def group(label, kind, body):
    return pilot.RECORD.pack(b"GRUP", 20 + len(body), label, kind, 0) + body


def reference(form, part, flags=0):
    x, y, z = ORIGIN
    data = struct.pack(
        "<6f", part.x + x, part.y + y, part.z + z, 0, 0, math.radians(part.yaw)
    )
    body = field(b"NAME", struct.pack("<I", part.base))
    if part.base != 0x34:
        # Stable, unique IDs let a fresh run reproduce the staged ESP.
        guid = uuid.uuid5(SCENE, f"OBScriptBridge.esp/{form:08X}").bytes_le
        body += field(b"XAAG", guid) + field(
            b"XACN", b"L_BrumaOlavsTapAndTack".ljust(128, b"\0")
        )
    body += field(b"DATA", data)
    return pilot.RECORD.pack(b"REFR", len(body), flags, form, 0) + body


def read_cell(altar):
    # Reuse the final cell metadata verbatim in the local test overlay.
    with altar.open("rb") as file:
        file.seek(0x102FAB1)
        cell = file.read(147)
    if hashlib.sha256(cell).hexdigest() != CELL_DIGEST:
        raise ValueError("Missing or modified AltarESPMain.esp CELL")
    return cell


def encode(parts, cell, *, persistent=False, extras=(), pathgrid=b""):
    host = bytearray(quest_fixture.encode(1465, 1694, rooms=True))
    marker = reference(FIRST, Part(0x34, 0, 0, 48, 0), 0x400)
    flags = 0x400 if persistent else 0
    objects = b"".join(
        reference(i, part, flags) for i, part in enumerate(parts, FIRST + 1)
    )
    kept = marker + objects + b"".join(extras) if persistent else marker
    children = group(CELL, 8, kept)
    if pathgrid or not persistent:
        children += group(CELL, 9, pathgrid + (b"" if persistent else objects))
    refs = group(CELL, 6, children)
    sub = group((CELL // 10) % 10, 3, cell + refs)
    block = group(CELL % 10, 2, sub)
    # A PGRD override needs the temporary group, but no new local ID.
    count = 11 + int(bool(pathgrid) or not persistent) + int(bool(pathgrid))
    struct.pack_into(
        "<II",
        host,
        30,
        count + len(parts) + len(extras),
        FIRST + 1 + len(parts) + len(extras) - 0x01000000,
    )
    return bytes(host) + group(int.from_bytes(b"CELL", "little"), 0, block)


def generate(root, nonce, altar):
    verify_rooms.verify(root, nonce)
    return encode(
        plan((root / "rooms.txt").read_bytes().decode("ascii")), read_cell(altar)
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--nonce", required=True)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--altar", required=True, type=Path)
    args = parser.parse_args()
    try:
        payload = generate(args.directory, args.nonce, args.altar)
        path = quest_fixture.write_private(args.out, payload)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(path.name, len(payload), hashlib.sha256(payload).hexdigest())


if __name__ == "__main__":
    main()
