"""Decode the generated PGRD independently of the builder."""

import hashlib
import struct
import unittest
import zlib
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import encounter_grid as grid
import pilot_fixture as pilot
from quest_fixture import field

# Two artificial inn points with a reciprocal link and nonzero padding.
POINTS = b"".join(struct.pack("<fffB3s", x, 77, -315, 1, b"abc") for x in (11, 101))
EDGES = struct.pack("<HH", 1, 0)


def stock():
    data = b"".join(
        [
            field(b"DATA", struct.pack("<H", 2)),
            field(b"PGRP", POINTS),
            field(b"PGAG", b"\x00"),
            field(b"PGRR", EDGES),
        ]
    )
    packed = struct.pack("<I", len(data)) + zlib.compress(data)
    return pilot.RECORD.pack(b"PGRD", len(packed), 0x40000, 0x30377, 0) + packed


def decode(raw):
    tag, length, flags, form, _ = pilot.RECORD.unpack_from(raw)
    assert (tag, length, flags, form) == (b"PGRD", len(raw) - 20, 0, 0x30377)
    parts = list(pilot.fields(raw[20:]))
    assert [tag for tag, _ in parts] == [b"DATA", b"PGRP", b"PGAG", b"PGRR"]
    count, points, bits, edges = [value for _, value in parts]
    n = struct.unpack("<H", count)[0]
    assert len(points) == 16 * n and bits == bytes((n + 7) // 8)
    assert points.startswith(POINTS) and edges.startswith(EDGES)
    graph = {}
    cursor = 0
    for i, (x, y, z, degree) in enumerate(struct.iter_unpack("<fffB3x", points)):
        adjacent = struct.unpack_from(f"<{degree}H", edges, cursor)
        cursor += 2 * degree
        assert len(set(adjacent)) == degree and i not in adjacent
        graph[i] = ((x, y, z), set(adjacent))
    assert cursor == len(edges)
    return graph


class GridTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.esm = Path(tmp.name) / "test.esm"
        data = stock()
        self.esm.write_bytes(b"pad" + data + b"end")
        binding = patch.object(
            grid, "SOURCE", (3, len(data), hashlib.sha256(data).hexdigest())
        )
        binding.start()
        self.addCleanup(binding.stop)

    def verify_room(self, seed, left, right, top, actors):
        graph = decode(grid.generate(self.esm, seed))
        self.assertEqual(graph[0][1], {1})
        self.assertEqual(graph[1][1], {0})
        wanted = {
            (x, y, 2072)
            for x in range(left, right + 1, 128)
            for y in range(512, top + 1, 128)
        }
        self.assertEqual(len(graph), 2 + len(wanted))
        nodes = set(range(2, len(graph)))
        self.assertEqual({graph[n][0] for n in nodes}, wanted)
        reached = set()
        todo = [2]
        while todo:
            i = todo.pop()
            if i in reached:
                continue
            reached.add(i)
            (x, y, z), adj = graph[i]
            self.assertTrue(adj <= nodes)
            for neighbor in adj:
                self.assertIn(i, graph[neighbor][1])
            expected = {
                (x + dx, y + dy, z)
                for dx, dy in [(128, 0), (-128, 0), (0, 128), (0, -128)]
            }
            self.assertEqual({graph[j][0] for j in adj}, expected & wanted)
            todo.extend(adj - reached)
        self.assertEqual(reached, nodes)
        self.assertTrue(actors <= {graph[i][0][:2] for i in reached})

    def test_gold_room(self):
        self.verify_room(
            1871,
            512,
            2560,
            3072,
            {
                (512, 512),
                (512, 1024),
                (512, 1536),
                (1024, 1024),
                (1024, 1536),
                (1536, 1536),
                (2560, 3072),
            },
        )

    def test_silver_room(self):
        self.verify_room(
            66468,
            -512,
            2048,
            2560,
            {(1024, 512), (1536, 2560), (2048, 512), (2048, 1024)},
        )

    def test_reject_other_layouts_and_changed_stock(self):
        with self.assertRaises(ValueError):
            grid.generate(self.esm, 1)
        data = self.esm.read_bytes()
        for bad in (
            data[:-5],
            data.replace(b"PGRD", b"REFR"),
            data[:40] + b"?!" + data[42:],
        ):
            self.esm.write_bytes(bad)
            with self.assertRaises(ValueError):
                grid.generate(self.esm, 1871)
