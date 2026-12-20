"""Refute wrong function links, caller metadata and mixed room inputs."""

import struct
import unittest

import pilot_fixture as pilot
import rooms_fixture as rooms


def script(variables, refs, code):
    return [
        (b"SCHR", struct.pack("<5I", 0, len(refs), len(code), variables, 0)),
        (b"SCDA", code),
        *((b"SCRO", struct.pack("<I", form)) for form in refs),
    ]


class RoomFixtureTest(unittest.TestCase):
    def test_reject_foreign_input_or_ambiguous_scripts(self):
        with self.assertRaisesRegex(ValueError, "5.0.7"):
            rooms.extract(b"other esp")
        row = ("SCPT", rooms.FRONT, b"")
        for bad in ([row], [row, row], [("QUST", rooms.FRONT, b"")]):
            with self.assertRaises(ValueError):
                rooms.select(bad)

    def test_position_requires_quest_at_second_reference(self):
        body = b"P" * 1154
        refs = (0x0150C66F, pilot.QUEST, 0x0151AA8A, 0x0150C670, 0x0150C671)
        fields = script(18, refs, body)
        expected = struct.pack("<9I", 0x0150CD46, 18, 5, 1154, *refs) + body
        self.assertEqual(rooms.section(rooms.POSITION, fields), expected)
        for wrong in (
            script(17, refs, body),
            script(18, refs, body[1:]),
            script(18, refs[1:] + refs[:1], body),
            script(18, refs[:-1], body),
            fields[:3] + [(b"SCRV", fields[3][1])] + fields[4:],
            [*fields, fields[-1]],
        ):
            with self.assertRaises(ValueError):
                rooms.section(rooms.POSITION, wrong)

    def test_actor_call_links_to_treasure_helper(self):
        body = bytes(1535)
        refs = (pilot.QUEST, 0x01528D3E)
        encoded = rooms.section(rooms.ACTORS, script(27, refs, body))
        self.assertEqual(
            encoded, struct.pack("<6I", 0x015203C1, 27, 2, 1535, *refs) + body
        )
        with self.assertRaises(ValueError):
            rooms.section(rooms.ACTORS, script(27, (pilot.QUEST, 0x0152DF52), body))

    def test_order_and_complete_unmodified_sections(self):
        order = (
            0x0150C66D,
            0x0150C66E,
            0x0150C66F,
            0x0150C670,
            0x0150C671,
            0x0150CD46,
            0x0150D41D,
            0x0151AA8A,
            0x015203C1,
            0x01528D3E,
            0x0152DF52,
        )
        records = {}
        for index, form in enumerate(reversed(order)):
            variables, size, links = rooms.SCRIPTS[form]
            records[form] = script(variables, links, bytes([index]) * size)
        data = rooms.encode(records)
        self.assertEqual(len(data), 8007)
        self.assertEqual(struct.unpack_from("<4sI", data), (b"MOG6", 11))
        pos = 8
        for expected in order:
            form, variables, refs, size = struct.unpack_from("<4I", data, pos)
            self.assertEqual(form, expected)
            self.assertEqual((variables, size), rooms.SCRIPTS[form][:2])
            pos += 16
            self.assertEqual(
                struct.unpack_from(f"<{refs}I", data, pos), rooms.SCRIPTS[form][2]
            )
            pos += 4 * refs
            self.assertEqual(
                data[pos : pos + size], pilot.single(records[form], b"SCDA")
            )
            pos += size
        self.assertEqual(pos, len(data))


if __name__ == "__main__":
    unittest.main()
