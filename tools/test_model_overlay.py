"""Use synthetic records to verify the inert DataLoaded model fixture."""

import hashlib
import struct
import unittest
from pathlib import Path
from unittest.mock import patch

import model_overlay as overlay
import pilot_fixture as pilot
from quest_fixture import field, record
from test_world_fixture import HOST, records

COLORS = (b"Gold", b"Silver", b"Iron", b"Bronze")
STOCK = [(b"MODL", b"Stock.nif\0"), (b"ICON", b"Stock.dds\0")]


def source():
    data = bytearray()
    offsets = []
    for i, name in enumerate(COLORS):
        source_id = (0x01515179, 0x01515178, 0x0151517A, 0x01514AA3)[i]
        start = len(data)
        actor = (
            field(b"EDID", b"MOODungeonKeyhole" + name + b"01\0")
            + field(b"FULL", name + b" Keyhole\0")
            + field(b"MODL", b"MOO\\Architecture\\Event\\Keyhole" + name + b".nif\0")
            + field(b"MODB", bytes(4))
            + field(b"SCRI", struct.pack("<I", 0x0151AA8C))
        )
        data.extend(record(b"ACTI", source_id, actor))
        offsets.append((start, len(data)))
        key = (
            field(b"EDID", b"MOODungeonKey" + name + b"\0")
            + field(b"FULL", name + b" Key\0")
            + field(b"MODL", b"old.nif\0")
            + field(b"MODB", bytes(4))
            + field(b"ICON", b"old.dds\0")
            + field(b"DATA", bytes(8))
        )
        data.extend(
            record(b"KEYM", (0x0151517C, 0x0151517D, 0x0151517E, 0x0151517B)[i], key)
        )
    return bytes(data), offsets


def build(data):
    with (
        patch.object(overlay, "OFFSETS", source()[1]),
        patch.object(pilot, "ESP_SHA256", hashlib.sha256(data).hexdigest()),
        patch("pathlib.Path.read_bytes", return_value=data),
        patch("gate_fixture.template", return_value=STOCK),
        patch("world_fixture.read_cell", return_value=HOST),
    ):
        return overlay.generate(Path("AltarESPMain.esp"), Path("test.esp"))


class OverlayTest(unittest.TestCase):
    def test_persistent_bank_and_headers(self):
        data, _ = source()
        payload = build(data)
        self.assertEqual(payload, build(data))
        items = list(records(payload))
        self.assertEqual(len(items), 34)
        self.assertEqual(struct.unpack_from("<II", payload, 30), (33, 0xF78))
        self.assertEqual(
            [
                label.to_bytes(4, "little")
                for path, tag, _, label, _ in items
                if not path and tag == b"GRUP"
            ],
            [b"SCPT", b"ACTI", b"KEYM", b"QUST", b"CELL"],
        )
        self.assertNotIn(b"MOODungeon", payload)
        self.assertIn(HOST, payload)
        ids = [form for _, tag, form, _, _ in items if tag != b"GRUP"]
        self.assertEqual(len(ids), len(set(ids)))
        scripts = [
            dict(pilot.fields(body)) for _, tag, _, _, body in items if tag == b"SCPT"
        ]
        self.assertEqual([s[b"SCDA"] for s in scripts], [b"\x1d\0\0\0"])
        refs = [
            (path, form, flags, body)
            for path, tag, form, flags, body in items
            if tag == b"REFR"
        ]
        self.assertEqual(len(refs), 9)
        self.assertEqual(refs[0][1], 0x01000ED5)
        for i, (path, form, flags, body) in enumerate(refs[1:]):
            self.assertEqual(path[-2:], ((6, 0x302F4), (8, 0x302F4)))
            self.assertEqual((form, flags), (0x01000F60 + i, 0x400))
            self.assertEqual(
                list(pilot.fields(body)),
                [
                    (b"NAME", struct.pack("<I", 0x01000F70 + i)),
                    (b"DATA", struct.pack("<6f", i * 1024, -8192, -8192, 0, 0, 0)),
                ],
            )

    def test_model_paths_and_unattached_keys(self):
        items = list(records(build(source()[0])))
        expected = tuple(
            b"MOO\\Architecture\\Event\\Keyhole" + color + b".nif" for color in COLORS
        ) + (
            b"Test\\kEyHoLeGoLd.NiF",
            b"Test\\KeyholeSilver.nif.bak",
            b"Test\\KeyholeGoldX.nif",
            b"Test\\KeyholeIron.nif\\KeyholeSilver.nif",
        )
        self.assertEqual(overlay.PATHS, expected)
        self.assertEqual(overlay.EXPECTED, (0, 1, 2, 3, 0, 1, 3, 1))
        for kind, count, first in [(b"ACTI", 8, 0x01000F70), (b"KEYM", 4, 0x01000F40)]:
            objects = [r for r in items if r[1] == kind]
            self.assertEqual(len(objects), count)
            for i, (path, _, form, flags, body) in enumerate(objects):
                self.assertEqual(path, ((0, int.from_bytes(kind, "little")),))
                self.assertEqual((form, flags), (first + i, 0))
                fields = dict(pilot.fields(body))
                self.assertNotIn(b"SCRI", fields)
                self.assertTrue(fields[b"EDID"].startswith(b"OBScriptBridge"))
                if kind == b"ACTI":
                    self.assertEqual(list(fields), [b"EDID", b"FULL", b"MODL"])
                    self.assertEqual(fields[b"MODL"], expected[i] + b"\0")
                else:
                    self.assertEqual(fields[b"FULL"], COLORS[i] + b" Key\0")
                    self.assertEqual(fields[b"DATA"], bytes(8))
                    for name, value in STOCK:
                        self.assertEqual(fields[name], value)

    def test_reject_foreign_source_or_inconsistent_records(self):
        data, _ = source()
        with (
            patch("pathlib.Path.read_bytes", return_value=data),
            self.assertRaises(ValueError),
        ):
            overlay.generate(Path("altar"), Path("moo"))
        for old, new in [
            (b"ACTI", b"STAT"),
            (b"KEYM", b"ACTI"),
            (b"KeyholeSilver.nif", b"KeyholeBroken.nif"),
            (b"\x8c\xaa\x51\x01", b"\x8d\xaa\x51\x01"),
            (b"\x7e\x51\x51\x01", b"\x7b\x51\x51\x01"),
        ]:
            self.assertIn(old, data)
            with self.subTest(case=old), self.assertRaises(ValueError):
                build(data.replace(old, new, 1))
        with self.assertRaises(ValueError):
            build(data[:-1])
