"""Verify the opt-in player probe adds only the iron KEYM to the gate fixture."""

import hashlib
import struct
import unittest
from pathlib import Path
from unittest.mock import patch

import gate_fixture as gates
import model_overlay
import pilot_fixture as pilot
import player_overlay
from quest_fixture import field, record
from test_model_overlay import STOCK, source
from test_world_fixture import HOST, records

ALTAR = Path("AltarESPMain.esp")
ESP = Path("moo.esp")


def without_iron(payload):
    rows = list(records(payload))
    count, next_id = struct.unpack_from("<II", payload, 30)
    assert (count, next_id) == (len(rows) - 1, 0xF52)
    keys = [row for row in rows if row[1] == b"KEYM"]
    assert [row[2] for row in keys] == [0x01000F40, 0x01000F41, 0x01000F42]
    path, _, form, flags, body = keys[-1]
    assert not flags and path == ((0, int.from_bytes(b"KEYM", "little")),)
    iron = record(b"KEYM", form, body)
    cursor = payload.index(iron)
    group = payload.index(b"KEYM", payload.index(b"GRUP")) - 8
    assert payload[group : group + 4] == b"GRUP"
    size = struct.unpack_from("<I", payload, group + 4)[0]
    assert group + size == cursor + len(iron)
    restored = bytearray(payload)
    del restored[cursor : cursor + len(iron)]
    struct.pack_into("<I", restored, group + 4, size - len(iron))
    struct.pack_into("<I", restored, 30, count - 1)
    return bytes(restored), dict(pilot.fields(body))


class PlayerOverlayTest(unittest.TestCase):
    def test_only_iron_key_added(self):
        data, offsets = source()
        scripts = [record(b"SCPT", 0x01000F50 + i, b"script") for i in range(2)]
        buttons = [record(b"ACTI", form, b"button") for form in (0x4BC6E, 0x228B7)]
        keys = [
            record(b"KEYM", 0x01000F40 + i, field(b"FULL", name))
            for i, name in enumerate((b"Gold\0", b"Silver\0"))
        ]
        with (
            patch("pathlib.Path.read_bytes", return_value=data),
            patch.object(pilot, "ESP_SHA256", hashlib.sha256(data).hexdigest()),
            patch.object(model_overlay, "OFFSETS", offsets),
            patch.object(gates, "read_moo", return_value=b"plate"),
            patch.object(gates, "scripts", return_value=scripts),
            patch.object(gates, "activators", return_value=buttons),
            patch.object(gates, "keys", return_value=keys),
            patch.object(gates, "template", return_value=STOCK),
            patch("world_fixture.read_cell", return_value=HOST),
        ):
            before = gates.generate(ALTAR, ESP)
            payload = player_overlay.generate(ALTAR, ESP)
            self.assertEqual(payload, player_overlay.generate(ALTAR, ESP))
            self.assertEqual(before, gates.generate(ALTAR, ESP))
        restored, iron = without_iron(payload)
        self.assertEqual(restored, before)
        self.assertEqual(iron[b"EDID"], b"OBScriptBridgeKeyIron\0")
        self.assertEqual(iron[b"FULL"], b"Iron Key\0")
        self.assertNotIn(b"SCRI", iron)
        for tag, value in STOCK:
            self.assertEqual(iron[tag], value)

    def test_keyhole_changes_only_the_model_name(self):
        plate = record(b"ACTI", 0x4BC6E, field(b"MODL", b"plate\0"))
        fields = [
            (b"EDID", b"ARSwitch01\0"),
            (b"MODL", b"Stock.NIF\0"),
            (b"MODB", bytes(4)),
            (b"SCRI", struct.pack("<I", 0x01000F51)),
        ]
        switch = record(b"ACTI", 0x228B7, b"".join(field(*f) for f in fields))
        first, second = player_overlay.keyhole([plate, switch], b"Gold.nif")
        self.assertEqual(first, plate)
        self.assertEqual(second[8:20], switch[8:20])
        fields[1] = (b"MODL", b"Gold.nif\0")
        self.assertEqual(list(pilot.fields(second[20:])), fields)
        with self.assertRaises(ValueError):
            player_overlay.keyhole([switch, plate], b"Gold.nif")

    def test_reject_foreign_source(self):
        with (
            patch("pathlib.Path.read_bytes", return_value=b"other"),
            self.assertRaises(ValueError),
        ):
            player_overlay.generate(ALTAR, ESP)
