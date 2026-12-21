"""Verify Ref inputs and reject mixed game, host and incomplete evidence."""

import hashlib
import struct
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import ref_fixture as fixture
from compatibility import Script

NONCE = "7" * 32
TRACE = f"""REF13 {NONCE} 480 4060090067
21234943 16
21993276 5
22053152 8
23000334 3
23000336 3
23051155 3
PASS 38
"""


class FixtureTest(unittest.TestCase):
    def test_binding_input_preserves_metadata_order(self):
        script = Script(
            code=b"code",
            local_count=4,
            declarations=((3, 1), (1, 0), (1, 0)),
            references=((b"SCRO", 0xFD112233), (b"SCRV", 1)),
        )
        words = (1, 100, 4, 3, 3, 1, 1, 0, 1, 0, 2, 0, 0xFD112233, 1, 1, 4)
        self.assertEqual(
            fixture.binding_inputs({100: script}),
            struct.pack("<16I", *words) + script.code,
        )
        with self.assertRaises(ValueError):
            fixture.binding_inputs({100: Script(error="invalid body")})

    def test_ref_fixture_rejects_an_unpinned_esp(self):
        with self.assertRaises(ValueError):
            fixture.ref_inputs(b"unexpected input")

    def test_wrong_nonce_quest_pid_or_counts(self):
        def verify(text):
            return fixture.check(text, NONCE, "480", "4060090067")

        self.assertEqual(verify(TRACE), 38)
        for old, new in [
            (NONCE, "f" * 32),
            ("480", "0"),
            ("4060090067", "4060090068"),
            ("23000334", "23000336"),
            ("21993276 5", "21993276 6"),
            ("PASS 38", "PASS 39"),
            ("\n", "\r\n"),
        ]:
            with self.subTest(field=old), self.assertRaises(ValueError):
                verify(TRACE.replace(old, new))
        for row in TRACE.splitlines(keepends=True):
            for bad in ("", row + row):
                with self.subTest(row=row), self.assertRaises(ValueError):
                    verify(TRACE.replace(row, bad))
        for bad in (TRACE + "\n", TRACE.rstrip()):
            with self.assertRaises(ValueError):
                verify(bad)

    def test_check_pinned_input_and_quest_anchor(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "refs.bin").write_bytes(b"test")
            (root / "refs.txt").write_bytes(TRACE.encode("ascii"))
            quest = f"QUEST2 {NONCE} 480 4060090067 1465 1694\n"
            (root / "quest.txt").write_bytes(quest.encode("ascii"))
            digest = hashlib.sha256(b"test").hexdigest()
            with (
                patch.object(fixture, "DIGEST", digest),
                patch.object(fixture.verify_quest, "verify") as anchor,
            ):
                self.assertEqual(fixture.verify(root, NONCE), 38)
                anchor.assert_called_once_with(root, NONCE, host=False)
                host_quest = quest.replace(" 480 ", " 0 ")
                (root / "quest.txt").write_bytes(host_quest.encode("ascii"))
                with self.assertRaises(ValueError):
                    fixture.verify(root, NONCE, host=True)
                anchor.assert_called_with(root, NONCE, host=True)
                host = TRACE.replace(" 480 ", " 0 ")
                (root / "refs.txt").write_bytes(host.encode("ascii"))
                self.assertEqual(fixture.verify(root, NONCE, host=True), 38)
                (root / "refs.bin").write_bytes(b"changed")
                with self.assertRaises(ValueError):
                    fixture.verify(root, NONCE, host=True)
                (root / "refs.bin").write_bytes(b"test")
                anchor.side_effect = ValueError("quest mismatch")
                with self.assertRaisesRegex(ValueError, "quest mismatch"):
                    fixture.verify(root, NONCE)
