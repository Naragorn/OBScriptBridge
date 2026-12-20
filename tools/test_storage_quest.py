import struct
import unittest

import pilot_fixture as pilot
import quest_fixture as quest


class TestStorage(unittest.TestCase):
    def test_storage_quest(self):
        old = quest.encode(1465, 1694)
        new = quest.with_storage(old)
        self.assertEqual(struct.unpack_from("<II", new, 30), (6, 0xED7))

        def forms(data):
            return {
                form: (tag, list(pilot.fields(body)))
                for tag, form, body in pilot.records(data)
            }

        before, after = forms(old), forms(new)
        self.assertEqual(len(after), 4)
        for key in before:
            self.assertEqual(before[key], after[key])
        self.assertEqual(
            after[0x01000ED5],
            (
                "QUST",
                [
                    (b"EDID", b"OBScriptBridgeStorage\0"),
                    (b"SCRI", struct.pack("<I", 0x01000ED6)),
                    (b"DATA", b"\x01\0"),
                ],
            ),
        )
        name, fields = after[0x01000ED6]
        self.assertEqual(name, "SCPT")
        self.assertEqual(
            struct.unpack("<5I", pilot.single(fields, b"SCHR")), (0, 0, 4, 1806, 1)
        )
        self.assertEqual(pilot.single(fields, b"SCDA"), struct.pack("<HH", 29, 0))
        self.assertEqual(len(fields), 4 + 2 * 1806)
        for n in range(1, 1807):
            self.assertEqual(fields[2 + 2 * n], (b"SLSD", struct.pack("<I20x", n)))
            self.assertEqual(fields[3 + 2 * n], (b"SCVR", f"v{n}\0".encode()))
        with self.assertRaises(ValueError):
            quest.with_storage(new)
