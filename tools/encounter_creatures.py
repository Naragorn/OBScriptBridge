"""Private CREA overrides for the two staged encounters.

These affect every instance of the selected bases in the test process.
Keep the original Remastered model, faction, loot and package fields.
"""

import hashlib
from pathlib import Path

import pilot_fixture as pilot
from quest_fixture import field, record

# AltarESPMain.esp file offset, length and SHA-256 including the record header.
STOCK = {
    0x1E5EC: (
        0x69C8DA,
        615,
        "7deedaeacb75feadb5e3042df7124aa5c0a8fa888f8d3911a134c2e628f76554",
    ),
    0x1E5EA: (
        0x69C52C,
        474,
        "16df156daf88454097eb8ae76389e8af34dbda0fe19dd2456022f5cad534b432",
    ),
    0x1E5F4: (
        0x69D7E2,
        456,
        "0f151d3121ad2d8574f6f15eaa95fadf1e345f20d2093825c250cd4d291f9d07",
    ),
}
# MOO 5.0.7 record offsets after the whole-file check.
SOURCE = {
    0x01523415: 0x819820,
    0x01523413: 0x819351,
    0x0152341C: 0x81A563,
    0x0152341A: 0x81A1F7,
}


def bases(plan):
    if (plan.boss, plan.grunt) == (0x01523415, 0x0152341C):
        return 0x1E5EC, 0x1E5EA
    if (plan.boss, plan.grunt) == (0x01523413, 0x0152341A):
        return 0x1E5EC, 0x1E5F4
    raise ValueError("Unsupported MOO creature pairing")


def fields(raw, form):
    if len(raw) < pilot.RECORD.size or pilot.RECORD.unpack_from(raw) != (
        b"CREA",
        len(raw) - pilot.RECORD.size,
        0,
        form,
        0,
    ):
        raise ValueError("Unexpected creature record")
    return list(pilot.fields(raw[pilot.RECORD.size :]))


def override(altar, base, moo, source):
    offset, size, digest = STOCK[base]
    altar.seek(offset)
    stock = altar.read(size)
    if hashlib.sha256(stock).hexdigest() != digest:
        raise ValueError("Missing or modified AltarESPMain.esp creature")
    template = fields(stock, base)
    start = SOURCE[source]
    length = int.from_bytes(moo[start + 4 : start + 8], "little")
    actor = fields(moo[start : start + pilot.RECORD.size + length], source)
    replacements = {
        tag: pilot.single(actor, tag) for tag in (b"ACBS", b"DATA", b"BNAM", b"FULL")
    }
    # All selected spells belong to the stock master. Keep the MOO spell
    # order, even where the number of entries differs from the template.
    spells = [field(k, v) for k, v in actor if k == b"SPLO"]
    body = bytearray()
    for tag, value in template:
        if tag == b"SPLO":
            body.extend(b"".join(spells))
            spells.clear()
        else:
            body.extend(field(tag, replacements.get(tag, value)))
    return record(b"CREA", base, bytes(body))


def records(altar: Path, esp: Path, plan) -> list[bytes]:
    boss, grunt = bases(plan)
    moo = esp.read_bytes()
    if hashlib.sha256(moo).hexdigest() != pilot.ESP_SHA256:
        raise ValueError("Expected the pinned MOO 5.0.7 ESP")
    with altar.open("rb") as stock:
        return [
            override(stock, boss, moo, plan.boss),
            override(stock, grunt, moo, plan.grunt),
        ]
