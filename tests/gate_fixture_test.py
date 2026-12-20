"""Inspect MOO with no game dependency, or the full private Remastered overlay."""

import argparse
import struct
from pathlib import Path
from unittest.mock import patch

import gate_fixture as gates
import keyhole_script as keyhole
import pilot_fixture as pilot
import plate_script
from test_keyhole_script import Switch
from test_world_fixture import HOST, records

GOLD, SILVER = 0x01000F40, 0x01000F41


def plate_commands(script, offset):
    targets = []
    statements = []
    while offset < len(script):
        remote = 0
        op, size = struct.unpack_from("<HH", script, offset)
        if op == 28:
            remote = size
            offset += 4
            op, size = struct.unpack_from("<HH", script, offset)
        assert op < 0x1700
        statements.append((op, script[offset + 4 : offset + 4 + size]))
        if op == 0x100D:
            targets.append(remote)
        offset += 4 + size
    assert offset == len(script) and statements[-1] == (17, b"")
    for i, (op, args) in enumerate(statements):
        if op in (22, 24):
            skip, length = struct.unpack_from("<HH", args)
            assert length == len(args) - 4
            assert statements[i + 1 + skip][0] in (24, 25)
    return targets


def moo_test(esp):
    raw = gates.read_moo(esp)
    body = plate_script.body(raw)
    assert raw[14:83] in body and raw[239:261] in body
    assert raw[595:612] in body and raw[677:699] in body
    assert plate_commands(body, 0) == [5, 6, 6]
    for damaged in (raw[:-1], bytes(len(raw)), raw[:15] + b"0" + raw[16:]):
        try:
            gates.plate(damaged, None)
        except ValueError:
            continue
        raise AssertionError("Corrupt plate script allowed")
    for material, form in keyhole.KEY_IDS.items():
        switch = Switch(keyhole.build(esp, 0x01000F51, form, material))
        switch.activate()
        assert len(switch.messages) == 1
        assert material.title() + " Key" in switch.messages[0]
        switch.inventory[form] = 2
        switch.activate()
        switch.activate()
        assert switch.openings == 1 and switch.inventory[form] == 1
    return raw


def plate_test(raw, esm, fields):
    script = pilot.single(fields, b"SCDA")
    assert struct.unpack_from("<HHHI", script, 4) == (16, 6, 0, len(script) - 14 - 29)
    original = plate_script.stock(esm)
    assert script.endswith(original[139:]) and original[14:135] in script
    assert plate_script.body(raw) in script
    assert script[22:36] == b" X\xce\x10\0\0 Z\x04\0 !=" + b"\x16"
    assert plate_commands(script, 14) == [1, 5, 6, 6]
    assert [int.from_bytes(v, "little") for k, v in fields if k == b"SCRO"] == [
        20,
        0x1000F33,
        0x1000F34,
        0x1000F35,
    ]


def switch_test(esm, body):
    script = pilot.single(list(pilot.fields(body)), b"SCDA")
    fallback, game_mode, refs = keyhole.stock_switch(esm)
    assert script.endswith(fallback + struct.pack("<HH", 17, 0) + game_mode)
    raw = pilot.RECORD.pack(b"SCPT", len(body), 0, 0x1000F51, 0) + body
    for i, (owner, needed, wrong) in enumerate(
        ((0x1000F32, GOLD, SILVER), (0x1000F39, SILVER, GOLD))
    ):
        switch = Switch(raw, owner)
        assert switch.refs[:12] == refs
        supply = Switch(raw, 0x1000F3A + i)
        supply.activate()
        supply.activate()
        assert supply.inventory == {needed: 1}
        switch.inventory[wrong] = 1
        switch.activate()
        assert switch.vars[1:4] == [0, 1, 1]
        switch.inventory.update(supply.inventory)
        switch.activate()
        switch.activate()
        assert switch.vars[1:4] == [1, 2, 1] and switch.openings == 1
        assert switch.inventory == {needed: 0, wrong: 1}


def check_bank(output):
    rows = list(records(output))
    assert struct.unpack_from("<II", output, 30) == (len(rows) - 1, 0xF52)
    refs = [row for row in rows if row[1] == b"REFR"]
    assert len(refs) == 105
    for i, (path, _, form, flags, body) in enumerate(refs[92:]):
        assert form == 0x1000F31 + i and flags == 0x400 and path[-1] == (8, 0x302F4)
        parts = dict(pilot.fields(body))
        if i in (1, 2, 8, 9, 10):
            assert parts[b"NAME"] == struct.pack("<I", 0x4BC6E if i == 2 else 0x228B7)
        if i in (1, 8):
            assert parts[b"XESP"] == struct.pack("<II", 0x1000F31, 0)
        else:
            assert b"XESP" not in parts
        assert struct.unpack("<6f", parts[b"DATA"]) == (1024 * i, -8192, -8192, 0, 0, 0)
        if i in (0, 3, 4):
            assert parts[b"XSCL"] == struct.pack("<f", 0.86)
    result = {}
    for path, tag, form, _, body in rows:
        if tag in (b"SCPT", b"ACTI", b"KEYM"):
            assert path == ((0, int.from_bytes(tag, "little")),)
            assert (tag, form) not in result
            result[tag, form] = body
    return result


def remastered_test(esp, altar, raw):
    esm = altar.with_name("Oblivion.esm")
    output = gates.generate(altar, esp)
    objects = check_bank(output)
    assert len(objects) == 7
    assert (b"SCPT", pilot.QUEST_SCRIPT) in objects
    plate_test(raw, esm, list(pilot.fields(objects[b"SCPT", 0x1000F50])))
    switch_test(esm, objects[b"SCPT", 0x1000F51])
    for i, (source, form) in enumerate(((esm, 0x4BC6E), (altar, 0x228B7))):
        actual = list(pilot.fields(objects[b"ACTI", form]))
        expected = gates.template(source, i)
        # Keep the UE-registered base and every field except its linked script.
        assert pilot.single(actual, b"SCRI") == struct.pack("<I", 0x01000F50 + i)
        assert [x for x in actual if x[0] != b"SCRI"] == [
            x for x in expected if x[0] != b"SCRI"
        ]
    model = dict(gates.template(esm, 2))
    for form, name in ((GOLD, b"Gold Key\0"), (SILVER, b"Silver Key\0")):
        actual = dict(pilot.fields(objects[b"KEYM", form]))
        assert actual[b"FULL"] == name
        assert all(actual[k] == model[k] for k in (b"ICON", b"MODL"))


def check(esp, altar=None):
    raw = moo_test(esp)
    if altar is None:
        with patch("world_fixture.read_cell", return_value=HOST):
            check_bank(gates.assemble(None, [], [], []))
        print("MOO key rules, plate body and 13 parked event references passed")
    else:
        remastered_test(esp, altar, raw)
        print("MOO and Remastered overlay, dispatch, plate and key records passed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("esp", type=Path)
    parser.add_argument("altar", type=Path, nargs="?")
    args = parser.parse_args()
    check(args.esp, args.altar)
