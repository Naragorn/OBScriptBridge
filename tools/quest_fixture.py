"""Generate an inert TES4 quest host for an isolated, private Remastered test.

Emit only verified slot names, IDs and types. Use float locals for array
handles and short locals for chain parameters. The output contains no
original quest stages, script logic or compiler padding.
"""

import argparse
import hashlib
import struct
from pathlib import Path

import chain_fixture
import generator_fixture
import pilot_fixture as pilot
import rooms_slots


def field(tag, data):
    return pilot.FIELD.pack(tag, len(data)) + data


def record(tag, form, body):
    return pilot.RECORD.pack(tag, len(body), 0, form, 0) + body


def group(tag, form, body):
    child = record(tag, form, body)
    return struct.pack("<4sI4sII", b"GRUP", len(child) + 20, tag, 0, 0) + child


def schema(chain, generator, rooms):
    if rooms:
        return rooms_slots
    if generator:
        return generator_fixture
    return chain_fixture if chain else None


def encode(terrain, events, *, chain=False, generator=False, rooms=False):
    if (terrain, events) != (1465, 1694):
        raise ValueError("Unexpected MOO array slot IDs")
    # Two top-level groups and one record in each. The sole master is index 0.
    header = (
        field(b"HEDR", struct.pack("<fII", 1.0, 4, 0xED5))
        + field(b"CNAM", b"OBScriptBridge\0")
        + field(b"MAST", b"Oblivion.esm\0")
        + field(b"DATA", bytes(8))
    )
    # A declarations-only script consists of the script-name opcode, no blocks.
    scda = struct.pack("<HH", 0x1D, 0)
    slots = ((terrain, b"dungeonmap", 0), (events, b"dungeonmapevent", 0))
    fixture = schema(chain, generator, rooms)
    if fixture:
        slots = fixture.SLOTS
    highest = max(index for index, _, _ in slots)
    source = b"scn OBScriptBridgeQuestScript\r\n" + b"".join(
        (b"short " if kind else b"float ") + name + b"\r\n" for _, name, kind in slots
    )
    script = (
        field(b"EDID", b"OBScriptBridgeQuestScript\0")
        + field(b"SCHR", struct.pack("<5I", 0, 0, len(scda), highest, 1))
        + field(b"SCDA", scda)
        + field(b"SCTX", source)
    )
    for index, name, kind in slots:
        script += field(b"SLSD", struct.pack("<I12xB7x", index, kind))
        script += field(b"SCVR", name + b"\0")
    quest = (
        field(b"EDID", b"OBScriptBridgeQuest\0")
        + field(b"SCRI", struct.pack("<I", pilot.QUEST_SCRIPT))
        + field(b"DATA", bytes((1, 0)))
    )
    return (
        record(b"TES4", 0, header)
        + group(b"SCPT", pilot.QUEST_SCRIPT, script)
        + group(b"QUST", pilot.QUEST, quest)
    )


def with_storage(esp):
    """Add a storage quest without changing the selected host."""
    if esp not in (
        encode(1465, 1694),
        encode(1465, 1694, chain=True),
        encode(1465, 1694, generator=True),
        encode(1465, 1694, rooms=True),
    ):
        raise ValueError("Expected a known two-record probe")
    names = [f"v{i}".encode() for i in range(1, 1807)]
    script_name = b"OBScriptBridgeStorageScript"
    source = (
        b"scn "
        + script_name
        + b"\r\n"
        + b"".join(b"float " + name + b"\r\n" for name in names)
    )
    script = (
        field(b"EDID", script_name + b"\0")
        + field(b"SCHR", struct.pack("<5I", 0, 0, 4, len(names), 1))
        + field(b"SCDA", struct.pack("<HH", 0x1D, 0))
        + field(b"SCTX", source)
        + b"".join(
            field(b"SLSD", struct.pack("<I20x", i)) + field(b"SCVR", name + b"\0")
            for i, name in enumerate(names, 1)
        )
    )
    quest = (
        field(b"EDID", b"OBScriptBridgeStorage\0")
        + field(b"SCRI", struct.pack("<I", 0x01000ED6))
        + field(b"DATA", bytes((1, 0)))
    )
    output = bytearray(esp)
    # HEDR contains the record count (including groups) and the next object ID.
    struct.pack_into("<II", output, 30, 6, 0xED7)
    cursor = 20 + struct.unpack_from("<I", output, 4)[0]
    for tag, form, body in (
        (b"SCPT", 0x01000ED6, script),
        (b"QUST", 0x01000ED5, quest),
    ):
        extra = record(tag, form, body)
        end = cursor + struct.unpack_from("<I", output, cursor + 4)[0]
        struct.pack_into("<I", output, cursor + 4, end - cursor + len(extra))
        output[end:end] = extra
        cursor = end + len(extra)
    return bytes(output)


def generate(data, *, chain=False, generator=False, rooms=False):
    pair = pilot.extract(data)
    terrain, events = struct.unpack_from("<II", pair, 8)
    fixture = schema(chain, generator, rooms)
    if fixture:
        scripts = chain_fixture.select(pilot.records(data))
        fixture.check_slots(scripts[pilot.QUEST_SCRIPT])
    return encode(terrain, events, chain=chain, generator=generator, rooms=rooms)


def write_private(directory, payload):
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = directory / "OBScriptBridge.esp"
    with path.open("xb") as file:
        file.write(payload)
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--esp", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument(
        "--storage", action="store_true", help="Include the private Phase 3 save quest"
    )
    parser.add_argument(
        "--chain", action="store_true", help="Include all thirteen Phase 4 quest slots"
    )
    parser.add_argument(
        "--generator",
        action="store_true",
        help="Include Phase 5 generator slots and the Phase 4 chain",
    )
    parser.add_argument(
        "--rooms",
        action="store_true",
        help="Include Phase 6 room slots and both earlier chains",
    )
    args = parser.parse_args()
    try:
        payload = generate(
            args.esp.read_bytes(),
            chain=args.chain,
            generator=args.generator,
            rooms=args.rooms,
        )
        if args.storage:
            payload = with_storage(payload)
        path = write_private(args.out, payload)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(path.name, len(payload), hashlib.sha256(payload).hexdigest())


if __name__ == "__main__":
    main()
