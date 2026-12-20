"""Check the Phase 5 file format on synthetic records."""

import struct
import unittest

import chain_fixture as chain
import generator_fixture as generator
import pilot_fixture as pilot


def slot(number, name, kind):
    return [
        (b"SLSD", struct.pack("<I12xB7x", number, kind)),
        (b"SCVR", name + b"\0"),
    ]


def record(code, locals_count, refs):
    fields = [
        (b"SCHR", struct.pack("<5I", 0, len(refs), len(code), locals_count, 0)),
        (b"SCDA", code),
    ]
    for ref in refs:
        fields.append((b"SCRO" if ref else b"SCRV", struct.pack("<I", ref or 1)))
    return fields


def tiles():
    # Synthetic payloads encode only the command span, reference and destination.
    def let(size, index):
        return struct.pack("<HH5xHH", 0x1765, size, 2, index) + bytes(size - 9)

    init = b"".join(let(24 if i < 1677 else 26, i) for i in range(1674, 1679))
    values = b"".join(let(19 + (n < 44), 1674 + n % 3) for n in range(144))
    return bytes(2928) + init + values + b"trailing"


class GeneratorFixtureTest(unittest.TestCase):
    def test_unknown_mod_and_ambiguous_source(self):
        with self.assertRaisesRegex(ValueError, "5.0.7"):
            generator.extract(b"other esp")
        row = ("SCPT", generator.PARENT, b"")
        for rows in ([row], [row, row], [("QUST", generator.PARENT, b"")]):
            with self.assertRaises(ValueError):
                generator.select(rows)

    def test_generator_slots_extend_chain(self):
        self.assertEqual(generator.SLOTS[:13], chain.SLOTS)
        self.assertEqual(len(generator.SLOTS), 63)
        self.assertEqual(
            [v for v, _, k in generator.SLOTS[13:] if k == 0],
            [1674, 1675, 1676, 1706, 1677, 1678],
        )
        parts = [entry for fields in generator.SLOTS for entry in slot(*fields)]
        generator.check_slots(parts)
        for wrong in (
            parts[:-2],
            parts[2:],
            parts + slot(42, b"currentgatex", 1),
            parts + slot(1706, b"other", 0),
            parts[:-2] + slot(1739, b"dungeondoorwaystotal", 0),
        ):
            with self.assertRaises(ValueError):
                generator.check_slots(wrong)

    def test_complete_ordered_records(self):
        links = (pilot.QUEST, 0x0150CD47, chain.ALCOVE, 0x01518845)
        body = b"T" * 1218
        parts = record(body, 15, links)
        want = struct.pack("<8I", 0x0150BF96, 15, 4, 1218, *links) + body
        self.assertEqual(generator.section(generator.PARENT, parts), want)
        for bad in (
            record(body, 14, links),
            record(body[:-1], 15, links),
            record(body, 15, links[::-1]),
            record(body, 15, links[:-1] + (0,)),
        ):
            with self.assertRaises(ValueError):
                generator.section(generator.PARENT, bad)

    def test_variable_reference_keeps_its_position(self):
        body = bytes(7641)
        links = (0, pilot.QUEST, *range(1, 128))
        parts = record(body, 1, links)
        section = generator.section(generator.TILES, parts)
        self.assertEqual(
            struct.unpack_from("<6I", section),
            (0x0150BF95, 1, 129, 7641, 0, pilot.QUEST),
        )
        self.assertEqual(section[16 + 4 * 129 :], body)
        for bad in ((b"SCRO", bytes(4)), (b"SCRV", struct.pack("<I", 2))):
            with self.assertRaises(ValueError):
                generator.section(generator.TILES, parts[:2] + [bad] + parts[3:])

    def test_setup_boundaries_and_slot_ids(self):
        tile = tiles()
        slots = (
            1721,
            1722,
            1723,
            1724,
            1725,
            1726,
            1762,
            1763,
            1732,
            1731,
            1733,
            1734,
            1735,
            1737,
            1736,
            1793,
            1794,
            1795,
            1796,
            1828,
        )
        events = bytes(17) + b"".join(
            struct.pack("<HHxHxH", 0x15, 10 + (i >= 9), 1, number) + bytes(4 + (i >= 9))
            for i, number in enumerate(slots)
        )
        generator.check_setup(tile, events)
        for body, offset in (
            (tile, 2928),
            (tile, 3072 + 9),
            (tile, 3072 + 11),
            (events, 293 + 5),
            (events, 293 + 8),
        ):
            wrong = bytearray(body)
            wrong[offset] ^= 1
            with self.assertRaises(ValueError):
                if body is tile:
                    generator.check_setup(wrong, events)
                else:
                    generator.check_setup(tile, wrong)


if __name__ == "__main__":
    unittest.main()
