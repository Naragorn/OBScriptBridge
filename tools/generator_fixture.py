"""Generate private Phase 5 inputs from the local MOO 5.0.7 ESP.

The generator uses the Phase 4 inputs as well. Keep all bytecode private.
"""

import argparse
import hashlib
import struct
from pathlib import Path

import chain_fixture as chain
import pilot_fixture as pilot

PARENT = 0x0150BF96
STAIRS = 0x0150CD47
GATE = 0x01518845
ASSIGN = 0x0151B199
TILES = 0x0150BF95
DIGGERS = 0x0150A417
PICK = 0x0150BF98
ALLOWED = 0x0150BF97
DONE = 0x0151E17B
RED = 0x0151E178
DIGEST = "7da345b495943af901ca52912684cac88dae42b50f35faacb0a09b9b998b0b55"

# The quest retains the first thirteen fields in Phase 4 order.
SLOTS = chain.SLOTS + (
    (1674, b"outposttileid", 0),
    (1675, b"outposttileangle", 0),
    (1676, b"outposttileheight", 0),
    (1706, b"dungeongates", 0),
    (1677, b"outpoststatic", 0),
    (1678, b"outpoststaticchance", 0),
    (58, b"ini_debug", 1),
    (1483, b"tunneldiggers", 1),
    (1679, b"ini_outpost_tiles_total_min", 1),
    (1680, b"ini_outpost_tiles_total_max", 1),
    (1687, b"currenttilestotal", 1),
    (1688, b"currenttilesnoroom", 1),
    (1695, b"ini_outpost_tunnel_default_min", 1),
    (1696, b"ini_outpost_tunnel_room", 1),
    (1697, b"ini_outpost_tunnel_split", 1),
    (1698, b"ini_outpost_tunnel_corner", 1),
    (1699, b"ini_outpost_tunnel_stairs", 1),
    (1700, b"ini_outpost_tunnel_distance", 1),
    (1701, b"ini_outpost_tunnel_end_room", 1),
    (1708, b"currentdungeongate", 1),
    (1709, b"currentgatedigger", 1),
    (1710, b"currentgatex", 1),
    (1711, b"currentgatey", 1),
    (1714, b"currentgateactivatorx", 1),
    (1715, b"currentgateactivatory", 1),
    (1716, b"currentgatestatus", 1),
    (1721, b"id_dungeon_door", 1),
    (1722, b"id_dungeon_teleporter_blue", 1),
    (1723, b"id_dungeon_teleporter_marker", 1),
    (1724, b"id_dungeon_teleporter_red", 1),
    (1725, b"id_dungeon_gate", 1),
    (1726, b"id_dungeon_lever", 1),
    (1731, b"id_dungeon_keyhole_bronze", 1),
    (1732, b"id_dungeon_keyhole_iron", 1),
    (1733, b"id_dungeon_keyhole_silver", 1),
    (1734, b"id_dungeon_keyhole_gold", 1),
    (1740, b"ini_outpost_levels_max", 1),
    (1741, b"currentdungeonlevel", 1),
    (1742, b"ini_outpost_tunnel_new_extended", 1),
    (1747, b"currentgateplatex", 1),
    (1748, b"currentgateplatey", 1),
    (1762, b"id_dungeon_plate", 1),
    (1763, b"id_dungeon_actor", 1),
    (1793, b"id_dungeon_treasure_bronze", 1),
    (1794, b"id_dungeon_treasure_iron", 1),
    (1795, b"id_dungeon_treasure_silver", 1),
    (1796, b"id_dungeon_treasure_gold", 1),
    (1818, b"ini_outpost_tunnel_gate", 1),
    (1828, b"id_dungeon_reserved", 1),
    (1739, b"dungeondoorwaystotal", 1),
)


def check_slots(parts):
    chain.check_slots(parts, SLOTS)


# Script order on disk. Check the original local bound (which can include
# gaps), reference count, byte length and reference table positions.
SCRIPTS = {
    PARENT: (15, 4, 1218, {1: pilot.QUEST, 2: STAIRS, 3: chain.ALCOVE, 4: GATE}),
    STAIRS: (9, 1, 738, {1: pilot.QUEST}),
    GATE: (6, 2, 770, {1: pilot.QUEST, 2: ASSIGN}),
    ASSIGN: (6, 3, 496, {1: pilot.QUEST, 2: 0x0152DF52, 3: 0x015203C1}),
    TILES: (1, 129, 7641, {2: pilot.QUEST}),
    chain.EVENTS: (4, 141, 3112, {1: pilot.QUEST}),
    DIGGERS: (
        9,
        10,
        964,
        {
            1: pilot.QUEST,
            2: PICK,
            3: ALLOWED,
            4: RED,
            5: 0x0150CD48,
            6: 0x0150C66D,
            7: 0x0150F64F,
            8: PARENT,
            9: 0x0150D41D,
            10: 0x0150C66E,
        },
    ),
    PICK: (3, 1, 329, {1: pilot.QUEST}),
    ALLOWED: (14, 2, 1018, {1: pilot.QUEST, 2: DONE}),
    DONE: (6, 1, 491, {1: pilot.QUEST}),
    RED: (5, 1, 295, {1: pilot.QUEST}),
}


def select(rows):
    wanted = {pilot.QUEST_SCRIPT, *SCRIPTS}
    scripts = {}
    for kind, form, body in rows:
        if form not in wanted:
            continue
        if kind != "SCPT" or form in scripts:
            raise ValueError(f"Ambiguous script {form:08X}")
        scripts[form] = list(pilot.fields(body))
    if scripts.keys() != wanted:
        raise ValueError("Missing generator script")
    return scripts


def section(form, parts):
    """Emit the table in original order, reserving zero for the one SCRV."""
    locals_count, count, size, targets = SCRIPTS[form]
    body = chain.function(parts, count, size, locals_count, targets)
    refs = []
    for tag, data in parts:
        if tag not in (b"SCRO", b"SCRV"):
            continue
        if form == TILES and not refs:
            if tag != b"SCRV" or data != struct.pack("<I", 1):
                raise ValueError("Invalid tile setup variable reference")
            refs.append(0)
        else:
            if tag != b"SCRO" or len(data) != 4 or data == bytes(4):
                raise ValueError(f"Unexpected reference in {form:08X}")
            refs.append(int.from_bytes(data, "little"))
    header = struct.pack("<4I", form, locals_count, count, size)
    return header + struct.pack(f"<{count}I", *refs) + body


def check_setup(tiles, events):
    """Verify that both selected ranges span complete, consecutive assignments."""
    cursor = 2928
    for target in (*range(1674, 1679), *((1674, 1675, 1676) * 48)):
        if cursor + 13 > len(tiles):
            raise ValueError("Truncated tile assignment")
        op, size, ref, index = struct.unpack_from("<HH5xHH", tiles, cursor)
        if (op, ref, index) != (0x1765, 2, target) or size < 9:
            raise ValueError("Invalid tile assignment")
        cursor += size + 4
    if cursor != 6428 or cursor > len(tiles):
        raise ValueError("Wrong tile setup boundary")
    cursor = 17
    for target in (
        1721,
        1722,
        1723,
        1724,
        1725,
        1726,
        1762,
        1763,
        1732,
        1731,
        1733,
        1734,
        1735,
        1737,
        1736,
        1793,
        1794,
        1795,
        1796,
        1828,
    ):
        if cursor + 10 > len(events):
            raise ValueError("Truncated event assignment")
        op, size, ref, index = struct.unpack_from("<HHxHxH", events, cursor)
        if (op, ref, index) != (0x15, 1, target) or size not in (10, 11):
            raise ValueError("Invalid event assignment")
        cursor += size + 4
    if cursor != 308 or cursor > len(events):
        raise ValueError("Wrong event setup boundary")


def extract(data):
    chain.extract(data)
    scripts = select(pilot.records(data))
    check_slots(scripts[pilot.QUEST_SCRIPT])
    check_setup(
        pilot.single(scripts[TILES], b"SCDA"),
        pilot.single(scripts[chain.EVENTS], b"SCDA"),
    )
    header = struct.pack("<4sI", b"MOG5", len(SCRIPTS))
    payload = header + b"".join(section(form, scripts[form]) for form in SCRIPTS)
    if hashlib.sha256(payload).hexdigest() != DIGEST:
        raise ValueError("Unexpected generator digest")
    return payload


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--esp", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    try:
        payload = extract(args.esp.read_bytes())
        chain.write_private(args.out, {"generator.bin": payload})
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print("generator.bin", len(payload), DIGEST)


if __name__ == "__main__":
    main()
