"""Build an inert DataLoaded-only model probe for a disposable copy.

Do not load a save or enter the cell. The persistent references have no
Unreal actor mappings and the overlay installs no model assets.
"""

import argparse
import hashlib
import struct
from pathlib import Path

import gate_fixture as gates
import keyhole_script as keyhole
import pilot_fixture as pilot
import quest_fixture
import world_fixture as world
from quest_fixture import field, record

COLORS = ("gold", "silver", "iron", "bronze")
PATHS = tuple(
    f"MOO\\Architecture\\Event\\Keyhole{color.title()}.nif".encode("ascii")
    for color in COLORS
) + (
    b"Test\\kEyHoLeGoLd.NiF",
    b"Test\\KeyholeSilver.nif.bak",
    b"Test\\KeyholeGoldX.nif",
    b"Test\\KeyholeIron.nif\\KeyholeSilver.nif",
)
EXPECTED = (0, 1, 2, 3, 0, 1, 3, 1)

# Paired ACTI (variant 01) and KEYM record locations in the pinned MOO ESP.
ACTIVATORS = (0x01515179, 0x01515178, 0x0151517A, 0x01514AA3)
OFFSETS = (
    (0x4F9280, 0x89D9FF),
    (0x4F91F4, 0x89DA9F),
    (0x4F9306, 0x89DB47),
    (0x4F9168, 0x89D957),
)


def original(data, offset, tag, form):
    start = offset + pilot.RECORD.size
    if start > len(data):
        raise ValueError("Missing MOO model record")
    kind, size, flags, found, _ = pilot.RECORD.unpack_from(data, offset)
    if (kind, flags, found) != (tag, 0, form) or start + size > len(data):
        raise ValueError("Unexpected MOO model record")
    return list(pilot.fields(data[start : start + size]))


def source_records(data, art):
    paths, keys = [], []
    for i, (color, offsets) in enumerate(zip(COLORS, OFFSETS, strict=True)):
        name = color.title().encode("ascii")
        base = original(data, offsets[0], b"ACTI", ACTIVATORS[i])
        model = pilot.single(base, b"MODL")
        if (
            model != PATHS[i] + b"\0"
            or pilot.single(base, b"EDID") != b"MOODungeonKeyhole" + name + b"01\0"
            or pilot.single(base, b"SCRI") != gates.u32(keyhole.ACTIVATE)
        ):
            raise ValueError("Unexpected MOO keyhole model or script")
        paths.append(model[:-1])
        key = original(data, offsets[1], b"KEYM", keyhole.KEY_IDS[color])
        if (
            pilot.single(key, b"EDID") != b"MOODungeonKey" + name + b"\0"
            or pilot.single(key, b"FULL") != name + b" Key\0"
        ):
            raise ValueError("Unexpected MOO key identity")
        body = (
            field(b"EDID", b"OBScriptBridgeKey" + name + b"\0")
            + field(b"FULL", pilot.single(key, b"FULL"))
            + field(b"MODL", pilot.single(art, b"MODL"))
            + field(b"MODB", pilot.single(key, b"MODB"))
            + field(b"ICON", pilot.single(art, b"ICON"))
            + field(b"DATA", pilot.single(key, b"DATA"))
        )
        keys.append(record(b"KEYM", 0x01000F40 + i, body))
    return (*paths, *PATHS[4:]), keys


def activator(index, path):
    name = f"OBScriptBridgeModel{index}".encode("ascii") + b"\0"
    body = field(b"EDID", name) + field(b"FULL", name) + field(b"MODL", path + b"\0")
    return record(b"ACTI", 0x01000F70 + index, body)


def receiver(index):
    # Omit XAAG and XACN. Only TES4 form and base identity are under test.
    pose = struct.pack("<6f", index * 1024, -8192, -8192, 0, 0, 0)
    body = field(b"NAME", gates.u32(0x01000F70 + index)) + field(b"DATA", pose)
    return pilot.RECORD.pack(b"REFR", len(body), 0x400, 0x01000F60 + index, 0) + body


def generate(altar, esp):
    data = esp.read_bytes()
    if hashlib.sha256(data).hexdigest() != pilot.ESP_SHA256:
        raise ValueError("Expected the pinned MOO 5.0.7 ESP")
    art = gates.template(altar.with_name("Oblivion.esm"), 2)
    paths, keys = source_records(data, art)
    bases = [activator(i, path) for i, path in enumerate(paths)]
    refs = [receiver(i) for i in range(len(bases))]
    host = bytearray(
        world.encode([], world.read_cell(altar), persistent=True, extras=refs)
    )
    # Keep the host quest's declaration-only script and insert the two new
    # groups between SCPT and QUST, in TES4 load order.
    start = 20 + struct.unpack_from("<I", host, 4)[0]
    end = start + struct.unpack_from("<I", host, start + 4)[0]
    if host[start + 8 : start + 12] != b"SCPT" or host[end + 8 : end + 12] != b"QUST":
        raise ValueError("Unexpected quest host groups")
    count = struct.unpack_from("<I", host, 30)[0] + 2 + len(bases) + len(keys)
    struct.pack_into("<II", host, 30, count, 0xF70 + len(bases))
    return (
        bytes(host[:end])
        + world.group(int.from_bytes(b"ACTI", "little"), 0, b"".join(bases))
        + world.group(int.from_bytes(b"KEYM", "little"), 0, b"".join(keys))
        + bytes(host[end:])
    )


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
