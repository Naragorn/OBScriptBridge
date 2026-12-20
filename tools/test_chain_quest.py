"""Check both sparse quest variants without loading the local mod."""

import struct
import unittest

import pilot_fixture as pilot
import quest_fixture as quest

EXPECTED = (
    (1465, "dungeonmap"),
    (1673, "dungeonmapheight"),
    (1694, "dungeonmapevent"),
    (1476, "tunnelx"),
    (1477, "tunnely"),
    (1478, "tunneldirection"),
    (1479, "roomx"),
    (1480, "roomy"),
    (1481, "roomdirection"),
    (1819, "ini_outpost_tunnel_alcove"),
    (1735, "id_dungeon_alcove"),
    (1736, "id_dungeon_empty"),
    (1737, "id_dungeon_alcove_secret"),
)


class TestChainQuest(unittest.TestCase):
    def test_sparse_locals_and_no_logic(self):
        esp = quest.encode(1465, 1694, chain=True)
        (_, fid, script), (_, qid, host) = pilot.records(esp)
        self.assertEqual((fid, qid), (pilot.QUEST_SCRIPT, pilot.QUEST))
        self.assertEqual(host, list(pilot.records(quest.encode(1465, 1694)))[1][2])
        rows = list(pilot.fields(script))
        self.assertEqual(len(rows), 4 + 2 * len(EXPECTED))
        self.assertEqual(struct.unpack("<5I", rows[1][1]), (0, 0, 4, 1819, 1))
        self.assertEqual(rows[2], (b"SCDA", struct.pack("<HH", 0x1D, 0)))
        source = ["scn OBScriptBridgeQuestScript"]
        for i, (index, name) in enumerate(EXPECTED):
            kind = int(i >= 9)
            source.append(("short " if kind else "float ") + name)
            self.assertEqual(
                rows[4 + 2 * i], (b"SLSD", struct.pack("<I12xB7x", index, kind))
            )
            self.assertEqual(rows[5 + 2 * i], (b"SCVR", name.encode() + b"\0"))
        self.assertEqual(rows[3][1].decode("ascii").splitlines(), source)
        with self.assertRaises(ValueError):
            quest.encode(1694, 1465, chain=True)
        with self.assertRaises(ValueError):
            quest.generate(esp, chain=True)

    def test_storage_and_chain_are_independent(self):
        original = quest.encode(1465, 1694, chain=True)
        combined = quest.with_storage(original)
        self.assertEqual(
            list(pilot.records(combined))[::2], list(pilot.records(original))
        )
        self.assertEqual(
            list(pilot.records(combined))[1::2],
            list(pilot.records(quest.with_storage(quest.encode(1465, 1694))))[1::2],
        )
        with self.assertRaises(ValueError):
            quest.with_storage(original[:-1])
