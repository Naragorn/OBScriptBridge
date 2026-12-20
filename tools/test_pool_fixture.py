"""The private pool must be inert until the live runtime assigns its transforms."""

import struct
import unittest
from unittest.mock import patch

import pilot_fixture as pilot
import pool_fixture
from test_world_fixture import HOST, records


class PoolTest(unittest.TestCase):
    def test_persistent_bank_has_no_layout(self):
        with patch("world_fixture.read_cell", return_value=HOST):
            data = pool_fixture.generate(None)
            self.assertEqual(data, pool_fixture.generate(None))
        rows = list(records(data))
        self.assertEqual(struct.unpack_from("<II", data, 30), (len(rows) - 1, 0xF31))
        refs = [r for r in rows if r[1] == b"REFR"]
        self.assertEqual(len(refs), 92)
        bases = []
        guids = set()
        for i, (path, _, form, flags, body) in enumerate(refs, -1):
            self.assertEqual(path[-1], (8, 0x302F4))
            self.assertEqual((flags, form), (0x400, 0x01000ED6 + i))
            fields = dict(pilot.fields(body))
            (base,) = struct.unpack("<I", fields[b"NAME"])
            pos = struct.unpack("<6f", fields[b"DATA"])
            if i < 0:
                self.assertEqual((base, *pos), (0x34, 1024, 1024, 2096, 0, 0, 0))
                continue
            bases.append(base)
            self.assertEqual(pos, ((i % 16 - 8) * 1024, i // 16 * 1024, -8192, 0, 0, 0))
            self.assertTrue(all(struct.unpack("<4I", fields[b"XAAG"])))
            guids.add(fields[b"XAAG"])
            self.assertEqual(
                fields[b"XACN"], b"L_BrumaOlavsTapAndTack".ljust(128, b"\0")
            )
        self.assertEqual(len(guids), 91)
        self.assertEqual(
            bases,
            [0x1C088] * 3
            + [0x1C615] * 35
            + [0x28D17] * 13
            + [0x28E57] * 12
            + [0x2D3B0] * 4
            + [0x2D4D5] * 2
            + [0x2D5D6]
            + [0x2E4ED] * 21,
        )
