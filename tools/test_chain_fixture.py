"""Synthetic Phase 4 extraction checks. No game files required."""

import struct
import tempfile
import unittest
from pathlib import Path

import chain_fixture as chain
import pilot_fixture as pilot


def slot(number, name, kind):
    return [
        (b"SLSD", struct.pack("<I12xB7x", number, kind)),
        (b"SCVR", name + b"\0"),
    ]


def op(command, size):
    return struct.pack("<HH", command, size) + bytes(size)


def fake_init():
    guard = struct.pack("<HHH31x", 0x16, 33, 195)
    constructs = (op(0x1765, 26) + op(0x1765, 29) * 30) * 3 + op(0x1765, 26) * 6
    resizes = op(0x18A2, 20) * 90 + op(0x18A2, 17) * 6
    return bytes(392) + guard + constructs + resizes + op(0x19, 0) + bytes(7608 - 5959)


class TestChain(unittest.TestCase):
    def test_pinned_input_and_unique_scripts(self):
        with self.assertRaisesRegex(ValueError, "5.0.7"):
            chain.extract(b"foreign")
        row = ("SCPT", chain.INIT, b"")
        for rows in ([row], [row, row], [("QUST", chain.INIT, b"")]):
            with self.assertRaises(ValueError):
                chain.select(rows)

    def test_match_slots_by_name_id_and_type(self):
        slots = [entry for fields in chain.SLOTS for entry in slot(*fields)]
        self.assertEqual(len(slots), 26)
        chain.check_slots(slots + slot(22, b"unrelated", 1))
        for bad in (
            slots[2:],
            slots + slots[:2],
            slots + slot(12, b"roomy", 0),
            slots + slot(1465, b"unknown", 0),
            slots[:-2] + slot(1737, b"id_dungeon_alcove_secret", 0),
            slots[:-1],
            slots + [(b"SCVR", b"roomy\0")],
            slots[:-1] + [(b"SCVR", b"id_dungeon_alcove_secret")],
        ):
            with self.assertRaises(ValueError):
                chain.check_slots(bad)

    def test_reference_order_and_variable_reference(self):
        def ref(number):
            return b"SCRO", struct.pack("<I", number)

        refs = [ref(11), ref(22), (b"SCRV", struct.pack("<I", 1)), ref(pilot.QUEST)]
        chain.check_refs(refs, 4, {4: pilot.QUEST})
        for bad in (
            refs[:3],
            refs[::-1],
            refs + [ref(11)],
            refs[:3] + [(b"SCRV", refs[3][1])],
        ):
            with self.assertRaises(ValueError):
                chain.check_refs(bad, 4, {4: pilot.QUEST})

    def test_tunnel_header_and_quest_link(self):
        parts = [
            (b"SCHR", struct.pack("<5I", 0, 1, 577, 16, 0)),
            (b"SCDA", bytes(577)),
            (b"SCRO", struct.pack("<I", pilot.QUEST)),
        ]

        def tunnel(fields):
            return chain.function(fields, 1, 577, 16, {1: pilot.QUEST})

        self.assertEqual(tunnel(parts), bytes(577))
        for index, value in enumerate(
            [
                struct.pack("<5I", 0, 1, 577, 14, 0),
                bytes(576),
                struct.pack("<I", pilot.TILE),
            ]
        ):
            wrong = parts.copy()
            wrong[index] = (parts[index][0], value)
            with self.assertRaises(ValueError):
                tunnel(wrong)

    def test_complete_initializer_and_alcove(self):
        init = fake_init()
        caller = b"A" * 775
        header = struct.pack(
            "<4s8I",
            b"MOC4",
            0x014BF478,
            0x01000ED3,
            4,
            392,
            5959,
            0x0151BF48,
            0x0151BF49,
            775,
        )
        self.assertEqual(chain.encode(init, caller), header + init + caller)
        with self.assertRaises(ValueError):
            chain.encode(init[392:5959], caller)
        with self.assertRaises(ValueError):
            chain.encode(init, caller[:-1])
        for offset in (392, 396, 429, 5955, 5957):
            damaged = bytearray(init)
            damaged[offset] ^= 1
            with self.assertRaises(ValueError):
                chain.encode(damaged, caller)

    def test_events_require_whole_statements_and_matching_destinations(self):
        chunk = b"".join(
            struct.pack("<HHxHxH5x", 0x15, 11, 1, n) for n in (1735, 1737, 1736)
        )
        body = bytes(188) + chunk + bytes(3112 - 233)
        self.assertEqual(chain.events_slice(body), chunk)
        for offset in (188, 205, 223, 226):
            damaged = bytearray(body)
            damaged[offset] ^= 1
            with self.assertRaises(ValueError):
                chain.events_slice(damaged)

    def test_existing_input_is_not_replaced(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            (path / "tunnel.bin").write_bytes(b"old")
            with self.assertRaises(FileExistsError):
                chain.write_private(path, {"chain.bin": b"data", "tunnel.bin": b"new"})
            self.assertEqual((path / "tunnel.bin").read_bytes(), b"old")
            self.assertFalse((path / "chain.bin").exists())


if __name__ == "__main__":
    unittest.main()
