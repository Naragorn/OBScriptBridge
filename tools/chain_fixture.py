"""Generate private Phase 4 bytecode inputs from the local MOO 5.0.7 ESP.

The two original Phase 1 functions stay in pair.bin. No payload belongs in Git.
"""

import argparse
import hashlib
import struct
from pathlib import Path

import pilot_fixture as pilot

INIT = 0x014BF478
ALCOVE = 0x0151BF48
TUNNEL = 0x014C986F
EVENTS = 0x01513625
GUARD = 392
AFTER = 5959
SLOTS = (
    (1465, b"dungeonmap", 0),
    (1673, b"dungeonmapheight", 0),
    (1694, b"dungeonmapevent", 0),
    (1476, b"tunnelx", 0),
    (1477, b"tunnely", 0),
    (1478, b"tunneldirection", 0),
    (1479, b"roomx", 0),
    (1480, b"roomy", 0),
    (1481, b"roomdirection", 0),
    (1819, b"ini_outpost_tunnel_alcove", 1),
    (1735, b"id_dungeon_alcove", 1),
    (1736, b"id_dungeon_empty", 1),
    (1737, b"id_dungeon_alcove_secret", 1),
)
DIGESTS = {
    "chain.bin": "fb3baa2eb99e776ddfea24b533d146c530965b0fb2e1c931512bdcd5d1556203",
    "tunnel.bin": "b88e52fdda2ed91d63ffd03ea4664d0a7c746460a74236ece9fc28449bedd10e",
    "events.bin": "6caff5d90d0049a7614ea5376e11a9cd01f9c24ce24dc24c9d2fb8f4f18914b9",
}


def select(rows):
    wanted = {pilot.QUEST_SCRIPT, INIT, ALCOVE, TUNNEL, EVENTS}
    selected = {}
    for kind, form, body in rows:
        if form not in wanted:
            continue
        if kind != "SCPT" or form in selected:
            raise ValueError(f"Ambiguous script {form:08X}")
        selected[form] = list(pilot.fields(body))
    if selected.keys() != wanted:
        raise ValueError("Missing chain script")
    return selected


def check_slots(parts, slots=SLOTS):
    """Check all used slots and reject additional aliases by name or ID."""
    by_id = {number: (name, kind) for number, name, kind in slots}
    names = {name for _, name, _ in slots}
    found = set()
    for i, (tag, data) in enumerate(parts):
        if tag == b"SCVR" and (
            not i or parts[i - 1][0] != b"SLSD" or not data.endswith(b"\0")
        ):
            raise ValueError("Invalid quest variable name")
        if tag != b"SLSD":
            continue
        if len(data) != 24 or i + 1 == len(parts) or parts[i + 1][0] != b"SCVR":
            raise ValueError("Invalid quest variable definition")
        number, kind = struct.unpack_from("<I12xB", data)
        name = parts[i + 1][1].removesuffix(b"\0").lower()
        if number in by_id or name in names:
            if number in found or by_id.get(number) != (name, kind):
                raise ValueError(f"Wrong or duplicate quest slot {number}")
            found.add(number)
    if found != by_id.keys():
        raise ValueError("Missing chain quest slot")


def check_refs(parts, count, targets):
    # SCRV consumes a reference index even when only SCRO targets are used.
    refs = [(k, v) for k, v in parts if k in (b"SCRO", b"SCRV")]
    if len(refs) != count:
        raise ValueError("Wrong function reference count")
    for index, form in targets.items():
        if refs[index - 1] != (b"SCRO", struct.pack("<I", form)):
            raise ValueError(f"Wrong target of reference {index}")


def function(parts, count, size, locals_count, targets):
    header = pilot.single(parts, b"SCHR")
    code = pilot.single(parts, b"SCDA")
    if len(code) != size or header != struct.pack(
        "<5I", 0, count, size, locals_count, 0
    ):
        raise ValueError("Unexpected MOO function size or metadata")
    check_refs(parts, count, targets)
    return code


def encode(init, alcove):
    """Keep both full functions. The offsets bound the entire guarded block."""
    if len(init) != 7608 or len(alcove) != 775:
        raise ValueError("Expected complete initializer and alcove functions")
    if struct.unpack_from("<HHH", init, GUARD) != (0x16, 33, 195):
        raise ValueError("Wrong guard or statement count")
    cursor = GUARD + 37
    for op, count in ((0x1765, 99), (0x18A2, 96), (0x19, 1)):
        for _ in range(count):
            if cursor + 4 > AFTER:
                raise ValueError("Truncated initialization block")
            command, length = struct.unpack_from("<HH", init, cursor)
            if command != op:
                raise ValueError("Unexpected initialization command")
            cursor += 4 + length
    if cursor != AFTER:
        raise ValueError("Wrong initialization boundary")
    header = struct.pack(
        "<4s8I",
        b"MOC4",
        INIT,
        pilot.QUEST,
        4,
        GUARD,
        AFTER,
        ALCOVE,
        pilot.SIDES,
        len(alcove),
    )
    return header + init + alcove


def events_slice(code):
    """Select the three assignments for the two alcoves and reserved tile."""
    if len(code) != 3112:
        raise ValueError("Wrong events function length")
    for offset, slot_id in ((188, 1735), (203, 1737), (218, 1736)):
        if struct.unpack_from("<HHxHxH", code, offset) != (0x15, 11, 1, slot_id):
            raise ValueError("Unexpected event assignment")
    return code[188:233]


def extract(data):
    # Verify the original quest attachment and the complete downstream call chain.
    pilot.extract(data)
    scripts = select(pilot.records(data))
    check_slots(scripts[pilot.QUEST_SCRIPT])
    init = function(scripts[INIT], 8, 7608, 1, {4: pilot.QUEST, 8: EVENTS})
    alcove = function(scripts[ALCOVE], 2, 775, 4, {1: pilot.QUEST, 2: pilot.SIDES})
    events = function(scripts[EVENTS], 141, 3112, 4, {1: pilot.QUEST})
    function(scripts[TUNNEL], 1, 577, 16, {1: pilot.QUEST})
    files = {
        "chain.bin": encode(init, alcove),
        "tunnel.bin": pilot.section(scripts[TUNNEL], TUNNEL, pilot.QUEST),
        "events.bin": events_slice(events),
    }
    for name, payload in files.items():
        if hashlib.sha256(payload).hexdigest() != DIGESTS[name]:
            raise ValueError(f"Unexpected extracted digest for {name}")
    return files


def write_private(directory, files):
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    for name in files:
        if (directory / name).exists() or (directory / name).is_symlink():
            raise FileExistsError(directory / name)
    for name, payload in files.items():
        with (directory / name).open("xb") as target:
            target.write(payload)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--esp", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    try:
        files = extract(args.esp.read_bytes())
        write_private(args.out, files)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    for name, payload in files.items():
        print(name, len(payload), DIGESTS[name])


if __name__ == "__main__":
    main()
