"""Contract checks for MOO Phase 1. No game files required."""

import struct
import unittest
import zlib

from pilot_fixture import cases, encode_pair, expected, extract, records


def field(tag, data):
    return struct.pack("<4sH", tag, len(data)) + data


def ref(tag, value):
    return field(tag, struct.pack("<I", value))


def function(name, payload, locals_count, target):
    return (
        field(b"EDID", name.encode() + b"\0")
        + field(b"SCHR", struct.pack("<5I", 0, 1, len(payload), locals_count, 0))
        + field(b"SCDA", payload)
        + ref(b"SCRO", target)
    )


def sample():
    return [
        ("QUST", 0x01000ED3, field(b"EDID", b"MOO\0") + ref(b"SCRI", 0x01000ED4)),
        (
            "SCPT",
            0x01000ED4,
            ref(b"SLSD", 17)
            + field(b"SCVR", b"dungeonmapevent\0")
            + ref(b"SLSD", 29)
            + field(b"SCVR", b"dungeonmap\0"),
        ),
        (
            "SCPT",
            0x0151BF4A,
            function("MOOOutpostCheckTileEmptyFunctionScript", b"inner", 4, 0x01000ED3),
        ),
        (
            "SCPT",
            0x0151BF49,
            function(
                "MOOOutpostCheckTileEmptyToSidesFunctionScript", b"outer", 8, 0x0151BF4A
            ),
        ),
    ]


class RecordTest(unittest.TestCase):
    def test_compressed_script_in_group(self):
        raw = b"fixture data"
        body = struct.pack("<I", len(raw)) + zlib.compress(raw)
        script = struct.pack("<4s4I", b"SCPT", len(body), 0x40000, 13, 0) + body
        group = struct.pack("<4s4I", b"GRUP", 20 + len(script), 0, 0, 0) + script
        self.assertEqual(list(records(group)), [("SCPT", 13, raw)])
        with self.assertRaises(ValueError):
            list(records(group[:-1]))

    def test_extended_quest_script_field(self):
        rows = sample()
        kind, form, body = rows[1]
        data = (
            field(b"XXXX", struct.pack("<I", 70000))
            + field(b"SCTX", b"")
            + bytes(70000)
        )
        self.assertEqual(
            encode_pair(rows),
            encode_pair([rows[0], (kind, form, data + body), *rows[2:]]),
        )


class PairTest(unittest.TestCase):
    def test_extract_refuses_unrecognized_mod(self):
        with self.assertRaisesRegex(ValueError, "5.0.7"):
            extract(b"other esp")

    def test_wire_order_uses_original_payloads_and_slot_ids(self):
        self.assertEqual(
            encode_pair(sample()),
            struct.pack("<4s3I", b"MOO1", 0x01000ED3, 29, 17)
            + struct.pack("<4I", 0x0151BF49, 0x0151BF4A, 8, 5)
            + b"outer"
            + struct.pack("<4I", 0x0151BF4A, 0x01000ED3, 4, 5)
            + b"inner",
        )

    def test_missing_and_duplicate(self):
        rows = sample()
        for bad in (rows[:-1], [*rows, rows[-1]], [*rows[:1], *rows[2:]]):
            with self.subTest(count=len(bad)), self.assertRaises(ValueError):
                encode_pair(bad)

    def test_reference_mismatch_and_short_scda(self):
        rows = sample()
        tag, form, body = rows[-1]
        for bad in (
            body[:-4] + bytes(4),
            body.replace(b"outer", b"oute"),
            body + ref(b"SCRO", 777),
        ):
            with self.subTest(body=bad), self.assertRaises(ValueError):
                encode_pair([*rows[:-1], (tag, form, bad)])


class ExpectedTest(unittest.TestCase):
    def test_direct_outside_bounds_is_free(self):
        for x, y in [(-1, 1), (3, 1), (1, -1), (1, 3)]:
            self.assertEqual(expected(x, y, 0, 3, 511, 511), (1, 0))

    def test_direct_coordinates_are_x_major(self):
        self.assertEqual(expected(1, 2, 0, 3, 32, 0), (0, 0))
        self.assertEqual(expected(2, 1, 0, 3, 32, 0), (1, 0))
        self.assertEqual(expected(2, 1, 0, 3, 0, 128), (0, 0))

    def test_direction_group_and_skipped_call(self):
        for direction in (1, 4):
            self.assertEqual(expected(1, 1, direction, 3, 2, 0), (0, 1))
            self.assertEqual(expected(1, 1, direction, 3, 0, 128), (0, 2))
            self.assertEqual(expected(1, 1, direction, 3, 8, 32), (1, 2))
        for direction in (2, 8):
            self.assertEqual(expected(1, 1, direction, 3, 8, 0), (0, 1))
            self.assertEqual(expected(1, 1, direction, 3, 0, 32), (0, 2))
            self.assertEqual(expected(1, 1, direction, 3, 2, 128), (1, 2))

    def test_vectors_cover_grid_sizes_and_outcomes(self):
        data = cases()
        magic, count = struct.unpack_from("<4sI", data)
        rows = list(struct.iter_unpack("<ii6I", data[8:]))
        self.assertEqual((magic, count), (b"MOC1", len(rows)))
        self.assertEqual(len(set(rows)), count)
        self.assertEqual({row[3] for row in rows}, set(range(1, 6)))
        for direction in (1, 2, 4, 8):
            self.assertEqual(
                {row[-2:] for row in rows if row[2] == direction},
                {(1, 2), (0, 1), (0, 2)},
            )
        self.assertIn((-1, 1, 0, 3, 511, 511, 1, 0), rows)
        self.assertIn((1, 1, 1, 3, 0, 128, 0, 2), rows)


if __name__ == "__main__":
    unittest.main()
