"""Private deterministic Undead trial for two generated MOO rooms.

Bind the outpost type, day and random draws for a reproducible trial. Resolve
the selected list entries, key and marker token from the local 5.0.7 ESP.
The room model predicts the event map. The live bridge must compare its map
before placing any actors. This module does not run the spawn script in a VM.
"""

import hashlib
import struct
from pathlib import Path
from typing import NamedTuple

import keyhole_script as tes
import pilot_fixture as pilot
from verify_rooms import Probe, float32

SETUP, PLATE, SPAWN, LIVING = 0x0150BF95, 0x0151F5FB, 0x01521171, 0x01521F1C
POTIONS, POTION = 0x00058F36, 0x00098496
# Cold lookups only after checking the complete ESP digest, including all SCPT
# bodies, ordered SCRV/SCRO bindings and nested LVLC/LVLI records.
OFFSETS = {
    SETUP: 0x21CC2D,
    PLATE: 0x27FBB5,
    SPAWN: 0x28369F,
    LIVING: 0x285CDC,
    0x0152260C: 0x86617E,
    0x0152260D: 0x8661D7,
    0x01522602: 0x865C75,
    0x01522603: 0x865CD0,
    0x01530F2A: 0x8DE20A,
    0x01530F2C: 0x8DE304,
    0x01528D4B: 0x8DD5DD,
    0x01528D49: 0x8DD45B,
    0x01521F1D: 0x563CD6,
    0x0151517C: 0x89D9FF,
    0x0151517D: 0x89DA9F,
    0x0152341C: 0x81A563,
    0x01523415: 0x819820,
    0x01523413: 0x819351,
    0x0152341A: 0x81A1F7,
}


class Branch(NamedTuple):
    markers: tuple[tuple[int, int], ...]
    boss_index: int
    difficulty: int
    slot: int


class Encounter(NamedTuple):
    markers: tuple[tuple[int, int], ...]
    boss_index: int
    boss: int
    grunt: int
    key: int
    loot: int
    token: int


def boss_index(total, fraction):
    """Spawn selects int(Rand 1, total + 0.99), counting only this group's markers."""
    if total < 1 or not 0 <= fraction < 1:
        raise ValueError("Invalid boss draw")
    return int(1 + float32(float32(total + 0.99) - 1) * fraction) - 1


def branch(seed):
    # Fixed draws select an interior boss when available. The private cell
    # supplies no MOO outpost type, so both controlled cases bind Undead (2).
    if seed == 1871:
        day, fraction = 3, 0.75
    elif seed == 66468:
        day, fraction = 4, 0.4
    else:
        raise ValueError("No controlled encounter for this seed")
    model = Probe((15, 23), 1, seed=seed)
    while model.active:
        model.step()
    events = model.events
    locks = [value for value in events.values() if value in (43, 44)]
    if (
        len(locks) != 1
        or events.get(model.plate) != 39
        or list(events.values()).count(37) != 1
    ):
        raise ValueError("Expected one gold or silver group-1 lock, plate and gate")
    markers = tuple(sorted(point for point, event in events.items() if event == 40))
    difficulty = locks[0] - 41
    # Host plate, in absolute TES coordinates for the private cell.
    plate_x = 1024
    plate_y = 1024 + (model.plate[1] - model.bounds[1] - 1) * 512
    variation = (int((plate_x + plate_y) / 256) + day) & 3
    slot = 2 * 16 + difficulty * 4 + variation + 1
    return Branch(markers, boss_index(len(markers), fraction), difficulty, slot)


def moo_fields(data, form, tag):
    pos = OFFSETS.get(form)
    if pos is None:
        raise ValueError(f"Unbound MOO form {form:08X}")
    kind, length, flags, found, _ = pilot.RECORD.unpack_from(data, pos)
    if (kind, flags, found) != (tag, 0, form):
        raise ValueError(f"Unexpected MOO record at {pos:X}")
    start = pos + pilot.RECORD.size
    return list(pilot.fields(data[start : start + length]))


def script(data, form):
    fields = moo_fields(data, form, b"SCPT")
    refs = [0]  # Script reference operands are one-based.
    for tag, value in fields:
        if tag in (b"SCRO", b"SCRV"):
            refs.append(int.from_bytes(value, "little") * (-1 if tag == b"SCRV" else 1))
    return pilot.single(fields, b"SCDA"), refs


def creature_lists(code, refs, slot):
    """Read both indexed assignments from the tile setup script."""
    result = []
    for n, array in enumerate((1791, 1792)):
        pos = 1008 + (slot - 1) * 40 + n * 20
        op, size, target, key, kind, ref = struct.unpack_from(
            "<HH7xH1xB1xcH", code, pos
        )
        if (
            (op, size, target, key, kind) != (0x1765, 16, array, slot, b"R")
            or not 0 < ref < len(refs)
            or refs[ref] <= 0
        ):
            raise ValueError("Unexpected MOO creature table assignment")
        result.append(refs[ref])
    return tuple(result)


def choose(fields, index, *, roll=99):
    """Select a single level-99 eligible entry, retaining repeated weighted rows."""
    (chance,) = pilot.single(fields, b"LVLD")
    if pilot.single(fields, b"LVLF") != bytes([3]) or not chance <= roll < 100:
        raise ValueError("Unsupported leveled-list policy or chance-none result")
    eligible = []
    for tag, raw in fields:
        if tag == b"LVLO":
            level, form, count = struct.unpack("<h2xIh2x", raw)
            if level <= 99:
                eligible.append((form, count))
    if not 0 <= index < len(eligible) or eligible[index][1] != 1:
        raise ValueError("Expected one eligible leveled-list item")
    return eligible[index][0]


def verify_potion(esm: Path):
    """Verify the pinned vanilla list and its chosen leaf via two bounded reads."""
    records = (
        (
            0xC2FEC1,
            b"LVLI",
            POTIONS,
            745,
            "47f96500002ad5f13916da6f736117c151b027f2fe06e3acf5ab746a10d0b949",
        ),
        (
            0xBE7ED5,
            b"ALCH",
            POTION,
            228,
            "7e85ee8151ae9c62788d4617d7a1eb1a96c6ac1ab5841b35478449480c205f0f",
        ),
    )
    with esm.open("rb") as stream:
        for pos, kind, form, size, digest in records:
            stream.seek(pos)
            header = stream.read(pilot.RECORD.size)
            if len(header) != pilot.RECORD.size or pilot.RECORD.unpack(header)[:4] != (
                kind,
                size,
                0,
                form,
            ):
                raise ValueError("Expected the pinned Oblivion.esm potion records")
            body = stream.read(size)
            if hashlib.sha256(body).hexdigest() != digest:
                raise ValueError("Unexpected Oblivion.esm potion data")
            if form == POTIONS and choose(list(pilot.fields(body)), 28) != POTION:
                raise ValueError("Expected PotionRestoreHealth in the stock list")


def rewards(data, difficulty):
    code, refs = script(data, SPAWN)
    # Silver and gold branches assign key, difficulty and treasure list to
    # locals 15, 19 and 20. Decode the actual inline form references.
    pos = {2: 662, 3: 718}[difficulty]
    key_ref, loot_ref = (
        struct.unpack_from("<H", code, at + 11)[0] for at in (pos, pos + 24)
    )
    assignments = (
        tes.set_local(15, tes.form(key_ref), is_ref=True)
        + tes.set_local(19, tes.lit(difficulty))
        + tes.set_local(20, tes.form(loot_ref), is_ref=True)
    )
    if code[
        pos : pos + len(assignments)
    ] != assignments or not 0 < key_ref < loot_ref < len(refs):
        raise ValueError("Unexpected MOO difficulty assignments")
    key, treasure = refs[key_ref], refs[loot_ref]
    moo_fields(data, key, b"KEYM")
    potion_list = choose(moo_fields(data, treasure, b"LVLI"), 0)
    if choose(moo_fields(data, potion_list, b"LVLI"), difficulty - 2) != POTIONS:
        raise ValueError("Treasure did not reach the stock potion list")
    # AddItemNS key x1 to the boss and the same marker x1 to every creature.
    for at, ref in ((1730, 9), (2101, 38)):
        award = tes.cmd(0x1666, tes.args(tes.ref(ref), tes.number(1)))
        if code[at : at + len(award)] != award:
            raise ValueError("Unexpected MOO boss or token award")
    token = refs[38]
    if refs[9] != -15 or script(data, LIVING)[1][2] != token:
        raise ValueError("Spawn awards and living check disagree")
    moo_fields(data, token, b"CLOT")
    return key, token


def select(esp: Path, seed: int, *, esm: Path | None = None) -> Encounter:
    case = branch(seed)
    data = esp.read_bytes()
    if hashlib.sha256(data).hexdigest() != pilot.ESP_SHA256:
        raise ValueError("Expected the pinned MOO 5.0.7 ESP")
    if script(data, PLATE)[1][7:9] != [SPAWN, LIVING]:
        raise ValueError("Unexpected MOO plate calls")
    lists = creature_lists(*script(data, SETUP), case.slot)
    # Draw zero selects the melee skeleton in both grunt lists.
    boss, grunt = (choose(moo_fields(data, form, b"LVLC"), 0) for form in lists)
    for actor in (boss, grunt):
        moo_fields(data, actor, b"CREA")
    key, token = rewards(data, case.difficulty)
    if esm is not None:
        verify_potion(esm)
    return Encounter(case.markers, case.boss_index, boss, grunt, key, POTION, token)
