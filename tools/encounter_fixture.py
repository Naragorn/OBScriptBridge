"""Build a private, seed-specific MOO encounter for the Phase 8 room pool."""

import argparse
import hashlib
import struct
from pathlib import Path

import encounter_creatures
import encounter_grid
import encounter_rules
import encounter_script
import gate_fixture as gates
import keyhole_script
import pilot_fixture as pilot
import plate_script
import quest_fixture
from quest_fixture import field


def actor(index, base):
    # Stock ACRE records in group 8 use NAME and DATA without REFR actor GUIDs.
    body = field(b"NAME", gates.u32(base))
    body += field(b"DATA", struct.pack("<6f", 1024 * index, -8192, -8192, 0, 0, 0))
    return (
        pilot.RECORD.pack(b"ACRE", len(body), 0xC00, encounter_script.FIRST + index, 0)
        + body
    )


def generate(altar, moo, seed):
    esm = altar.with_name("Oblivion.esm")
    plan = encounter_rules.select(moo, seed, esm=esm)
    boss, grunt = encounter_creatures.bases(plan)
    actors = [
        actor(i, boss if i == plan.boss_index else grunt)
        for i in range(len(plan.markers))
    ]
    gold, silver = 0x01000F40, 0x01000F41
    item = {
        keyhole_script.KEY_IDS["gold"]: gold,
        keyhole_script.KEY_IDS["silver"]: silver,
    }[plan.key]
    commands = encounter_script.Commands(len(actors), plan.boss_index, item, plan.loot)
    scripts = [
        plate_script.plate(gates.read_moo(moo), esm, commands),
        keyhole_script.dispatch(moo, 0x01000F51, gold, silver, esm=esm, supplies=False),
    ]
    return gates.assemble(
        altar,
        scripts,
        gates.activators(esm, altar),
        gates.keys(esm, moo),
        creatures=encounter_creatures.records(altar, moo, plan),
        actors=actors,
        pathgrid=encounter_grid.generate(esm, seed),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("altar", "esp", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--seed", type=int, required=True, choices=(1871, 66468))
    args = parser.parse_args()
    payload = generate(args.altar, args.esp, args.seed)
    path = quest_fixture.write_private(args.out, payload)
    print(path.name, args.seed, len(payload), hashlib.sha256(payload).hexdigest())


if __name__ == "__main__":
    main()
