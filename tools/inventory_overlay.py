"""Extend the inert model probe with four keyed containers and one empty control.

Private DataLoaded tests only. Never load a save or enter the cell.
"""

import argparse
import hashlib
import struct
from pathlib import Path

import model_overlay
import pilot_fixture as pilot
import quest_fixture
import world_fixture as world
from quest_fixture import field, record

# AltarESPMain.esp TreasureStump2. Only the stock art is needed.
TEMPLATE = (
    0x35CB24,
    123,
    bytes.fromhex("370895b93f8c67085f347574d440f133491939f4567b6cc55df2af67715c6d41"),
)


def stock_art(altar):
    offset, size, digest = TEMPLATE
    with altar.open("rb") as source:
        source.seek(offset)
        header = source.read(20)
        body = source.read(size)
    if (
        len(header) != 20
        or pilot.RECORD.unpack(header)[:4] != (b"CONT", size, 0, 0x78915)
        or hashlib.sha256(body).digest() != digest
    ):
        raise ValueError("Missing or modified stock CONT")
    fields = list(pilot.fields(body))
    return b"".join(field(k, pilot.single(fields, k)) for k in (b"MODL", b"MODB"))


def container(index, art):
    name = f"OBScriptBridgeInventory{index}\0".encode("ascii")
    body = field(b"EDID", name) + field(b"FULL", name) + art
    if index < 4:
        body += field(b"CNTO", struct.pack("<Ii", 0x01000F40 + index, index + 1))
    return record(b"CONT", 0x01000F90 + index, body + field(b"DATA", bytes(5)))


def owner(index):
    pose = struct.pack("<6f", index * 1024, -9216, -8192, 0, 0, 0)
    body = field(b"NAME", struct.pack("<I", 0x01000F90 + index)) + field(b"DATA", pose)
    return pilot.RECORD.pack(b"REFR", len(body), 0x400, 0x01000F80 + index, 0) + body


def group_size(host, cursor, label, kind=0):
    if cursor + 20 > len(host):
        raise ValueError("Missing model group")
    tag, size, found, group, _ = pilot.RECORD.unpack_from(host, cursor)
    valid_size = 20 <= size <= len(host) - cursor
    if (tag, found, group) != (b"GRUP", label, kind) or not valid_size:
        raise ValueError("Unexpected model group")
    return size


def generate(altar, esp):
    host = bytearray(model_overlay.generate(altar, esp))
    art = stock_art(altar)
    bases = b"".join(container(i, art) for i in range(5))
    refs = b"".join(owner(i) for i in range(5))
    if len(host) < 38 or struct.unpack_from("<II", host, 30) != (33, 0xF78):
        raise ValueError("Unexpected model header")
    cursor = 20 + struct.unpack_from("<I", host, 4)[0]
    for tag in (b"SCPT", b"ACTI"):
        cursor += group_size(host, cursor, int.from_bytes(tag, "little"))
    insert = cursor
    for tag in (b"KEYM", b"QUST"):
        cursor += group_size(host, cursor, int.from_bytes(tag, "little"))

    # The persistent subgroup and all its ancestors end at EOF in this host.
    cell = world.CELL
    for kind, label in (
        (0, int.from_bytes(b"CELL", "little")),
        (2, cell % 10),
        (3, cell // 10 % 10),
        (6, cell),
        (8, cell),
    ):
        size = group_size(host, cursor, label, kind)
        if cursor + size != len(host):
            raise ValueError("Unexpected trailing model records")
        struct.pack_into("<I", host, cursor + 4, size + len(refs))
        cursor += 20
        if kind == 3:
            if cursor + 20 > len(host):
                raise ValueError("Missing host cell")
            tag, length, _, form, _ = pilot.RECORD.unpack_from(host, cursor)
            if (tag, form) != (b"CELL", cell):
                raise ValueError("Unexpected host cell")
            cursor += 20 + length
    host.extend(refs)
    host[insert:insert] = world.group(int.from_bytes(b"CONT", "little"), 0, bases)
    struct.pack_into("<II", host, 30, 44, 0xF95)
    return bytes(host)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("altar", "esp", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    try:
        payload = generate(args.altar, args.esp)
        path = quest_fixture.write_private(args.out, payload)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(path.name, len(payload), hashlib.sha256(payload).hexdigest())


if __name__ == "__main__":
    main()
