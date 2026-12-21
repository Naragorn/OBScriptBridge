"""Link a private MOO plate to two persistent Remastered gate references."""

import hashlib
import struct

import pilot_fixture as pilot
from quest_fixture import field, record

DIGEST = "9d95236b1d17a2177036394f1effd5ed9967b013635bcd2be41daaef0a661fb1"


def op(code, payload=b""):
    return struct.pack("<HH", code, len(payload)) + payload


def assign(slot, expr, kind=b"s"):
    return op(21, kind + struct.pack("<HH", slot, len(expr)) + expr)


def branch(opcode, skip, expr):
    return op(opcode, struct.pack("<HH", skip, len(expr)) + expr)


def activate(gate):
    # SCRO 5 and 6 address persistent REFRs. SCRV 7 holds the plate.
    params = struct.pack("<HcHci", 2, b"r", 7, b"n", 1)
    return struct.pack("<HH", 28, gate) + op(0x100D, params)


def body(raw, encounter=None):
    # Keep MOO's stage guard, timer, transitions and one-shot latch. Translate
    # the player trigger into the native ARTrigPressurePlate01 distance test.
    distance = b" X" + op(0x1001, struct.pack("<HcH", 1, b"r", 3)) + b" 64 <"
    start = (
        branch(22, 5, b" s\x0a\x00 0 ==")
        + branch(22, 2, distance)
        + raw[677:699]
        + op(25)
        + op(30)
        + op(25)
    )
    stage1 = branch(22, 6, raw[91:100]) + assign(4, b" X" + op(0x10CE), b"f")
    stage1 += raw[192:205] + activate(5) + activate(6) + raw[239:261]
    # Each remote command counts as one statement in the branch skip.
    spawn, engage, poll = [], [], []
    if encounter is not None:
        spawn = [
            *encounter.spawn(),
            assign(8, b" " + str(len(encounter.members)).encode("ascii")),
        ]
        engage = encounter.engage()
        poll = [assign(8, encounter.living())]
    middle = (
        raw[261:278]
        + assign(6, b" 1")
        + raw[304:326]
        + branch(24, 3 + len(spawn), raw[334:343])
        + assign(7, b" 1")
        + b"".join(spawn)
        + raw[365:387]
        + branch(24, 3 + len(engage), raw[395:404])
        + assign(6, b" 0")
        + b"".join(engage)
        + raw[430:452]
        + branch(24, 4 + len(poll), raw[460:469])
        + b"".join(poll)
    )
    wait = branch(22, 1, b" s\x08\x00 0 ==") + raw[490:533]
    finish = assign(5, b" 1") + activate(6) + raw[595:612]
    return raw[14:83] + start + stage1 + middle + wait + finish + op(17)


def stock(esm):
    with esm.open("rb") as source:
        source.seek(0x2B3FE1 + 20)
        data = source.read(802)
    if (
        hashlib.sha256(data).hexdigest()
        != "284ec452525b2b75fd7e5ad67472260f07e95a3ed432c3581b699367c274ef73"
    ):
        raise ValueError("Unexpected ARTrigPressurePlate01 script")
    return pilot.single(list(pilot.fields(data)), b"SCDA")


def plate(raw, esm, encounter=None):
    if hashlib.sha256(raw).hexdigest() != DIGEST:
        raise ValueError("Unexpected MOO trigger plate")
    original = stock(esm)
    # Preserve the original GameMode path on every unrelated plate and
    # retain its OnReset, all three reference indices and local variable IDs.
    guard = branch(22, 10, b" X" + op(0x10CE) + b" Z\x04\x00 !=")
    contents = guard + original[14:135] + op(30) + op(25) + body(raw, encounter)
    code = (
        op(29)
        + op(16, struct.pack("<HI", 0, len(contents)))
        + contents
        + original[139:]
    )
    fields = field(b"EDID", b"BridgeGauntletPlateScript\0")
    extra = encounter.references if encounter is not None else []
    fields += field(b"SCHR", struct.pack("<5I", 0, 7 + len(extra), len(code), 11, 0))
    fields += field(b"SCDA", code)
    for i, name in (
        (1, "activated"),
        (2, "target"),
        (3, "mySelf"),
        (4, "plateRef"),
        (5, "released"),
        (6, "markers"),
        (7, "requested"),
        (8, "living"),
        (10, "phase"),
        (11, "timer"),
    ):
        fields += field(
            b"SLSD", struct.pack("<I12xB7x", i, int(i not in (2, 3, 4, 11)))
        )
        fields += field(b"SCVR", name.encode() + b"\0")
    for slot in (2, 3):
        fields += field(b"SCRV", struct.pack("<I", slot))
    for form in (0x14, 0x01000F33, 0x01000F34, 0x01000F35):
        fields += field(b"SCRO", struct.pack("<I", form))
    fields += field(b"SCRV", struct.pack("<I", 4))
    for form in extra:
        fields += field(b"SCRO", struct.pack("<I", form))
    return record(b"SCPT", 0x01000F50, fields)
