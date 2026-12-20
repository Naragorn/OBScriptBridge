"""Both engines must agree even when their independent array IDs differ."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import compare_live
from test_verify_quest import NONCE, QUEST

CLASSIC = """classic-live-v1 pid=904
clear A B 28 29 0 11 12 0 0 1
terrain A B 28 29 0 11 12 7.5 0 0
replace C B 28 29 0 13 12 7.5 0 1
event A B 29 29 0 11 12 7.5 -2.25 0
replaceEvent A C 29 29 0 11 13 7.5 -2.25 1
smaller S B 29 29 0 14 12 7.5 -2.25 1
first A B 29 29 1 11 12 7.5 -2.25 0
both C B 29 29 1 13 12 7.5 -2.25 1
second A B 29 28 2 11 12 7.5 -2.25 0
both2 A C 29 28 2 11 13 7.5 -2.25 1
cleared A B 29 28 2 11 12 0 0 1
recheck A B 28 29 0 11 12 0 0 1
restored=1 ok=1
"""


class LiveTest(unittest.TestCase):
    def test_identical_bindings_across_different_handle_spaces(self):
        self.assertEqual(compare_live.rows(CLASSIC, QUEST, 904), 12)
        for old, new in ((" 11 ", " 209 "), (" 12 ", " 77 ")):
            self.assertEqual(
                compare_live.rows(CLASSIC.replace(old, new), QUEST, 904), 12
            )

    def test_reject_classic_identity_mutations_bounds_and_stale_slots(self):
        for old, new in (
            ("pid=904", "pid=905"),
            ("clear A B", "clear B A"),
            ("event A B", "replace A B"),
            (" 13 ", " 11 "),
            (" 11 ", " 0 "),
            (" 11 ", " 4294967295 "),
            (" 11 ", " 011 "),
            (" 11 ", " 4294967296 "),
            ("smaller S B 29 29 0 14", "smaller S B 29 29 0 13"),
            ("-2.25", "-2.24"),
            ("7.5", "1"),
            ("second A B 29 28 2", "second A B 29 29 1"),
            ("11 12 0 0 1", "11 12 0 0 0"),
            ("cleared A B 29 28 2 11 12 0 0", "cleared A B 29 28 2 11 12 7.5 0"),
            ("both2 A C 29 28 2 11 13", "both2 A C 29 28 2 11 14"),
            ("restored=1", "restored=0"),
            ("ok=1\n", "ok=1\nextra\n"),
            ("ok=1\n", "ok=1"),
        ):
            with self.subTest(old=old), self.assertRaises(ValueError):
                compare_live.rows(CLASSIC.replace(old, new), QUEST, 904)

    def test_reject_changed_game_return_or_root_binding(self):
        for old, new in (
            ("first 19 29", "first 37 29"),
            (" 2 0 2 4 2", " 2 1 2 4 2"),
            ("both2", "both"),
            ("29 28 2", "29 29 2"),
        ):
            with self.subTest(old=old), self.assertRaises(ValueError):
                compare_live.rows(CLASSIC, QUEST.replace(old, new), 904)

    def test_full_verification_is_required(self):
        with TemporaryDirectory() as tmp:
            directory = Path(tmp)
            (directory / "MooClassicLive.txt").write_bytes(
                CLASSIC.replace("\n", "\r\n").encode()
            )
            (directory / "quest.txt").write_bytes(QUEST.encode())
            with (
                patch(
                    "compare_live.compare_classic.compare", return_value=4935
                ) as classic,
                patch("compare_live.verify_quest.verify", return_value=4935) as game,
            ):
                self.assertEqual(
                    compare_live.compare(directory, directory, 904, NONCE), 12
                )
                classic.assert_called_once_with(
                    directory / "MooClassicResults.txt",
                    directory,
                    classic_pid=904,
                    nonce=NONCE,
                )
                game.assert_called_once_with(directory, NONCE)
                game.side_effect = ValueError("native mismatch")
                with self.assertRaisesRegex(ValueError, "native mismatch"):
                    compare_live.compare(directory, directory, 904, NONCE)


if __name__ == "__main__":
    unittest.main()
