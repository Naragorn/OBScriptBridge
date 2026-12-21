"""Verify the separate PlayGroup trial and challenge physical passage claims."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import verify_play as play

NONCE = "c" * 32
PREFIX = f"{NONCE} 452 1360 "
QUEST = "218107603"
TARGET = "unlock gold 218107603 20 218107698 218107697"
CALLS = [f"{TARGET} {s}" for s in ("0 0 0 0 0", "0 1 0 0 0", "1 1 0 1 2")]
EMPTY, SILVER, BOTH = "0 0", "0 1", "1 1"
LOCK = "512 4096 2049.755 0"
WEST = "4096 2049.755 4.71238852"


def sample(pair, pose=LOCK, *, supplies=None):
    return f"{pose} {pair} " + "0 " * 10 + (supplies or pair)


def route():
    return [
        sample(EMPTY),
        CALLS[0],
        sample(EMPTY),
        sample(SILVER, "1536 610 2074 3.14"),
        sample(SILVER),
        CALLS[1],
        sample(SILVER),
        *(sample(SILVER, f"{x} {WEST}") for x in (512, 443, 125, 25, 25)),
        sample(BOTH, "1024 610 2074 3.14"),
        sample(BOTH),
        CALLS[2],
        sample(SILVER, supplies=BOTH),
        *(sample(SILVER, f"{x} {WEST}", supplies=BOTH) for x in (512, 373, 55, -260)),
    ]


def trace(rows):
    lines = ["armed", "ready", "1 build 1871 91", "2 inspect 91"]
    for step, row in enumerate(rows, 3):
        if not row.startswith("unlock "):
            row = f"sample {step * 1000} 20 197364 {row}"
        lines.append(f"{step} {row}")
    lines.append(f"{len(rows) + 3} stop")
    return "".join(PREFIX + line + "\n" for line in lines)


def check(text):
    return play.check(text, NONCE, "452", "1360", QUEST)


class PlayTest(unittest.TestCase):
    def test_trial(self):
        self.assertEqual(list(play.expected(QUEST)), CALLS)
        rows = route()
        self.assertEqual(check(trace(rows)), 3)
        rows.insert(7, rows[7])
        rows.insert(13, sample(SILVER, "1024 610 2074 3.14"))
        rows.append(rows[-1])
        text = trace(rows).replace("4.71238852", "-1.5707964")
        # A long wait between stations is fine outside either continuous walk.
        text = text.replace("sample 3000 ", "sample 1 ")
        self.assertEqual(check(text), 3)

    def test_wrong_protocol_or_target(self):
        good = trace(route())
        for before, after in [
            ("452 1360", "452 1361"),
            ("1871 91", "66468 91"),
            ("4 unlock", "5 unlock"),
            ("3 sample 3000", "3 sample 9999"),
            ("20 197364", "20 197365"),
            ("218107698", "218107705"),
            ("218107697", "218107700"),
            (CALLS[1], CALLS[2]),
            (CALLS[2], f"{TARGET} 1 1 1 1 2"),
            (CALLS[2], f"{TARGET} 1 1 0 0 2"),
            (CALLS[2], f"{TARGET} 1 1 0 1 1"),
            ("23 stop", "24 stop"),
        ]:
            with (
                self.subTest(before=before, after=after),
                self.assertRaises(ValueError),
            ):
                self.assertIn(before, good)
                check(good.replace(before, after, 1))
        for text in [good + good, good[:-1], "", trace(route() + [CALLS[2]])]:
            with self.assertRaises(ValueError):
                check(text)

    def test_missing_observations(self):
        rows = route()
        for i in [0, 1, 2, 3, 4, 5, 6, 9, 10, 12, 13, 14, 15, 18, 19]:
            with self.subTest(i=i), self.assertRaises(ValueError):
                check(trace(rows[:i] + rows[i + 1 :]))

    def test_independent_inventory_and_switch_samples(self):
        for i, bad in [
            (0, sample(EMPTY, "512 4096 0 0")),
            (2, sample(SILVER)),
            (3, sample(SILVER, "1024 610 2074 3.14")),
            (4, sample(SILVER, "1536 610 2074 3.14")),
            (6, sample(SILVER, f"200 {WEST}")),
            (12, sample(BOTH)),
            (13, sample(SILVER)),
            (15, sample(BOTH)),
            (15, sample(SILVER)),
            (15, sample(EMPTY, supplies=BOTH)),
            (15, sample(SILVER, f"25 {WEST}", supplies=BOTH)),
            (19, sample(SILVER, f"-260 {WEST}")),
        ]:
            rows = route()
            rows[i] = bad
            with self.subTest(i=i), self.assertRaises(ValueError):
                check(trace(rows))
        # An old activation script could open the gate without the original calls.
        for i in range(10):
            rows = route()
            fields = rows[15].split()
            fields[6 + i] = "1"
            rows[15] = " ".join(fields)
            with self.subTest(index=i), self.assertRaises(ValueError):
                check(trace(rows))

    def test_physical_passage(self):
        for i, pose in [
            (7, f"228 {WEST}"),
            (9, f"-35 {WEST}"),
            (10, f"111 {WEST}"),
            (11, f"43 {WEST}"),
            (17, f"35 {WEST}"),
            (18, "55 4230 2049 4.712"),
            (18, "55 4096 2150 4.712"),
            (18, "55 4096 2049 0"),
            (18, "55 4096 nan 4.712"),
            (19, f"-220 {WEST}"),
            (19, f"-500 {WEST}"),
        ]:
            rows = route()
            rows[i] = sample(SILVER, pose, supplies=SILVER if i < 12 else BOTH)
            with self.subTest(i=i, pose=pose), self.assertRaises(ValueError):
                check(trace(rows))
        for tick in (12000, 21000):
            for delta in (-850, 850):
                with (
                    self.subTest(tick=tick, delta=delta),
                    self.assertRaises(ValueError),
                ):
                    check(
                        trace(route()).replace(
                            f"sample {tick}", f"sample {tick + delta}"
                        )
                    )

    def test_live_session(self):
        with (
            TemporaryDirectory() as work,
            patch.object(
                play.player,
                "session",
                return_value=(trace(route()), NONCE, "452", "1360", QUEST),
            ) as session,
        ):
            root = Path(work)
            token = root / "play17.txt"
            token.write_text("0" * 32 + "\n")
            with self.assertRaises(ValueError):
                play.verify(root, NONCE)
            token.write_text(NONCE + "\n")
            self.assertEqual(play.verify(root, NONCE), 3)
            session.assert_called_once_with(root, NONCE)
            session.side_effect = ValueError("invalid pose")
            with self.assertRaisesRegex(ValueError, "invalid pose"):
                play.verify(root, NONCE)
            (root / "effects16.txt").write_text(NONCE + "\n")
            session.reset_mock()
            with self.assertRaises(ValueError):
                play.verify(root, NONCE)
            session.assert_not_called()

    def test_host_session(self):
        with (
            TemporaryDirectory() as work,
            patch.object(play.verify_effects, "verify_host", return_value=6) as prior,
        ):
            root = Path(work)
            (root / "quest.txt").write_text(f"QUEST2 {NONCE} 0 {QUEST} 1465 1694\n")
            proof = root / "play.txt"
            header = f"PLAY17 {NONCE} 0 {QUEST} host"
            good = "\n".join([header, *CALLS, "PASS 3 2 1", ""])
            proof.write_text(good)
            self.assertEqual(play.verify_host(root, NONCE), 3)
            prior.assert_called_once_with(root, NONCE)
            for old, new in [
                (NONCE, "0" * 32),
                ("0 218107603 host", "10 218107603 host"),
                ("host", "native"),
                (CALLS[0], CALLS[1]),
                ("PASS 3 2 1", "PASS 3 2 0"),
            ]:
                proof.write_text(good.replace(old, new))
                with self.assertRaises(ValueError):
                    play.verify_host(root, NONCE)
            proof.write_text(good)
            prior.return_value = 5
            with self.assertRaises(ValueError):
                play.verify_host(root, NONCE)
