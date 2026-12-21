"""Build the private Phase 9 pool from pinned MOO scripts and stock objects."""

import argparse
import hashlib
import struct
from pathlib import Path

import keyhole_script
import pilot_fixture as pilot
import pool_fixture
import quest_fixture
import world_fixture as world
from plate_script import plate
from quest_fixture import field, record

FIRST = 0x01000F31
BASES = (
    0x1E7A5,
    0x228B7,
    0x4BC6E,
    0x1E7A5,
    0x52022,
    0x34,
    0x34,
    0x34,
    0x228B7,
    0x228B7,
    0x228B7,
    0x34,
    0x34,
)
# Record offset, body size, FormID and body digest in the local Steam ESM.
MODELS = (
    (
        0x44A9ED,
        221,
        0x4BC6E,
        "09d64aca8b39b2c5f93f027ed8d675356127c1209d4434cc7b324b6f49392de0",
    ),
    (
        0x25A45A,
        226,
        0x228B7,
        "b69fffaa0fcdcd767be83d3cae488ed740d7932f579642111bfbe6da94a5a11d",
    ),
    (
        0xBCE3C6,
        119,
        0x975F2,
        "0b5f9bcf30aa82872bb8daf9fb17c81770e0f7532935a7add9cbb303948e1486",
    ),
)


def u32(value):
    return struct.pack("<I", value)


def read_moo(esp):
    data = esp.read_bytes()
    if hashlib.sha256(data).hexdigest() != pilot.ESP_SHA256:
        raise ValueError("Expected MOO 5.0.7")
    for tag, form, body in pilot.records(data):
        if tag == "SCPT" and form == 0x0151F5FB:
            return pilot.single(list(pilot.fields(body)), b"SCDA")
    raise ValueError("Missing MOO plate")


def template(esm, index):
    offset, size, form, digest = MODELS[index]
    with esm.open("rb") as source:
        source.seek(offset)
        head = source.read(20)
        body = source.read(size)
    tag = b"KEYM" if index == 2 else b"ACTI"
    if (
        len(head) != 20
        or pilot.RECORD.unpack(head)[:4] != (tag, size, 0, form)
        or hashlib.sha256(body).hexdigest() != digest
    ):
        raise ValueError("Unexpected stock object template")
    return list(pilot.fields(body))


def keys(esm, esp):
    # Remap the original KEYM forms to private IDs and stock art.
    model = dict(template(esm, 2))
    result = []
    with esp.open("rb") as source:
        for i, (name, offset) in enumerate((("gold", 0x89D9FF), ("silver", 0x89DA9F))):
            source.seek(offset)
            tag, size, flags, form, _ = pilot.RECORD.unpack(source.read(20))
            if (
                tag != b"KEYM"
                or flags
                or form != keyhole_script.KEY_IDS[name]
                or size > 160
            ):
                raise ValueError("Unexpected MOO key")
            body = b"".join(
                field(k, model[k] if k in (b"MODL", b"ICON") else v)
                for k, v in pilot.fields(source.read(size))
            )
            result.append(record(b"KEYM", 0x01000F40 + i, body))
    return result


def activators(esm, altar):
    # Keep registered UE base identities and override only the attached script.
    items = []
    for i, source in enumerate((esm, altar)):
        fields = template(source, i)
        body = b"".join(
            field(k, u32(0x01000F50 + i) if k == b"SCRI" else v) for k, v in fields
        )
        items.append(record(b"ACTI", MODELS[i][2], body))
    return items


def scripts(esp, raw, esm=None):
    if esm is None:
        esm = esp.with_name("Oblivion.esm")
    return [
        plate(raw, esm),
        keyhole_script.dispatch(esp, 0x01000F51, 0x01000F40, 0x01000F41, esm=esm),
    ]


def parked(i, base):
    part = world.Part(base, 1024 * i - 1024, -8192 - 1024, -8192 - 2048, 0)
    ref = world.reference(FIRST + i, part, 0x400)
    fields = list(pilot.fields(ref[20:]))
    if i in (0, 3, 4):
        fields.insert(-1, (b"XSCL", struct.pack("<f", 0.86)))
    if i in (1, 8):
        fields.insert(1, (b"XESP", u32(FIRST) + u32(0)))
    body = b"".join(field(tag, value) for tag, value in fields)
    return pilot.RECORD.pack(b"REFR", len(body), 0x400, FIRST + i, 0) + body


def assemble(altar, code, buttons, inventory, *, creatures=(), actors=(), pathgrid=b""):
    extra = [parked(i, base) for i, base in enumerate(BASES)]
    extra.extend(actors)
    pool = bytearray(pool_fixture.generate(altar, extras=extra, pathgrid=pathgrid))
    n = struct.unpack_from("<I", pool, 30)[0]
    start = 20 + struct.unpack_from("<I", pool, 4)[0]
    size = struct.unpack_from("<I", pool, start + 4)[0]
    end = start + size
    if pool[start + 8 : start + 12] != b"SCPT":
        raise ValueError("Unexpected host groups")
    scripts_blob = b"".join(code)
    struct.pack_into("<I", pool, start + 4, size + len(scripts_blob))
    blocks = []
    for tag, items in ((b"ACTI", buttons), (b"CREA", creatures), (b"KEYM", inventory)):
        if items:
            blocks.append(
                world.group(int.from_bytes(tag, "little"), 0, b"".join(items))
            )
    struct.pack_into(
        "<II",
        pool,
        30,
        n + len(code) + len(buttons) + len(creatures) + len(inventory) + len(blocks),
        0xF60 + len(actors) if actors else 0xF52,
    )
    return bytes(pool[:end]) + scripts_blob + b"".join(blocks) + bytes(pool[end:])


def generate(altar, esp):
    raw = read_moo(esp)
    esm = altar.with_name("Oblivion.esm")
    return assemble(
        altar, scripts(esp, raw, esm), activators(esm, altar), keys(esm, esp)
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("altar", "esp", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    payload = generate(args.altar, args.esp)
    path = quest_fixture.write_private(args.out, payload)
    print(path.name, len(payload), hashlib.sha256(payload).hexdigest())


if __name__ == "__main__":
    main()
