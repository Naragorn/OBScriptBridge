"""Verify the state model for the four locks and reject inconsistent logs."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import verify_locks as locks
from test_play import NONCE, PREFIX, QUEST, WEST

GATE = (int(QUEST) & 0xFF000000) | 0xF31
LOCK = "512 4096 2049.755 0"
SPOT = "1024 610 2074 3.14"


LEAST = locks.LEAST


class Log:
    """Write a log from a simulated lock, one second per row."""

    def __init__(self, kind):
        self.kind, self.rows, self.clock = kind, [], 1000
        self.keys, self.opened, self.supply = [0] * 4, 0, 0
        self.step, self.presses, self.others = 3, 0, 0
        self.sample()

    def sample(self, pose=LOCK, gap=1000):
        self.clock += gap
        k = self.keys
        flags = f"{k[0]} {k[1]} {self.opened} " + "0 " * 9 + f"{self.supply} 0"
        self.rows.append(
            f"{self.step} sample {self.clock} 20 197364 {pose} {flags} {k[2]} {k[3]}"
        )
        self.step += 1

    def press(self, sampled=True):
        self.clock += 500
        self.presses += 1
        line, after, effect = locks.expected(QUEST, self.kind, self.keys, self.opened)
        self.rows.append(f"press {self.presses} {self.clock} {line}")
        self.keys, self.opened = list(after), int(effect != "message")
        if sampled:
            self.sample()

    def ignored(self, form=GATE):
        self.clock += 500
        self.others += 1
        self.rows.append(f"ignored {self.others} {self.clock} {form}")
        self.sample()

    def gifts(self):
        for i in range(4):
            if i != self.kind:
                self.keys[i] += 1
                self.sample()

    def take(self):
        self.keys[self.kind] += 1
        self.supply = 1
        self.sample(SPOT)

    def walk(self, *xs):
        for x in xs:
            self.sample(f"{x} {WEST}")

    def text(self):
        head = ("armed", "ready", "1 build 1871 91", "2 inspect 91")
        rows = [*head, f"listen {GATE + 1}", *self.rows, f"{self.step} stop"]
        return "".join(f"{PREFIX}{row}\n" for row in rows)


SHUT = (512, 367, 125, 25, 25, 25)
OPEN = (512, 373, 55, -260)


def trial(kind):
    log = Log(kind)
    log.press()
    log.gifts()
    log.press()
    log.walk(*SHUT)
    log.take()
    log.sample()
    log.press()
    log.press()
    log.walk(*OPEN)
    return log


def endurance(kind=3, cycles=21, presses=9, walks=4):
    log = Log(kind)
    log.gifts()
    start = list(log.keys)
    for i in range(cycles):
        if i:
            log.keys, log.opened, log.supply = list(start), 0, 0
            log.sample(gap=15000)
        log.press()
        if i == 1:
            log.ignored()
        if i < walks:
            log.walk(*SHUT)
        log.take()
        log.sample()
        log.press()
        if i == 2:
            log.ignored()
        for _ in range(presses - 2):
            log.press(sampled=False)
        log.sample()
        if i < walks:
            log.walk(*OPEN)
    return log


def replay(text, kind):
    return locks.replay(text, NONCE, "452", "1360", QUEST, kind)


def full(run):
    return locks.endurance(run, 3)


class ReplayTest(unittest.TestCase):
    def rejected(self, text, kind, check=lambda run: None, reason=""):
        with self.assertRaisesRegex(ValueError, reason):
            check(replay(text, kind))

    def test_each_kind(self):
        for kind in range(4):
            log = trial(kind)
            with self.subTest(kind=kind):
                self.assertEqual(locks.trial(replay(log.text(), kind), kind), 4)
                for other in range(4):
                    if other != kind:
                        self.rejected(log.text(), other)

    def test_expected_rows(self):
        line, after, effect = locks.expected(QUEST, 2, (1, 1, 2, 1), 0)
        path = b"MOO\\Architecture\\Event\\KeyholeIron.nif".hex()
        self.assertTrue(line.endswith(f" 141495 3 {path} 1 1 2 1 1 1 1 1 0 1 2 remove"))
        self.assertEqual((after, effect), ((1, 1, 1, 1), "remove"))
        self.assertIn(f" {(int(QUEST) & 0xFF000000) | 0xF42} ", line)

    def test_endurance(self):
        run = replay(endurance().text(), 3)
        self.assertEqual((run.loads, run.ignored), (20, [0, 1]))
        self.assertEqual(locks.endurance(run, 3), 21 * 9)

    def setUp(self):
        least = patch.object(locks, "LEAST", (20, 20, 180, 4))
        least.start()
        self.addCleanup(least.stop)

    def test_endurance_needs_every_part(self):
        run = replay(endurance().text(), 3)
        shut = [phase for phase in run.phases if not phase[0]]
        opened = [phase for phase in run.phases if phase[0]]
        some = [phase for phase in shut if locks.passes(locks.blocked, phase[1])]
        through = [phase for phase in opened if locks.passes(locks.crossed, phase[1])]
        self.assertEqual((len(some), len(through)), (4, 4))
        n = len(run.effects)
        for change in (
            {"effects": ["idle" if e == "remove" else e for e in run.effects]},
            {"effects": ["idle" if e == "message" else e for e in run.effects]},
            {"effects": run.effects[: n - 10], "held": run.held[: n - 10]},
            {"loads": 19},
            {"phases": [p for p in run.phases if p is not some[0]]},
            {"phases": [p for p in run.phases if p is not through[0]]},
        ):
            with (
                self.subTest(change=list(change)),
                self.assertRaisesRegex(ValueError, "Too few"),
            ):
                full(run._replace(**change))
        self.rejected(trial(3).text(), 3, full, "wrong keys at every")
        self.rejected(
            endurance().text(), 3, lambda r: locks.trial(r, 3), "two refusals"
        )
        for opened in (0, 1):
            run = replay(endurance().text(), 3)._replace(ignored=[opened] * 2)
            with self.assertRaisesRegex(ValueError, "Too few"):
                locks.endurance(run, 3)

    def test_least(self):
        self.assertEqual(LEAST, (20, 20, 200, 4))

    def test_opened_gate_must_not_block(self):
        log = endurance()
        log.walk(*SHUT)
        self.rejected(log.text(), 3, full, "still stops")
        log = trial(0)
        log.walk(*SHUT)
        self.rejected(log.text(), 0, lambda r: locks.trial(r, 0), "still stops")

    def test_refusals_need_every_wrong_key(self):
        run = replay(endurance().text(), 3)
        for held in ((0, 0, 0, 0), (1, 1, 0, 0), (2, 1, 1, 0)):
            bad = [held, *run.held[1:]]
            with self.assertRaisesRegex(ValueError, "wrong keys at every"):
                full(run._replace(held=bad))

    def test_closed_walk_after_the_refusals_only(self):
        for early in (True, False):
            log = Log(0)
            log.press()
            log.gifts()
            if early:
                log.walk(*SHUT)
                log.sample()
            log.press()
            log.take()
            if not early:
                log.walk(*SHUT)
            log.sample()
            log.press()
            log.press()
            log.walk(*OPEN)
            with self.subTest(early=early):
                self.rejected(log.text(), 0, lambda r: locks.trial(r, 0), "blocked")
        run = replay(trial(0).text(), 0)
        for change in ({"loads": 1}, {"ignored": [0]}):
            with self.assertRaisesRegex(ValueError, "two refusals"):
                locks.trial(run._replace(**change), 0)

    def test_every_number_of_every_press_and_sample_counts(self):
        for kind in (0, 2):
            text = trial(kind).text()
            for n, row in enumerate(text.splitlines()):
                fields = row.split(" ")
                if "press" in row:
                    places = range(3, len(fields))
                elif "sample" in row:
                    places = [3, 4, 6, 7, *range(12, len(fields))]
                else:
                    continue
                for i in places:
                    if "press" in row and i == 5:
                        continue
                    for value in ("7", "x", "-1", "01"):
                        if value == fields[i]:
                            continue
                        bad = [*fields[:i], value, *fields[i + 1 :]]
                        rows = text.splitlines()
                        rows[n] = " ".join(bad)
                        with self.subTest(kind=kind, row=row[42:60], i=i, value=value):
                            self.rejected("\n".join(rows) + "\n", kind)

    def test_dropped_swapped_and_repeated_presses(self):
        text = trial(1).text()
        rows = text.splitlines(keepends=True)
        presses = [i for i, row in enumerate(rows) if " press " in row]
        self.assertEqual(len(presses), 4)
        check = lambda run: locks.trial(run, 1)
        for i in presses:
            self.rejected("".join(rows[:i] + rows[i + 1 :]), 1, check)
            self.rejected("".join(rows[:i] + rows[i : i + 1] + rows[i:]), 1, check)
        for i, j in ((presses[0], presses[2]), (presses[2], presses[3])):
            bad = list(rows)
            bad[i], bad[j] = bad[j], bad[i]
            self.rejected("".join(bad), 1, check)

    def test_unexplained_changes(self):
        def changed(edit, kind=0):
            log = trial(kind)
            edit(log)
            log.sample()
            return log.text()

        def spend(log):
            log.keys[1] = 0

        def close(log):
            log.opened = 0

        def gift(log):
            log.keys[0] += 1

        def flag(log):
            log.supply = 0

        for edit in (spend, close, gift, flag):
            with self.subTest(edit=edit.__name__):
                self.rejected(changed(edit), 0, reason="State changed")

    def test_gifts(self):
        # Never the lock's own key, two at once, or a supply far from its place.
        log = Log(0)
        log.press()
        log.keys[0] = 1
        log.sample()
        self.rejected(log.text(), 0, reason="State changed")
        log = Log(0)
        log.press()
        log.keys[1:3] = 1, 1
        log.sample()
        self.rejected(log.text(), 0, reason="State changed")
        log = Log(0)
        log.press()
        log.keys[0] = log.supply = 1
        log.sample()
        self.rejected(log.text(), 0, reason="State changed")
        log = Log(0)
        log.keys[2] = 1
        log.rows.clear()
        log.step = 3
        log.sample()
        self.rejected(log.text(), 0, reason="at the start")

    def test_trial_requires_all_wrong_keys_and_both_walks(self):
        check = lambda run: locks.trial(run, 0)
        for skip in ("gifts", "shut", "open"):
            log = Log(0)
            log.press()
            if skip != "gifts":
                log.gifts()
            log.press()
            if skip != "shut":
                log.walk(*SHUT)
            log.take()
            log.sample()
            log.press()
            log.press()
            if skip != "open":
                log.walk(*OPEN)
            with self.subTest(skip=skip):
                self.rejected(log.text(), 0, check)

    def test_closed_gate(self):
        log = Log(0)
        log.press()
        log.walk(-1)
        self.rejected(log.text(), 0, reason="beyond the closed gate")
        log = trial(0)
        text = log.text().replace(f" 25 {WEST}", f" 60 {WEST}", 2)
        self.rejected(text, 0, lambda run: locks.trial(run, 0), "did not stop")

    def test_no_gate_or_key_change_with_a_pickup(self):
        def after(edit, pressed=False, opened=False):
            log = Log(0)
            log.press()
            if opened:
                log.keys[0], log.supply = 1, 1
                log.sample(SPOT)
                log.sample()
                log.press()
            if pressed:
                log.press(sampled=False)
            pose = edit(log)
            log.sample(pose or SPOT)
            return log.text()

        def opens(log):
            log.keys[0], log.supply, log.opened = 1, 1, 1

        def two(log):
            log.keys[0], log.supply = 2, 1

        def other(log):
            log.keys[1], log.supply = 1, 1

        def near(log):
            log.keys[0], log.supply = 1, 1
            return "1300 512 2074 3.14"

        def gift(log):
            log.keys[1] += 1

        for edit in (opens, two, other, near):
            with self.subTest(edit=edit.__name__):
                self.rejected(after(edit), 0, reason="State changed")
        self.rejected(after(gift, pressed=True), 0, reason="State changed")
        self.rejected(after(gift, opened=True), 0, reason="State changed")
        # A wrong key after the second refusal has no place in the procedure.
        log = Log(0)
        log.press()
        log.press()
        log.gifts()
        self.rejected(log.text(), 0, reason="State changed")
        for field in ("opened", "supply"):
            log = Log(0)
            log.rows.clear()
            log.step = 3
            setattr(log, field, 1)
            log.sample()
            self.rejected(log.text(), 0, reason="at the start")

    def test_clocks(self):
        log = Log(0)
        log.clock -= 500
        log.press(sampled=False)
        log.sample(gap=0)  # The same tick for the sample, press and next sample.
        replay(log.text(), 0)
        log.rows.append(log.rows[-1].replace("4 sample", "5 sample"))
        log.step += 1
        self.rejected(log.text(), 0, reason="clock")
        text = Log(0)
        text.press()
        for clock in ("1999", "0", "02500", str(2**64)):
            bad = text.text().replace("press 1 2500 ", f"press 1 {clock} ")
            self.assertNotEqual(bad, text.text())
            self.rejected(bad, 0, reason="Invalid event clock")

    def test_loads(self):
        def after(edit):
            log = endurance(cycles=1)
            log.keys, log.opened, log.supply = [1, 1, 1, 0], 0, 0
            pose = edit(log) or LOCK
            log.sample(pose, gap=15000)
            return log.text()

        self.assertEqual(replay(after(lambda log: None), 3).loads, 1)
        self.rejected(
            after(lambda log: "515 4096 2049.755 0"), 3, reason="saved position"
        )
        for field, value in (("opened", 1), ("supply", 1), ("keys", [1, 1, 1, 1])):
            with self.subTest(field=field):
                text = after(lambda log, f=field, v=value: setattr(log, f, v))
                self.rejected(text, 3, reason="State changed")
        # The faulty Phase 20 latch: idle on the reloaded, closed lock.
        log = endurance(cycles=1)
        log.keys, log.opened, log.supply = [1, 1, 1, 0], 0, 0
        log.sample(gap=15000)
        log.press()
        bad = log.text().rpartition("press")
        line = bad[2].replace("0 0 0 message", "1 1 0 idle", 1)
        self.rejected(bad[0] + bad[1] + line, 3, reason="does not follow")

    def test_position_and_clock_of_a_press(self):
        for pose in ("512 3900 2049 0", "512 4096 2049 3.14", "512 4096 2200 0"):
            log = Log(0)
            log.sample(pose)
            log.press()
            self.rejected(log.text(), 0, reason="lock approach")
            log = Log(0)
            log.press(sampled=False)
            log.sample(pose)
            self.rejected(log.text(), 0, reason="lock approach")
        for gap, valid in ((10000, True), (10001, False)):
            log = Log(0)
            log.press(sampled=False)
            log.sample(gap=gap)
            if valid:
                replay(log.text(), 0)
            else:
                self.rejected(log.text(), 0, reason="too far")
            log = Log(0)
            log.clock += gap - 500
            log.press()
            if valid:
                replay(log.text(), 0)
            else:
                self.rejected(log.text(), 0, reason="too far")

    def test_ends(self):
        log = Log(0)
        log.press(sampled=False)
        self.rejected(log.text(), 0, reason="final sample")
        good = trial(0).text()
        for bad in (
            good.replace(" stop", " end"),
            good.removesuffix("\n"),
            good + good.splitlines()[-1] + "\n",
            good.replace(f"listen {GATE + 1}", f"listen {GATE}"),
            good.replace(NONCE, "0" * 32, 1),
            good.replace("press 2 ", "press 3 "),
            good.replace(" 1360 ", " 1361 ", 9),
            good.replace("5 sample", "error lost\n5 sample", 1),
        ):
            with self.subTest(bad=bad[-60:]):
                self.rejected(bad, 0)

    def test_foreign_activator(self):
        log = Log(0)
        log.ignored()
        self.assertEqual(replay(log.text(), 0).ignored, [0])
        # A load hidden between the last sample and the row changes the state.
        log = endurance(cycles=1)
        log.others += 1
        log.rows.append(f"ignored 3 {log.clock + 500} {GATE}".replace("3", "2", 1))
        log.keys, log.opened, log.supply = [1, 1, 1, 0], 0, 0
        log.clock += 500
        log.sample()
        text = log.text().replace("ignored 2 ", f"ignored {log.others} ")
        self.rejected(text, 3, reason="State changed")
        log = Log(0)
        log.ignored(20)
        self.rejected(log.text(), 0, reason="foreign activator")
        log = Log(0)
        log.ignored()
        self.rejected(log.text().replace("ignored 1", "ignored 2"), 0)


class CaptureTest(unittest.TestCase):
    def setUp(self):
        work = TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.roots = [Path(work.name) / str(i) for i in range(5)]
        self.nonces = [str(i) * 32 for i in range(1, 6)]
        logs = [*(trial(kind) for kind in range(4)), endurance(presses=10)]
        self.sessions = {}
        for root, nonce, log in zip(self.roots, self.nonces, logs, strict=True):
            root.mkdir()
            (root / "activate.bin").write_bytes(b"")
            (root / "activate22.txt").write_text(nonce + "\n")
            text = log.text().replace(NONCE, nonce)
            self.sessions[root] = (text, nonce, "452", "1360", QUEST)
        rows = ["save-a", *["load-a"] * 20]
        self.saves = "".join(f"{self.nonces[4]} {tag} {'a' * 64}\n" for tag in rows)
        (self.roots[4] / "save.log").write_text(self.saves)
        for target, name, options in (
            (locks.activate, "digest", {}),
            (locks.activate.verify_search, "evidence", {"return_value": 1}),
            (
                locks.play.player,
                "session",
                {"side_effect": lambda root, nonce: self.sessions[root]},
            ),
        ):
            mock = patch.object(target, name, **options)
            mock.start()
            self.addCleanup(mock.stop)

    def test_all(self):
        self.assertEqual(locks.verify_all(self.roots, self.nonces), 16 + 210)

    def test_order_and_independence(self):
        alias = self.roots[1] / ".." / self.roots[0].name
        for roots, nonces, reason in (
            (self.roots[::-1], self.nonces[::-1], ""),
            ([*self.roots[:4], self.roots[0]], self.nonces, "distinct"),
            ([*self.roots[:4], alias], self.nonces, "distinct"),
            (self.roots, [*self.nonces[:4], self.nonces[0]], "distinct"),
            (self.roots[:4], self.nonces[:4], "four lock trials"),
        ):
            with (
                self.subTest(n=len(roots), reason=reason),
                self.assertRaisesRegex(ValueError, reason),
            ):
                locks.verify_all(roots, nonces)

    def test_tokens(self):
        names = ("effects16.txt", "play17.txt", "activate19.txt")
        for name in (*names, "activate20.txt", "activate21.txt"):
            (self.roots[0] / name).write_text("")
            with self.assertRaisesRegex(ValueError, "separate launch"):
                locks.verify_all(self.roots, self.nonces)
            (self.roots[0] / name).unlink()

    def test_trials_do_not_save(self):
        (self.roots[1] / "save.log").write_text("")
        with self.assertRaisesRegex(ValueError, "must not save"):
            locks.verify_all(self.roots, self.nonces)

    def test_save_hashes(self):
        path = self.roots[4] / "save.log"
        rows = self.saves.splitlines(keepends=True)
        for bad in (
            "".join(rows[:-1]),
            self.saves + rows[-1],
            "".join(rows[:-1]) + rows[-1].replace("a" * 64, "b" * 64),
            self.saves.replace("save-a", "load-a"),
        ):
            path.write_text(bad)
            with self.assertRaises(ValueError):
                locks.verify_all(self.roots, self.nonces)


if __name__ == "__main__":
    unittest.main()
