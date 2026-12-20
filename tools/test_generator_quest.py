"""Validate generator quest metadata and independence from earlier fixtures."""

import struct
import unittest

import pilot_fixture as pilot
import quest_fixture as quest

IDS = (
    1465,
    1673,
    1694,
    1476,
    1477,
    1478,
    1479,
    1480,
    1481,
    1819,
    1735,
    1736,
    1737,
    1674,
    1675,
    1676,
    1706,
    1677,
    1678,
    58,
    1483,
    1679,
    1680,
    1687,
    1688,
    1695,
    1696,
    1697,
    1698,
    1699,
    1700,
    1701,
    1708,
    1709,
    1710,
    1711,
    1714,
    1715,
    1716,
    1721,
    1722,
    1723,
    1724,
    1725,
    1726,
    1731,
    1732,
    1733,
    1734,
    1740,
    1741,
    1742,
    1747,
    1748,
    1762,
    1763,
    1793,
    1794,
    1795,
    1796,
    1818,
    1828,
    1739,
)
ARRAYS = {
    1465,
    1673,
    1694,
    1476,
    1477,
    1478,
    1479,
    1480,
    1481,
    1674,
    1675,
    1676,
    1706,
    1677,
    1678,
}


class TestGeneratorQuest(unittest.TestCase):
    def test_exact_generator_layout(self):
        esp = quest.encode(1465, 1694, generator=True)
        (_, fid, script), (_, qid, host) = pilot.records(esp)
        self.assertEqual((fid, qid), (pilot.QUEST_SCRIPT, pilot.QUEST))
        chain = list(pilot.records(quest.encode(1465, 1694, chain=True)))
        self.assertEqual(host, chain[1][2])
        rows = list(pilot.fields(script))
        self.assertEqual(rows[4:30], list(pilot.fields(chain[0][2]))[4:])
        self.assertEqual(len(rows), 4 + 2 * len(IDS))
        self.assertEqual(struct.unpack("<5I", rows[1][1]), (0, 0, 4, 1828, 1))
        self.assertEqual(rows[2], (b"SCDA", struct.pack("<HH", 0x1D, 0)))
        source = rows[3][1].decode("ascii").splitlines()
        self.assertEqual(len(source), len(IDS) + 1)
        names = {}
        for i, index in enumerate(IDS):
            kind = int(index not in ARRAYS)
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
        self.assertEqual(len(set(names.values())), len(IDS))
        self.assertEqual(names[58], "ini_debug")
        self.assertEqual(names[1674], "outposttileid")
        self.assertEqual(names[1706], "dungeongates")
        self.assertEqual(names[1828], "id_dungeon_reserved")
        self.assertEqual(names[1739], "dungeondoorwaystotal")
        self.assertEqual(quest.encode(1465, 1694, chain=True, generator=True), esp)
        with self.assertRaises(ValueError):
            quest.encode(1694, 1465, generator=True)
        with self.assertRaises(ValueError):
            quest.generate(esp, generator=True)

    def test_preserve_generator_when_adding_storage(self):
        esp = quest.encode(1465, 1694, generator=True)
        records = list(pilot.records(quest.with_storage(esp)))
        self.assertEqual(records[::2], list(pilot.records(esp)))
        base = quest.with_storage(quest.encode(1465, 1694))
        self.assertEqual(records[1::2], list(pilot.records(base))[1::2])
        with self.assertRaises(ValueError):
            quest.with_storage(esp.replace(b"outposttileid", b"outposttileix"))
