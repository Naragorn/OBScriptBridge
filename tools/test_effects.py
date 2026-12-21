"""Refute wrong names, duplicate commands and missing inventory evidence."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import verify_effects as effects

NONCE = "3" * 32
PREFIX = f"{NONCE} 452 1320 "
QUEST = "218107603"
ROWS = [
    "4 effect iron 218107603 20 218107714 0 0 0 0 0 0 message You need an Iron Key to open this lock.",
    "7 effect gold 218107603 20 218107712 0 1 0 0 1 0 message You need a Gold Key to open this lock.",
    "10 effect gold 218107603 20 218107712 1 1 0 0 1 0 remove 1 stop227",
    "13 effect gold 218107603 20 218107712 0 1 0 0 1 0 message You need a Gold Key to open this lock.",
    "16 effect silver 218107603 20 218107713 0 1 0 0 0 0 remove 1 stop227",
    "19 effect silver 218107603 20 218107713 0 0 0 0 0 0 message You need a Silver Key to open this lock.",
]


def trace():
    lines = ["armed", "ready", "1 build 1871 91", "2 inspect 91"]
    for i, row in enumerate(ROWS):
        supply = ["0 0", "0 1", "1 1", "1 1", "1 1", "1 1"][i]
        x = [0, 1536, 1024, 1024, 1024, 1024][i]

        def sample(step, at, row=row, x=x, supply=supply):
            counts = " ".join(row.split()[at : at + 2])
            return (
                f"{step} sample {1000 * step} 20 197364 {x} 610 2074 3.14 {counts} "
                + "0 " * 10
                + supply
            )

        lines.extend([sample(3 * i + 3, 6), row, sample(3 * i + 5, 9)])
    lines.append("21 stop")
    return "".join(PREFIX + line + "\n" for line in lines)


class EffectsTest(unittest.TestCase):
    def test_exact_effects(self):
        def check(text):
            return effects.check(text, NONCE, "452", "1320", QUEST)

        good = trace()
        self.assertEqual(check(good), 6)
        for before, after in [
            ("Iron Key", "Gold Key"),
            ("an Iron", "a Iron"),
            ("remove 1", "remove 2"),
            ("stop227", "stop198"),
            ("218107714", "218107712"),
            ("0 1 0 0 1 0 message", "0 0 0 0 0 0 message"),
            ("1 1 0 0 1 0 remove", "1 1 0 1 0 0 remove"),
            ("16 effect", "10 effect"),
            ("9 sample", "8 sample"),
            ("1536 610", "900 610"),
            ("0 0 0 0 1 1\n", "0 0 1 0 1 1\n"),
            ("452 1320", "459 1320"),
            ("11 sample 11000", "11 sample 1100"),
            ("21 stop", "20 stop"),
        ]:
            with self.subTest(before=before), self.assertRaises(ValueError):
                self.assertIn(before, good)
                check(good.replace(before, after, 1))
        for bad in [good + good, good[:-1], good.replace(PREFIX + ROWS[1] + "\n", "")]:
            with self.assertRaises(ValueError):
                check(bad)

    def test_host_evidence(self):
        with (
            TemporaryDirectory() as work,
            patch.object(effects.inventory_fixture, "verify", return_value=40) as prior,
        ):
            root = Path(work)
            (root / "quest.txt").write_text(f"QUEST2 {NONCE} 0 {QUEST} 1465 1694\n")
            path = root / "effects.txt"
            header = f"EFFECT16 {NONCE} 0 {QUEST} host"
            text = "\n".join([header, *ROWS, "PASS 6 4 2", ""])
            path.write_text(text)
            self.assertEqual(effects.verify_host(root, NONCE), 6)
            prior.assert_called_with(root, NONCE, host=True)
            for original, replacement in [
                ("host", "native"),
                ("remove 1", "remove 0"),
                (NONCE, "5" * 32),
                ("6 4 2", "6 5 1"),
            ]:
                path.write_text(text.replace(original, replacement))
                with self.assertRaises(ValueError):
                    effects.verify_host(root, NONCE)
            path.write_text(text)
            prior.return_value = 39
            with self.assertRaises(ValueError):
                effects.verify_host(root, NONCE)

    def test_live_requires_opt_in_and_world_proof(self):
        with (
            TemporaryDirectory() as work,
            patch.object(
                effects.player,
                "session",
                return_value=(trace(), NONCE, "452", "1320", QUEST),
            ) as session,
        ):
            root = Path(work)
            path = root / "effects16.txt"
            path.write_text(NONCE + "\n")
            self.assertEqual(effects.verify(root, NONCE), 6)
            session.assert_called_once_with(root, NONCE)
            path.write_text("b" * 32 + "\n")
            with self.assertRaises(ValueError):
                effects.verify(root, NONCE)
            path.write_text(NONCE + "\n")
            session.side_effect = ValueError("broken trial")
            with self.assertRaisesRegex(ValueError, "broken trial"):
                effects.verify(root, NONCE)
