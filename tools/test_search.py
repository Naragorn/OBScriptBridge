import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import verify_search as search


class SearchTest(unittest.TestCase):
    def test_order_and_identity(self):
        prefix = 0x0D000000
        quest = prefix | 0xED3
        button = prefix | 0xF32
        gate = prefix | 0xF31
        line = f"{button} 141495 {button} 141495 {gate} 124837"
        self.assertEqual(search.check(line, quest), 2)
        for bad in [
            f"{button} 141495 {gate} 124837",
            f"{button} 141495 {button} 141495 {button} 141495 {gate} 124837",
            f"{button} 141495 {gate + 3} 124837 {gate} 124837",
            line.replace(str(gate), str(gate + 3)),
            line.replace("141495", "124837"),
            line.replace(str(button), str(gate)),
            line + " 0 0",
            line[:-1],
            "",
            line.replace("141495", "0"),
        ]:
            with self.assertRaises(ValueError):
                search.check(bad, quest)

    def test_require_the_matching_session(self):
        nonce = "f" * 32
        line = "218107698 141495 218107698 141495 218107697 124837"
        with (
            TemporaryDirectory() as work,
            patch.object(search, "digest"),
            patch.object(search.verify_play, "verify", return_value=3),
            patch.object(
                search.verify_play.player,
                "session",
                return_value=("", nonce, "456", "1360", "218107603"),
            ),
        ):
            root = Path(work)
            (root / "search.bin").write_bytes(b"fixture")
            (root / "quest.txt").write_text(f"QUEST2 {nonce} 456 218107603 1465 1694\n")
            trace = root / "search.txt"
            proof = f"SEARCH18 {nonce} 456 1360 218107603\n{line}\n"
            trace.write_text(proof)
            self.assertEqual(search.verify(root, nonce), 1)
            for bad in [
                proof.replace("1360", "1361"),
                proof.replace("456", "0"),
                proof.replace(nonce, "e" * 32),
                proof + proof,
                proof[:-1],
            ]:
                trace.write_text(bad)
                with self.assertRaises(ValueError):
                    search.verify(root, nonce)

    def test_bad_esp(self):
        with self.assertRaises(ValueError):
            search.extract(b"wrong")

    def test_bad_digest(self):
        with self.assertRaises(ValueError):
            search.digest(bytes(488))
