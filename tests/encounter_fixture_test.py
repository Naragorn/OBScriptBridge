"""Verify the assembled private encounter against actual local ESM and ESP inputs."""

import struct
import sys
from pathlib import Path

import encounter_fixture as trial
import pilot_fixture as pilot
from gate_fixture_test import plate_commands
from test_keyhole_script import Switch
from test_world_fixture import records


def check(esp, altar, seed, count, boss, grunt, key):
    blob = trial.generate(altar, esp, seed)
    rows = list(records(blob))
    assert struct.unpack_from("<II", blob, 30) == (len(rows) - 1, 0xF60 + count)
    grids = [r for r in rows if r[1] == b"PGRD"]
    assert len(grids) == 1
    path, _, form, flags, body = grids[0]
    assert path[-1] == (9, 0x302F4) and form == 0x30377 and flags == 0
    points = dict(pilot.fields(body))
    assert struct.unpack("<H", points[b"DATA"]) == (399,)
    assert len(points[b"PGRP"]) == 399 * 16
    creatures = [r for r in rows if r[1] == b"CREA"]
    assert [r[2] for r in creatures] == [0x1E5EC, grunt]
    actors = [r for r in rows if r[1] == b"ACRE"]
    assert len(actors) == count
    for i, (path, _, form, flags, body) in enumerate(actors):
        assert path[-1] == (8, 0x302F4)
        assert form == 0x1000F60 + i and flags == 0xC00
        assert list(pilot.fields(body)) == [
            (b"NAME", struct.pack("<I", 0x1E5EC if i == boss else grunt)),
            (b"DATA", struct.pack("<6f", 1024 * i, -8192, -8192, 0, 0, 0)),
        ]
    scripts = {form: body for _, tag, form, _, body in rows if tag == b"SCPT"}
    raw = scripts[0x1000F51]
    for owner in (0x1000F3A, 0x1000F3B):
        switch = Switch(
            pilot.RECORD.pack(b"SCPT", len(raw), 0, 0x1000F51, 0) + raw, owner
        )
        switch.activate()
        assert not switch.inventory and not any(switch.vars)
    fields = list(pilot.fields(scripts[0x1000F50]))
    bindings = [
        int.from_bytes(b, "little") for k, b in fields if k in (b"SCRO", b"SCRV")
    ]
    assert bindings[7:] == [key, 0x98496, *range(0x1000F60, 0x1000F60 + count)]
    raw = dict(fields)[b"SCDA"]
    assert struct.unpack_from("<I", raw, 10)[0] == len(raw) - 14 - 29
    assert struct.unpack("<5I", dict(fields)[b"SCHR"]) == (
        0,
        len(bindings),
        len(raw),
        11,
        0,
    )
    assert plate_commands(raw[: len(raw) - 29], 14) == [1, 5, 6, 6]
    for slot in range(10, 10 + count):

        def command(op, slot=slot):
            return raw.count(struct.pack("<HHH", 28, slot, op))

        assert command(0x1021) == command(0x1016) == 1
        assert command(0x1002) == (2 if slot == 10 + boss else 0)
        assert raw.count(struct.pack("<cHcHH", b"r", slot, b"X", 0x102E, 0)) == 1
    print(seed, "private encounter records and native plate commands passed")


if __name__ == "__main__":
    esp, altar = map(Path, sys.argv[1:])
    check(esp, altar, 1871, 7, 5, 0x1E5EA, 0x1000F40)
    check(esp, altar, 66468, 4, 1, 0x1E5F4, 0x1000F41)
