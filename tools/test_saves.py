"""Verify nine presses across two saves and reject forged or missing loads."""

import re
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import test_press
import verify_saves as saves
from test_activate import CALLS
from test_play import BOTH, EMPTY, NONCE, PREFIX, QUEST, SILVER, WEST
from test_play import sample as closed_sample

COLD = "b" * 32
COLD_PREFIX = f"{COLD} 456 1360 "
MESSAGE, _, REMOVE, IDLE = CALLS
LOCK = "512 4096 2049.755 0"
OUTSIDE = "position 12 8 17 0"
CLOSED = closed_sample(BOTH)


def opened(pose=LOCK, pair=SILVER, latch=1):
    return f"{pose} {pair} {latch} " + "0 " * 9 + BOTH


def passage(*past):
    return [opened(f"{x} {WEST}") for x in (512, 373, 55, -260, *past)]


def blocked():
    return [closed_sample(BOTH, f"{x} {WEST}") for x in (512, 125, 25, 25, 25)]


# Row numbers used below: presses at 1, 3, 8, 10, 23, 25 and 32, load A at 16
# and load B at 31.
def first():
    return [
        closed_sample(EMPTY),
        MESSAGE,
        closed_sample(EMPTY),
        MESSAGE,
        closed_sample(EMPTY),
        closed_sample(SILVER, "1536 610 2074 3.14"),
        closed_sample(BOTH, "1024 610 2074 3.14"),
        CLOSED,
        REMOVE,
        opened(),
        IDLE,
        opened(),
        *passage(),
        CLOSED,
        *blocked(),
        CLOSED,
        REMOVE,
        opened(),
        IDLE,
        opened(),
        *passage(),
        opened(),
        IDLE,
        opened(),
    ]


# Presses at 1 and 9, the visit outside at 7.
def second():
    return [
        opened(),
        IDLE,
        opened(),
        *passage(),
        OUTSIDE,
        opened(),
        IDLE,
        opened(),
    ]


def trace(rows, prefix=PREFIX):
    lines = test_press.trace(rows).replace(PREFIX, prefix)
    return re.sub(r"sample (\d+) 20 197364 position ", r"position \1 20 143789 ", lines)


def warm(rows):
    return saves.warm(trace(rows), NONCE, "452", "1360", QUEST)


def cold(rows, saved=None):
    saved = saved or warm(first())
    return saves.cold(saved, trace(rows, COLD_PREFIX), COLD, "456", "1360", QUEST)


def replaced(rows, changes):
    rows = list(rows)
    for i, row in changes.items():
        rows[i] = row
    return rows


class TraceTest(unittest.TestCase):
    def rejected(self, check, rows, reason=""):
        with self.assertRaisesRegex(ValueError, reason):
            check(rows)

    def test_trial(self):
        self.assertEqual(warm(first()).reading.x, 512)
        self.assertIsNone(cold(second()))
        self.assertEqual(saves.CASES, 9)

    def test_presses_of_a_latch_outside_the_save(self):
        # A latch in process memory stays set after load A.
        latched = f"{IDLE.rsplit(' ', 8)[0]} 1 1 1 1 1 1 0 idle"
        for row in (IDLE, latched, MESSAGE, CALLS[1]):
            self.rejected(warm, replaced(first(), {23: row}), "Unexpected press")
        # A fresh latch after the cold start asks for a key again.
        for i in (1, 9):
            for row in (MESSAGE, CALLS[1], REMOVE):
                self.rejected(cold, replaced(second(), {i: row}), "Unexpected press")

    def test_every_press_result(self):
        rows = first()
        presses = [i for i, row in enumerate(rows) if row.startswith("activate")]
        self.assertEqual(presses, [1, 3, 8, 10, 23, 25, 32])
        for i in presses:
            for row in {MESSAGE, CALLS[1], REMOVE, IDLE} - {rows[i]}:
                with self.subTest(i=i, row=row[-20:]):
                    self.rejected(warm, replaced(rows, {i: row}), "Unexpected press")
            self.rejected(warm, rows[:i] + rows[i + 1 :])
            self.rejected(warm, rows[: i + 1] + rows[i:])
        self.rejected(warm, [*rows, IDLE, opened()], "extra press")
        self.rejected(cold, [*second(), IDLE, opened()], "extra press")
        self.rejected(cold, second()[:-2])

    def test_every_sample_agrees_with_the_presses(self):
        # Change one state field of one sample. The whole state is determined.
        for check, rows in ((warm, first()), (cold, second())):
            for i, row in enumerate(rows):
                if row.startswith(("activate", "position")):
                    continue
                for field in range(4, 18):
                    values = row.split()
                    values[field] = str(1 - int(values[field]))
                    with self.subTest(check=check.__name__, i=i, field=field):
                        self.rejected(check, replaced(rows, {i: " ".join(values)}))

    def test_required_samples(self):
        for i in (0, 2, 4, 5, 6, 7, 9, 11, 15, 16, 22, 24, 26, 30, 31, 33):
            rows = first()
            with self.subTest(i=i):
                self.rejected(warm, rows[:i] + rows[i + 1 :])
        for i in (0, 2, 6, 7, 8, 10):
            rows = second()
            with self.subTest(cold=i):
                self.rejected(cold, rows[:i] + rows[i + 1 :])

    def test_supplies_in_order(self):
        rows = first()
        silver, gold = rows[5:7]
        self.rejected(warm, replaced(rows, {5: gold, 6: silver}))
        self.rejected(
            warm, replaced(rows, {5: closed_sample("1 0", "1024 512 2074 0")})
        )
        for i, pair, pose in (
            (5, SILVER, "1024 610 2074 0"),
            (6, BOTH, "1536 610 2074 0"),
        ):
            bad = closed_sample(pair, pose)
            self.rejected(warm, replaced(rows, {i: bad}), "supply approach")
        keyless = [*rows[:6], closed_sample(SILVER), *rows[8:]]
        self.rejected(warm, keyless, "Missing both keys")
        self.rejected(warm, rows[:5] + rows[7:], "Missing key pickup")
        # A key taken before press 2 contradicts its zero counts.
        early = [*rows[:3], silver, closed_sample(SILVER), *rows[3:]]
        self.rejected(warm, early, "disagree")

    def test_presses_only_at_the_lock(self):
        poses = ("512 3900 2049 0", "512 4096 2049 3.14", "512 4096 2200 0")
        for i in (0, 2, 4, 7, 9, 11, 22, 24, 26, 31, 33):
            for pose in poses:
                bad = " ".join([pose, *first()[i].split()[4:]])
                with self.subTest(i=i, pose=pose):
                    self.rejected(warm, replaced(first(), {i: bad}))
        for i in (0, 2, 8, 10):
            for pose in poses:
                with self.subTest(cold=i, pose=pose):
                    self.rejected(cold, replaced(second(), {i: opened(pose)}))

    def test_missing_loads(self):
        rows = first()
        # Without load A the gate stays open and the keys stay spent.
        self.rejected(warm, rows[:16] + [opened()] + rows[17:])
        self.rejected(warm, rows[:16] + rows[22:])
        # Load A before the player left, or without the walk through the gate.
        self.rejected(warm, rows[:12] + rows[16:], "one return")
        self.rejected(warm, rows[:15] + rows[16:], "one return")
        # Without load B the player is still beyond the gate, or never left.
        self.rejected(warm, rows[:31] + rows[32:], "lock approach")
        self.rejected(warm, rows[:27] + rows[31:], "one return")
        # Walking back instead of loading, and a second unrecorded load.
        back = [opened(f"{x} 4096 2049.755 1.57") for x in (55, 373)]
        self.rejected(warm, rows[:31] + back + rows[31:], "saved position")
        self.rejected(
            warm, rows[:31] + rows[31:32] + passage() + rows[31:], "one return"
        )

    def test_loads_return_to_the_saved_position(self):
        for i, state in ((16, BOTH), (31, SILVER)):
            make = closed_sample if i == 16 else opened
            for pose, valid in (
                ("513.9 4096 2049.755 0", True),
                ("514.1 4096 2049.755 0", False),
                ("512 4093.9 2049.755 0", False),
                ("512 4096 2052 0", False),
                ("512 4096 2049.755 3.14", False),
            ):
                bad = opened(pose) if i == 31 else make(state, pose)
                # Another sample follows, so that only the load is misplaced.
                rows = first()
                rows[i : i + 1] = [bad, rows[i]]
                with self.subTest(i=i, pose=pose):
                    if valid:
                        warm(rows)
                    else:
                        self.rejected(warm, rows, "saved position")
        for pose in ("514.1 4096 2049.755 0", "512 4096 2049.755 3.14"):
            rows = [opened(pose), *second()]
            self.rejected(cold, rows, "saved position")

    def test_saved_position_is_the_last_sample_before_the_next_press(self):
        # The player may stand elsewhere at the lock, but only where he saved.
        near = "500 4150 2049.755 0"
        rows = replaced(first(), {7: closed_sample(BOTH, near)})
        self.rejected(warm, rows, "saved position")
        rows[16] = closed_sample(BOTH, near)
        self.assertEqual(warm(rows).reading.x, 512)
        rows[24] = opened(near)
        self.rejected(warm, rows, "saved position")
        rows[31] = opened(near)
        saved = warm(rows)
        self.assertEqual(saved.reading.x, 500)
        # Two samples between presses 5 and 6. Only the last one counts.
        self.assertEqual(warm([*rows[:24], opened(), *rows[24:]]).reading.x, 500)
        self.rejected(lambda r: cold(r, saved), second(), "saved position")
        cold(replaced(second(), {0: opened(near)}), saved)

    def test_walks(self):
        rows = first()
        # The restored gate must stop the player for a while.
        self.rejected(warm, rows[:17] + rows[22:], "blocked approach")
        self.rejected(warm, rows[:21] + rows[22:], "blocked approach")
        moving = closed_sample(BOTH, f"43 {WEST}")
        self.rejected(warm, replaced(rows, {21: moving}), "blocked approach")
        beyond = [*rows[:22], closed_sample(BOTH, f"-35 {WEST}"), *rows[22:]]
        self.rejected(warm, beyond, "beyond the closed gate")
        for i in (0, 2, 4):
            past = closed_sample(EMPTY, f"-35 {WEST}")
            bad = [*rows[: i + 1], past, *rows[i:]]
            self.rejected(warm, bad, "beyond the closed gate")
        # The passages must cross the gate line in one continuous walk.
        for i in (13, 28):
            for pose in ("373 4300 2049 4.712", "373 4096 2049 0", "0 4096 2049 4.712"):
                bad = replaced(rows, {i: opened(pose), i + 1: opened(pose)})
                with self.subTest(i=i, pose=pose):
                    self.rejected(warm, bad, "Missing passage")
        gone = opened(f"-260 {WEST}")
        self.rejected(warm, rows[:12] + [gone] + rows[16:], "Missing passage")
        self.rejected(cold, second()[:3] + second()[7:], "Missing passage")
        self.rejected(cold, second()[:3] + [gone] + second()[7:], "Missing passage")

    def test_no_sample_beyond_the_closed_gate_on_any_line(self):
        rows = first()
        for i, pair in ((0, EMPTY), (2, EMPTY), (4, EMPTY), (7, BOTH), (16, BOTH)):
            for pose in ("-200 4300 2049 0", "-1 3900 2049 0", "-200 4212 2049 0"):
                bad = [*rows[: i + 1], closed_sample(pair, pose), *rows[i:]]
                with self.subTest(i=i, pose=pose):
                    self.rejected(warm, bad, "beyond the closed gate")

    def test_closed_gate_stops_the_player(self):
        def walked(*xs):
            row = [closed_sample(BOTH, f"{x} {WEST}") for x in xs]
            return [*first()[:17], *row, *first()[22:]]

        warm(walked(512, 125, 26, 25, 25, 25))
        # A pause before the gate, then a walk past the pause.
        for xs in (
            (512, 367, 215, 60, 60, 1, 1, 300),
            (512, 367, 215, 60, 60, 60, 1),
            (512, 400, 250, 79, 79),
            (512, 367, 125, 25, 25, 300, 25),
        ):
            with self.subTest(xs=xs):
                self.rejected(warm, walked(*xs), "did not stop")

    def test_cold_passage_before_leaving(self):
        rows = second()
        late = rows[:3] + rows[7:9] + rows[3:7] + rows[8:]
        self.rejected(cold, late, "Missing passage")

    def test_position_outside(self):
        rows = second()
        self.rejected(cold, rows[:7] + rows[8:], "one position")
        self.rejected(cold, rows[:8] + rows[7:], "one position")
        # Neither the first process nor any other stretch may contain one.
        for i in (12, 16, 27):
            self.rejected(warm, first()[:i] + [OUTSIDE] + first()[i:])
        for i in (1, 10):
            self.rejected(cold, rows[:i] + [OUTSIDE] + rows[i:])
        # An outside position that resembles the lock is still no sample.
        lookalike = f"position {LOCK}"
        self.rejected(cold, rows[:7] + [lookalike] + rows[9:], "after the return")
        good = trace(rows, COLD_PREFIX)
        row = next(r for r in good.splitlines() if " position " in r)
        saved = warm(first())
        for old, new in (
            ("143789", "197364"),
            ("143789", "0143789"),
            (" 20 ", " 21 "),
            ("position ", "position 0"),
            ("position 10000", "position 1"),
            ("position", "Position"),
            ("12 8 17 0", "nan 8 17 0"),
            ("12 8 17 0", "12 8 17"),
            (" 20 143789 12 8 17 0", ""),
            ("12 8 17 0", "12 8 17 0 " + "0 " * 13 + "0"),
            ("9 position", "8 position"),
            (COLD, NONCE),
        ):
            with self.subTest(old=old, new=new), self.assertRaises(ValueError):
                self.assertIn(old, row)
                text = good.replace(row, row.replace(old, new, 1))
                saves.cold(saved, text, COLD, "456", "1360", QUEST)

    def test_clock(self):
        # A press may share the coarse tick of either neighbour, not pass it.
        good = trace(first())

        def check(text):
            return saves.warm(text, NONCE, "452", "1360", QUEST)

        for n, i in enumerate((1, 3, 8, 10, 23, 25, 32), 1):
            own = f"press {n} {(i + 3) * 1000} "
            self.assertIn(own, good)
            for tick, valid in (
                (-1000, True),
                (1000, True),
                (-1001, False),
                (1001, False),
            ):
                text = good.replace(own, f"press {n} {(i + 3) * 1000 + tick} ")
                with self.subTest(n=n, tick=tick):
                    if valid:
                        check(text)
                    else:
                        self.rejected(check, text)

    def test_time_between_presses_and_samples(self):
        def shifted(text, start, extra):
            rows = text.splitlines(keepends=True)
            pattern = r"( sample | position | press \d )(\d+)"
            return "".join(
                re.sub(pattern, lambda m: f"{m[1]}{int(m[2]) + extra}", row)
                if i >= start
                else row
                for i, row in enumerate(rows)
            )

        saved = warm(first())
        runs = (
            (trace(first()), lambda t: saves.warm(t, NONCE, "452", "1360", QUEST)),
            (
                trace(second(), COLD_PREFIX),
                lambda t: saves.cold(saved, t, COLD, "456", "1360", QUEST),
            ),
        )
        for text, check in runs:
            for i, row in enumerate(text.splitlines()):
                if " press " not in row:
                    continue
                for start in (i, i + 1):
                    with self.subTest(start=start):
                        check(shifted(text, start, 9000))
                        self.rejected(check, shifted(text, start, 9001), "too far")
        # Loading may take longer than that. No press is next to it.
        check = runs[0][1]
        for i in (16, 31):
            check(shifted(runs[0][0], i + 5, 60000))


class SessionTest(unittest.TestCase):
    def setUp(self):
        work = TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.one, self.two = (Path(work.name) / name for name in ("first", "second"))
        # Proton recycles process IDs. The nonce identifies each launch.
        self.sessions = {
            self.one: (trace(first()), NONCE, "452", "1360", QUEST),
            self.two: (
                trace(second(), f"{COLD} 452 1360 "),
                COLD,
                "452",
                "1360",
                QUEST,
            ),
        }
        for root, nonce in ((self.one, NONCE), (self.two, COLD)):
            root.mkdir()
            (root / "activate.bin").write_bytes(b"fixture")
            (root / "search.bin").write_bytes(b"search")
            (root / "activate21.txt").write_text(nonce + "\n")
        self.log()
        self.digest = self.patched(saves.activate, "digest")
        self.session = self.patched(
            saves.play.player,
            "session",
            side_effect=lambda root, nonce: self.sessions[root],
        )
        self.search = self.patched(
            saves.activate.verify_search, "evidence", return_value=1
        )

        self.lookup = self.patched(saves.verify_search, "digest")

    def patched(self, target, name, **options):
        mock = patch.object(target, name, **options)
        self.addCleanup(mock.stop)
        return mock.start()

    def log(self, hashes="aabbb", labels=None):
        labels = labels or ["save-a", "load-a", "save-b", "load-b", "cold-b"]
        rows = [f"{tag} {h * 64}\n" for tag, h in zip(labels, hashes, strict=True)]
        (self.one / "save.log").write_text("".join(f"{NONCE} {r}" for r in rows[:-1]))
        (self.two / "save.log").write_text(f"{COLD} {rows[-1]}")

    def verify(self):
        return saves.verify(self.one, self.two, [NONCE, COLD])

    def rejected(self, reason=""):
        with self.assertRaisesRegex(ValueError, reason):
            self.verify()

    def test_both_processes(self):
        self.assertEqual(self.verify(), 9)
        self.assertEqual(self.digest.call_count, 2)
        self.search.assert_called_once_with(self.one, NONCE, False)
        self.assertEqual(
            [call.args for call in self.session.call_args_list],
            [(self.one, NONCE), (self.two, COLD)],
        )

    def test_save_digests(self):
        for hashes in ("aaaaa", "abbbb", "aabab", "aabba", "aabbc", "xxbbb", "aaBBB"):
            self.log(hashes)
            with self.subTest(hashes=hashes):
                self.rejected()
        self.log(labels=["save-b", "load-b", "save-a", "load-a", "cold-b"])
        self.rejected("Invalid save record")
        self.log(labels=["save-a", "load-a", "save-b", "load-b", "load-b"])
        self.rejected("Invalid save record")
        self.log()
        for root, nonce in ((self.one, COLD), (self.two, NONCE)):
            path = root / "save.log"
            good = path.read_text()
            rows = good.splitlines(keepends=True)
            for text in (
                good.replace(good[:32], nonce, 1),
                "".join(rows[:-1]),
                good + rows[-1],
                "",
            ):
                path.write_text(text)
                with self.subTest(root=root.name, text=text[-80:]):
                    self.rejected()
            path.unlink()
            with self.assertRaises(OSError):
                self.verify()
            path.write_text(good)
        self.assertEqual(self.verify(), 9)

    def test_tokens(self):
        for root, nonce in ((self.one, NONCE), (self.two, COLD)):
            for name in (
                "effects16.txt",
                "play17.txt",
                "activate19.txt",
                "activate20.txt",
            ):
                (root / name).write_text(nonce + "\n")
                with self.subTest(root=root.name, name=name):
                    self.rejected("separate launch")
                (root / name).unlink()
            token = root / "activate21.txt"
            for bad in (nonce, nonce + "\r\n", "0" * 32 + "\n", ""):
                token.write_bytes(bad.encode("ascii"))
                with self.subTest(root=root.name, bad=bad):
                    self.rejected("fresh activation token")
            token.unlink()
            with self.assertRaises(OSError):
                self.verify()
            token.write_text(nonce + "\n")

    def test_scripts_and_sessions_of_both_processes(self):
        for i in range(2):
            for mock, values in ((self.digest, [None] * 2), (self.session, None)):
                values = values or list(self.sessions.values())
                values[i] = ValueError("bad input")
                mock.reset_mock()
                before, mock.side_effect = mock.side_effect, values
                with self.subTest(i=i):
                    self.rejected("bad input")
                mock.side_effect = before

    def test_second_process_uses_the_original_search(self):
        self.verify()
        self.lookup.assert_called_once_with(b"search")
        self.lookup.side_effect = ValueError("Unexpected search script")
        self.rejected("Unexpected search script")
        self.lookup.side_effect = None
        (self.two / "search.bin").unlink()
        with self.assertRaises(OSError):
            self.verify()

    def test_search_belongs_to_the_opening_process(self):
        (self.two / "search.txt").write_text("")
        self.rejected("Unexpected gate search")
        (self.two / "search.txt").unlink()
        self.search.return_value = 0
        self.rejected("Incomplete gate search")

    def test_independent_processes(self):
        for roots, nonces, reason in (
            ((self.one, self.one), [NONCE, COLD], "directories"),
            ((self.one, self.two / "../first"), [NONCE, COLD], "directories"),
            ((self.one, self.two), [NONCE, NONCE], "nonces"),
        ):
            with (
                self.subTest(reason=reason),
                self.assertRaisesRegex(ValueError, reason),
            ):
                saves.verify(*roots, nonces)
        self.session.assert_not_called()

    def test_command_line(self):
        def run(*nonces):
            argv = ["verify_saves.py", str(self.one), str(self.two), "--nonces"]
            out, err = StringIO(), StringIO()
            with (
                patch("sys.argv", [*argv, *nonces]),
                redirect_stdout(out),
                redirect_stderr(err),
            ):
                saves.main()
            return out.getvalue()

        self.assertIn("9 presses", run(NONCE, COLD))
        for nonces in ((NONCE,), (NONCE, NONCE), (COLD, NONCE)):
            with self.subTest(nonces=nonces), self.assertRaises(SystemExit):
                run(*nonces)
