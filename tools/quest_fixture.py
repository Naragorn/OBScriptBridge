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
    args = parser.parse_args()
    try:
        payload = generate(args.esp.read_bytes())
        path = write_private(args.out, payload)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(path.name, len(payload), hashlib.sha256(payload).hexdigest())


if __name__ == "__main__":
    main()
