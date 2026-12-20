"""Generate private Phase 6 room and gate inputs from MOO 5.0.7.

Use with the earlier private inputs. Keep all extracted bytecode local.
"""

import argparse
import hashlib
import struct
from pathlib import Path

import chain_fixture as chain
import generator_fixture as generator
import pilot_fixture as pilot
import rooms_slots

DIGEST = "e62546114f01636aa9f8d90e712a73c714811cd9c85a0a4044b791410c698335"

FRONT = 0x0150C66D
SIDE = 0x0150C66E
FIT = 0x0150C66F
CREATE = 0x0150C670
ENTRANCE = 0x0150C671
POSITION = 0x0150CD46
SPLIT = 0x0150D41D
KEY = 0x0151AA8A
ACTORS = 0x015203C1
TREASURE = 0x01528D3E
KEYHOLE = 0x0152DF52

# Wire order, original local bound, full SCDA size and all SCRO targets.
# The room placement script addresses the quest through reference two.
SCRIPTS = {
    FRONT: (17, 228, (pilot.QUEST, POSITION)),
    SIDE: (8, 463, (pilot.QUEST, POSITION)),
    FIT: (10, 443, (pilot.QUEST,)),
    CREATE: (15, 1036, (pilot.QUEST,)),
    ENTRANCE: (3, 451, (pilot.QUEST,)),
    POSITION: (18, 1154, (FIT, pilot.QUEST, KEY, CREATE, ENTRANCE)),
    SPLIT: (7, 599, (pilot.QUEST,)),
    KEY: (8, 295, (pilot.QUEST,)),
    ACTORS: (27, 1535, (pilot.QUEST, TREASURE)),
    TREASURE: (9, 184, (pilot.QUEST,)),
    KEYHOLE: (26, 1363, (pilot.QUEST,)),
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
        raise ValueError("Missing room script")
    return scripts


def section(form, parts):
    """Check all links before preserving the complete original bytecode."""
    bound, size, targets = SCRIPTS[form]
    count = len(targets)
    body = chain.function(parts, count, size, bound, dict(enumerate(targets, 1)))
    refs = b"".join(payload for tag, payload in parts if tag == b"SCRO")
    return struct.pack("<4I", form, bound, count, size) + refs + body


def encode(scripts):
    header = struct.pack("<4sI", b"MOG6", len(SCRIPTS))
    return header + b"".join(section(form, scripts[form]) for form in SCRIPTS)


def extract(data):
    # Also validate the scheduler and gate assignment links to these helpers.
    generator.extract(data)
    scripts = select(pilot.records(data))
    rooms_slots.check_slots(scripts[pilot.QUEST_SCRIPT])
    payload = encode(scripts)
    if hashlib.sha256(payload).hexdigest() != DIGEST:
        raise ValueError("Unexpected room digest")
    return payload


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--esp", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    try:
        payload = extract(args.esp.read_bytes())
        chain.write_private(args.out, {"rooms.bin": payload})
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print("rooms.bin", len(payload), DIGEST)


if __name__ == "__main__":
    main()
