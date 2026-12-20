"""Check the Phase 6 quest and the exact slot contract with the native adapter."""

import struct
import unittest

import generator_fixture
import pilot_fixture as pilot
import quest_fixture as quest
import rooms_slots

EXTRA = (1797, *range(1743, 1747), *range(1778, 1791), *range(1820, 1828), 1905)


class TestRoomsQuest(unittest.TestCase):
    def test_exact_layout(self):
        esp = quest.encode(1465, 1694, rooms=True)
        (_, script_id, script), (_, quest_id, host) = pilot.records(esp)
        self.assertEqual((script_id, quest_id), (pilot.QUEST_SCRIPT, pilot.QUEST))
        old = list(pilot.records(quest.encode(1465, 1694, generator=True)))
        self.assertEqual(host, old[1][2])
        rows = list(pilot.fields(script))
        old_rows = list(pilot.fields(old[0][2]))
        self.assertEqual(rows[1], (b"SCHR", struct.pack("<5I", 0, 0, 4, 1905, 1)))
        self.assertEqual(rows[2], (b"SCDA", struct.pack("<HH", 0x1D, 0)))
        self.assertEqual(rows[4:130], old_rows[4:])
        self.assertEqual(len(rows), 4 + 90 * 2)
        self.assertEqual(rooms_slots.SLOTS[:63], generator_fixture.SLOTS)
        source = rows[3][1].decode("ascii").splitlines()
        self.assertEqual(len(source), 91)
        names = {}
        for i, index in enumerate(EXTRA, start=63):
            kind = int(index != 1797)
            self.assertEqual(
                rows[4 + 2 * i], (b"SLSD", struct.pack("<I12xB7x", index, kind))
            )
            tag, raw = rows[5 + 2 * i]
            self.assertEqual(tag, b"SCVR")
            self.assertTrue(raw.endswith(b"\0"))
            names[index] = raw[:-1].decode("ascii")
            self.assertEqual(
                source[i + 1], ("short " if kind else "float ") + names[index]
            )
        self.assertEqual(names[1797], "dungeoneventdifficulties")
        self.assertEqual(names[1743], "currentgateroomx")
        self.assertEqual(names[1778], "currentoutpostdifficulty")
        self.assertEqual(names[1827], "ini_outpost_gold_enemies_max")
        self.assertEqual(names[1905], "ini_outpost_deco_clutter_treasure")
        self.assertEqual(
            quest.encode(1465, 1694, rooms=True, generator=True, chain=True), esp
        )
        with self.assertRaises(ValueError):
            quest.encode(1694, 1465, rooms=True)
        with self.assertRaises(ValueError):
            quest.generate(esp, rooms=True)

    def test_check_aliases_and_types(self):
        esp = quest.encode(1465, 1694, rooms=True)
        rows = list(pilot.fields(next(iter(pilot.records(esp)))[2]))
        rooms_slots.check_slots(rows)
        for index, kind in ((1797, 1), (1743, 0), (1905, 0)):
            changed = rows.copy()
            changed[130 + 2 * EXTRA.index(index)] = (
                b"SLSD",
                struct.pack("<I12xB7x", index, kind),
            )
            with self.assertRaises(ValueError):
                rooms_slots.check_slots(changed)
        alias = [(b"SLSD", struct.pack("<I12xB7x", 1904, 1)), rows[-1]]
        for bad in (rows[:-2], rows + rows[-2:], rows + alias, rows[:-1] + [rows[131]]):
            with self.assertRaises(ValueError):
                rooms_slots.check_slots(bad)

    def test_independent_storage_quest(self):
        esp = quest.encode(1465, 1694, rooms=True)
        rows = list(pilot.records(quest.with_storage(esp)))
        self.assertEqual(rows[::2], list(pilot.records(esp)))
        old = quest.with_storage(quest.encode(1465, 1694))
        self.assertEqual(rows[1::2], list(pilot.records(old))[1::2])
        with self.assertRaises(ValueError):
            quest.with_storage(esp.replace(b"currentgateroomx", b"currentgateroomy"))
