"""Cross-check the room, its +Y exit, passage and TES4 record layout."""

import io
import math
import struct
import unittest
from pathlib import Path
from unittest.mock import patch

import pilot_fixture as pilot
import quest_fixture
import world_fixture as world
from test_verify_rooms import NONCE, TRACE

HOST = quest_fixture.record(
    b"CELL", 0x302F4, quest_fixture.field(b"EDID", b"BrumaOlavsTapAndTack\0")
)


def records(data, path=()):
    offset = 0
    while offset < len(data):
        tag, size, flags, form, _ = pilot.RECORD.unpack_from(data, offset)
        start = offset + 20
        end = offset + size if tag == b"GRUP" else start + size
        if not start <= end <= len(data):
            raise ValueError("Malformed group")
        body = data[start:end]
        yield path, tag, form, flags, body
        if tag == b"GRUP":
            yield from records(body, (*path, (form, flags)))
        offset = end


class WorldTest(unittest.TestCase):
    def setUp(self):
        self.parts = world.plan(TRACE)

    def test_seed_layout(self):
        self.assertEqual(len(self.parts), 91)
        self.assertEqual(sum(p.base == 0x1C615 for p in self.parts), 35)
        self.assertEqual(sum(p.base == 0x1C088 for p in self.parts), 3)
        room = [
            part
            for part in self.parts
            if part.base in (0x28E57, 0x28D17, 0x2D5D6, 0x2D3B0)
        ]
        self.assertEqual(len(room), 30)
        self.assertEqual(sum(p.base == 0x28E57 for p in room), 12)
        self.assertIn(world.Part(0x2D3B0, -512, 1984, 0, 0), room)
        self.assertIn(world.Part(0x2D3B0, 1472, 2048, 0, 90), room)
        self.assertIn(world.Part(0x2D3B0, 1536, -448, 0, 180), room)
        self.assertIn(world.Part(0x2D3B0, -448, -512, 0, 270), room)
        self.assertIn(world.Part(0x28D17, -512, 0, 0, 0), room)
        self.assertIn(world.Part(0x28D17, 1536, 0, 0, 180), room)
        self.assertIn(world.Part(0x2D5D6, 0, 2048, 0, 90), room)
        self.assertIn(world.Part(0x2E4ED, 0, 2560, 0, 0), self.parts)
        self.assertIn(world.Part(0x2D4D5, 0, 3072, 0, 0), self.parts)
        self.assertIn(world.Part(0x2D4D5, 5120, 3072, 0, 90), self.parts)
        self.assertIn(world.Part(0x1C088, -2816, 3072, 0, 90), self.parts)
        self.assertIn(world.Part(0x1C088, 5120, 256, 0, 0), self.parts)
        self.assertIn(world.Part(0x1C088, 5120, 3840, 0, 180), self.parts)
        self.assertEqual(len(set(self.parts)), len(self.parts))

    def test_refuse_damaged_maps(self):
        for old, new in (
            ("5,26,2244", "5,26,2240"),
            ("5,27,5,0", "5,27,5,128"),
            ("5,27,5,0,39", "5,27,5,0,39 5,27,5,0,39"),
            ("5,28,14", "5,28,15"),
            ("case seed1871", "case seed1872"),
        ):
            with self.subTest(old=old), self.assertRaises(ValueError):
                world.plan(TRACE.replace(old, new))

    def test_full_verifier_required(self):
        with patch(
            "world_fixture.verify_rooms.verify", side_effect=ValueError("stale")
        ) as verify:
            with self.assertRaisesRegex(ValueError, "stale"):
                world.generate(None, NONCE, None)
            verify.assert_called_once_with(None, NONCE)

    def test_pairing(self):
        scene = world.encode(self.parts, HOST)
        self.assertEqual(scene, world.encode(self.parts, HOST))
        guids = set()
        for _, tag, _, flags, body in records(scene):
            if tag != b"REFR" or flags == 0x400:
                continue
            fields = dict(pilot.fields(body))
            self.assertEqual(list(fields), [b"NAME", b"XAAG", b"XACN", b"DATA"])
            self.assertEqual(
                fields[b"XACN"], b"L_BrumaOlavsTapAndTack".ljust(128, b"\0")
            )
            self.assertTrue(all(struct.unpack("<4I", fields[b"XAAG"])))
            guids.add(fields[b"XAAG"])
        self.assertEqual(len(guids), len(self.parts))

    def test_plugin_layout(self):
        esp = world.encode(self.parts, HOST)
        base = quest_fixture.encode(1465, 1694, rooms=True)
        self.assertEqual(esp[:30] + esp[38 : len(base)], base[:30] + base[38:])
        rows = list(records(esp))
        self.assertIn(HOST, esp)
        self.assertEqual(struct.unpack_from("<I", esp, 30)[0], len(rows) - 1)
        refs = {
            form: (path, flags, dict(pilot.fields(body)))
            for path, tag, form, flags, body in rows
            if tag == b"REFR"
        }
        self.assertEqual(len(refs), len(self.parts) + 1)
        self.assertEqual(
            struct.unpack_from("<I", esp, 34)[0], (max(refs) & 0xFFFFFF) + 1
        )
        for i, (form, (path, flags, fields)) in enumerate(refs.items()):
            self.assertEqual(form, 0x01000ED5 + i)
            self.assertEqual(
                path,
                (
                    (0, int.from_bytes(b"CELL", "little")),
                    (2, 4),
                    (3, 6),
                    (6, 0x302F4),
                    (9 if i else 8, 0x302F4),
                ),
            )
            self.assertEqual(flags, 0 if i else 0x400)
            part = self.parts[i - 1] if i else world.Part(0x34, 0, 0, 48, 0)
            self.assertEqual(struct.unpack("<I", fields[b"NAME"])[0], part.base)
            xyz = struct.unpack("<6f", fields[b"DATA"])
            self.assertEqual(
                xyz[:5], (1024 + part.x, 1024 + part.y, 2048 + part.z, 0, 0)
            )
            self.assertAlmostEqual(xyz[5], math.radians(part.yaw), places=5)

    def test_require_pinned_cell(self):
        with (
            patch("pathlib.Path.open", return_value=io.BytesIO(b"wrong")),
            self.assertRaisesRegex(ValueError, "CELL"),
        ):
            world.read_cell(Path("wrong.esp"))
