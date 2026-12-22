"""Verify the four activation events and reject forged or incomplete trials."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import test_play as fixture
import verify_activate as activate
from test_play import BOTH, NONCE, PREFIX, QUEST, SILVER, WEST, sample

HEX = activate.PATH.hex()
TARGET = f"activate 218107603 20 218107698 218107697 218107712 141495 1 {HEX}"
CALLS = [
    f"{TARGET} {row}"
    for row in (
        "0 0 0 0 0 0 0 message",
        "0 1 0 1 0 0 0 message",
        "1 1 0 1 0 1 2 remove",
        "0 1 0 1 1 1 0 idle",
    )
]
SEARCH = "218107698 141495 218107698 141495 218107697 124837"


def route():
    rows = fixture.route()
    for i, call in zip((1, 5, 14), CALLS, strict=False):
        rows[i] = call
    # Repeat at the switch, before the walk through the gate.
    rows[16:16] = [CALLS[3], sample(SILVER, supplies=BOTH)]
    return rows


def trace(rows):
    lines = ["armed", "ready", "1 build 1871 91", "2 inspect 91"]
    for step, row in enumerate(rows, 3):
        if not row.startswith("activate "):
            row = f"sample {step * 1000} 20 197364 {row}"
        lines.append(f"{step} {row}")
    lines.append(f"{len(rows) + 3} stop")
    return "".join(PREFIX + line + "\n" for line in lines)


def check(text):
    return activate.check(text, NONCE, "452", "1360", QUEST)


class ActivateTest(unittest.TestCase):
    def test_trial(self):
        self.assertEqual(list(activate.expected(QUEST)), CALLS)
        self.assertEqual(check(trace(route())), 4)

    def test_wrong_event_result(self):
        good = trace(route())
        for before, after in [
            (CALLS[0], CALLS[1]),
            (CALLS[3], CALLS[0]),
            (CALLS[3], f"{TARGET} 0 1 0 1 1 1 0 message"),
            (CALLS[3], f"{TARGET} 0 1 0 1 1 1 2 idle"),
            (CALLS[2], f"{TARGET} 1 1 1 1 0 1 2 remove"),
            (CALLS[2], f"{TARGET} 1 1 0 1 0 0 2 remove"),
            # A silver key, a second comparison or the stock model.
            (CALLS[2], CALLS[2].replace("218107712", "218107713")),
            (CALLS[2], CALLS[2].replace("141495 1", "141495 2")),
            (CALLS[1], CALLS[1].replace(HEX, b"ARSwitch01.NIF".hex())),
            ("4 activate", "4 unlock"),
        ]:
            with (
                self.subTest(before=before, after=after),
                self.assertRaises(ValueError),
            ):
                self.assertIn(before, good)
                check(good.replace(before, after, 1))

    def test_every_event_and_its_samples_are_required(self):
        rows = route()
        for i in (0, 1, 2, 5, 6, 14, 15, 16, 17, 21):
            with self.subTest(i=i), self.assertRaises(ValueError):
                check(trace(rows[:i] + rows[i + 1 :]))
        with self.assertRaises(ValueError):
            check(trace(fixture.route()))
        with self.assertRaises(ValueError):
            check(trace(route() + [CALLS[3]]))

    def test_require_the_blocked_walk_before_opening(self):
        rows = route()
        # Keep pickup and both samples at the lock. Drop only the closed walk.
        with self.assertRaisesRegex(ValueError, "blocked approach"):
            check(trace(rows[:7] + rows[12:]))
        rows[0] = sample("0 0", supplies="1 0")
        with self.assertRaisesRegex(ValueError, "idle trial"):
            check(trace(rows))

    def test_passage_only_before_the_repeat_is_not_enough(self):
        rows = route()
        walk = rows[18:]
        early = rows[:16] + walk + [rows[15]] + rows[16:18]
        with self.assertRaisesRegex(ValueError, "passage"):
            check(trace(early))

    def test_state_and_passage_after_the_repeat(self):
        for i, bad in [
            (15, sample(BOTH)),
            (17, sample("0 0", supplies=BOTH)),
            (17, sample(BOTH)),
            (21, sample(SILVER, f"-220 {WEST}", supplies=BOTH)),
        ]:
            rows = route()
            rows[i] = bad
            with self.subTest(i=i), self.assertRaises(ValueError):
                check(trace(rows))
        # The attached private script keeps its own latch and counters.
        for i in range(10):
            rows = route()
            fields = rows[17].split()
            fields[6 + i] = "1"
            rows[17] = " ".join(fields)
            with self.subTest(index=i), self.assertRaises(ValueError):
                check(trace(rows))

    def test_live_session(self):
        with (
            TemporaryDirectory() as work,
            patch.object(activate, "digest"),
            patch.object(
                activate.play.player,
                "session",
                return_value=(trace(route()), NONCE, "452", "1360", QUEST),
            ),
            patch.object(
                activate.verify_search, "evidence", return_value=1
            ) as searched,
        ):
            root = Path(work)
            (root / "activate.bin").write_bytes(b"fixture")
            token = root / "activate19.txt"
            with self.assertRaises(OSError):
                activate.verify(root, NONCE)
            token.write_text("0" * 32 + "\n")
            with self.assertRaises(ValueError):
                activate.verify(root, NONCE)
            token.write_text(NONCE + "\n")
            self.assertEqual(activate.verify(root, NONCE), 4)
            searched.assert_called_once_with(root, NONCE, False)
            searched.return_value = 0
            with self.assertRaises(ValueError):
                activate.verify(root, NONCE)
            searched.return_value = 1
            for name in ("effects16.txt", "play17.txt"):
                (root / name).write_text(NONCE + "\n")
                with self.assertRaises(ValueError):
                    activate.verify(root, NONCE)
                (root / name).unlink()

    def test_host_session(self):
        with (
            TemporaryDirectory() as work,
            patch.object(activate, "digest"),
            patch.object(
                activate.verify_search, "verify_host", return_value=1
            ) as prior,
        ):
            root = Path(work)
            (root / "activate.bin").write_bytes(b"fixture")
            (root / "quest.txt").write_text(f"QUEST2 {NONCE} 0 {QUEST} 1465 1694\n")
            proof = root / "activate.txt"
            header = f"ACTIVATE19 {NONCE} 0 {QUEST} host"
            good = "\n".join([header, *CALLS, f"search {SEARCH}", "PASS 4 2 1 1", ""])
            proof.write_text(good)
            self.assertEqual(activate.verify_host(root, NONCE), 4)
            for old, new in [
                (NONCE, "0" * 32),
                ("host", "native"),
                (CALLS[3], CALLS[0]),
                (SEARCH, SEARCH.replace("124837", "141495")),
                ("PASS 4 2 1 1", "PASS 4 2 1 0"),
            ]:
                proof.write_text(good.replace(old, new))
                with self.subTest(old=old), self.assertRaises(ValueError):
                    activate.verify_host(root, NONCE)
            proof.write_text(good)
            prior.return_value = 0
            with self.assertRaises(ValueError):
                activate.verify_host(root, NONCE)

    def test_bad_source(self):
        with self.assertRaises(ValueError):
            activate.extract(b"wrong")
        with self.assertRaises(ValueError):
            activate.digest(bytes(486))
