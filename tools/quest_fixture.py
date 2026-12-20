"""Generate an inert TES4 quest host for an isolated, private Remastered test.

Read only the two verified slot numbers from the Phase 1 pair metadata. The
new host creates float locals for handles. No original quest stages, source
text, script logic or compiler padding are transferred into the output.
"""

import argparse
import hashlib
import struct
from pathlib import Path

import pilot_fixture as pilot


def field(tag, data):
    return pilot.FIELD.pack(tag, len(data)) + data


def record(tag, form, body):
    return pilot.RECORD.pack(tag, len(body), 0, form, 0) + body


def group(tag, form, body):
    child = record(tag, form, body)
    return struct.pack("<4sI4sII", b"GRUP", len(child) + 20, tag, 0, 0) + child


def encode(terrain, events):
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
    script = (
        field(b"EDID", b"OBScriptBridgeQuestScript\0")
        + field(b"SCHR", struct.pack("<5I", 0, 0, len(scda), events, 1))
        + field(b"SCDA", scda)
        + field(
            b"SCTX",
            b"scn OBScriptBridgeQuestScript\r\nfloat dungeonmap\r\nfloat dungeonmapevent\r\n",
        )
    )
    for index, name in ((terrain, b"dungeonmap\0"), (events, b"dungeonmapevent\0")):
        script += field(b"SLSD", struct.pack("<I20x", index)) + field(b"SCVR", name)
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
    """Add a storage quest without changing either Phase 2 record."""
    if esp != encode(1465, 1694):
        raise ValueError("Expected the original two-record probe")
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


def generate(data):
    pair = pilot.extract(data)
    terrain, events = struct.unpack_from("<II", pair, 8)
    return encode(terrain, events)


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
    args = parser.parse_args()
    try:
        payload = generate(args.esp.read_bytes())
        if args.storage:
            payload = with_storage(payload)
        path = write_private(args.out, payload)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(path.name, len(payload), hashlib.sha256(payload).hexdigest())


if __name__ == "__main__":
    main()
