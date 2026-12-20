"""Structural and negative tests with generated, private-data-free input."""

import struct
import tempfile
import unittest
from pathlib import Path

import pilot_fixture as pilot
import quest_fixture as quest


class QuestFixtureTests(unittest.TestCase):
    def setUp(self):
        self.payload = quest.encode(1465, 1694)

    def test_header_and_only_two_flat_groups(self):
        data = self.payload
        key, size, flags, form, revision = struct.unpack_from("<4s4I", data)
        self.assertEqual((key, flags, form, revision), (b"TES4", 0, 0, 0))
        cursor = 20 + size
        fields = list(pilot.fields(data[20:cursor]))
        self.assertEqual([k for k, _ in fields], [b"HEDR", b"CNAM", b"MAST", b"DATA"])
        self.assertEqual(struct.unpack("<fII", fields[0][1]), (1.0, 4, 0xED5))
        self.assertEqual(fields[-2][1], b"Oblivion.esm\0")
        self.assertEqual(fields[-1][1], bytes(8))
        for expected, fid in ((b"SCPT", 0x01000ED4), (b"QUST", 0x01000ED3)):
            tag, size, group, kind, stamp = struct.unpack_from("<4sI4sII", data, cursor)
            self.assertEqual((tag, group, kind, stamp), (b"GRUP", expected, 0, 0))
            child = struct.unpack_from("<4s4I", data, cursor + 20)
            self.assertEqual(child, (expected, size - 40, 0, fid, 0))
            cursor += size
        self.assertEqual(cursor, len(data))

    def test_only_two_clean_float_slots_and_no_executable_logic(self):
        (_, _, script), (_, _, host) = pilot.records(self.payload)
        fields = list(pilot.fields(script))
        self.assertEqual(
            [k for k, _ in fields],
            [b"EDID", b"SCHR", b"SCDA", b"SCTX", b"SLSD", b"SCVR", b"SLSD", b"SCVR"],
        )
        self.assertEqual(fields[0][1], b"OBScriptBridgeQuestScript\0")
        self.assertEqual(struct.unpack("<5I", fields[1][1]), (0, 0, 4, 1694, 1))
        self.assertEqual(fields[2][1], bytes.fromhex("1d000000"))
        self.assertEqual(
            fields[3][1].splitlines(),
            [
                b"scn OBScriptBridgeQuestScript",
                b"float dungeonmap",
                b"float dungeonmapevent",
            ],
        )
        for i, index in ((4, 1465), (6, 1694)):
            self.assertEqual(fields[i][1], struct.pack("<I20x", index))
        self.assertEqual(pilot.grid_slots(fields), (1465, 1694))
        self.assertEqual(
            list(pilot.fields(host)),
            [
                (b"EDID", b"OBScriptBridgeQuest\0"),
                (b"SCRI", struct.pack("<I", 0x01000ED4)),
                (b"DATA", b"\x01\x00"),
            ],
        )

    def test_rejects_foreign_inputs_and_swapped_ids(self):
        with self.assertRaises(ValueError):
            quest.generate(self.payload)
        for slots in ((1465, 1465), (1694, 1465), (0, 1694), (1465, 1695)):
            with self.assertRaises(ValueError):
                quest.encode(*slots)

    def test_preserves_existing_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            path = quest.write_private(out, self.payload)
            self.assertEqual(path, out / "OBScriptBridge.esp")
            self.assertEqual(path.read_bytes(), self.payload)
            with self.assertRaises(FileExistsError):
                quest.write_private(out, b"")
            self.assertEqual(path.read_bytes(), self.payload)


if __name__ == "__main__":
    unittest.main()
