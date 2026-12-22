"""Verify four engine activations by key press and reject forged trials."""

import re
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import test_activate as fixture
import verify_press as press
from test_activate import CALLS, HEX, TARGET
from test_play import BOTH, NONCE, PREFIX, QUEST, SILVER, WEST, sample

LISTEN = "listen 218107698"
IDLE = "0 1 0 1 1 1 0"


def trace(rows, listen=(LISTEN,)):
    lines = ["armed", "ready", "1 build 1871 91", "2 inspect 91", *listen]
    step, count = 3, 0
    # Presses share the clock of the samples but not their step numbers.
    for tick, row in enumerate(rows, 3):
        if row.startswith("activate "):
            count += 1
            lines.append(f"press {count} {tick * 1000} {row}")
        else:
            lines.append(f"{step} sample {tick * 1000} 20 197364 {row}")
            step += 1
    lines.append(f"{step} stop")
    return "".join(PREFIX + line + "\n" for line in lines)


def check(text):
    return press.check(text, NONCE, "452", "1360", QUEST)


class PressTest(unittest.TestCase):
    def reject(self, good, changes):
        for before, after in changes:
            with (
                self.subTest(before=before, after=after),
                self.assertRaises(ValueError),
            ):
                self.assertIn(before, good)
                check(good.replace(before, after, 1))

    def test_trial(self):
        self.assertEqual(check(trace(fixture.route())), 4)

    def test_wrong_event_result(self):
        self.reject(
            trace(fixture.route()),
            [
                (CALLS[0], CALLS[1]),
                (CALLS[3], CALLS[0]),
                (CALLS[3], f"{TARGET} {IDLE} message"),
                (CALLS[3], f"{TARGET} 0 1 0 1 1 1 2 idle"),
                (CALLS[2], f"{TARGET} 1 1 1 1 0 1 2 remove"),
                (CALLS[2], CALLS[2].replace("218107712", "218107713")),
                (CALLS[2], CALLS[2].replace("141495 1", "141495 2")),
                (CALLS[1], CALLS[1].replace(HEX, HEX.upper())),
                (CALLS[1], CALLS[1].replace(HEX, b"ARSwitch01.NIF".hex())),
            ],
        )

    def test_presses_are_not_numbered_requests(self):
        good = trace(fixture.route())
        self.reject(
            good,
            [
                ("press 1 4000 activate", "4 activate"),
                ("press 1 4000 activate", "4 press 1 4000 activate"),
                ("press 1 4000 ", "press 1 "),
                ("press 1 ", "press 0 "),
                ("press 1 ", "press 01 "),
                ("press 2 ", "press 1 "),
                ("press 2 ", "press 3 "),
                ("press 4 ", "press 5 "),
                ("press 1 ", "press  1 "),
                ("452 1360 press 1 ", "452 1361 press 1 "),
                ("452 1360 press 1 ", "453 1360 press 1 "),
                (f"{NONCE} 452 1360 press 1 ", f"{'d' * 32} 452 1360 press 1 "),
            ],
        )
        # The Phase 19 log, and the same log behind a listen row.
        old = fixture.trace(fixture.route())
        head = f"{PREFIX}2 inspect 91\n"
        for text in (old, old.replace(head, f"{head}{PREFIX}{LISTEN}\n")):
            with self.assertRaises(ValueError):
                check(text)
        # Any numbered request besides sample, even with correct numbering.
        first = f"{PREFIX}4 sample "
        for request in (
            CALLS[0],
            f"unlock gold {QUEST} 20 218107698 218107697 0 0 0 0 0",
            f"keys {QUEST} 20 218107712 0 141 218107713 0 141",
            f"effect {QUEST} 20",
            "position 4500 20 197364 512 4096 2049 0",
        ):
            before, after = good.split(first)
            rows = after.split("\n")
            for i, row in enumerate(rows):
                word = row.removeprefix(PREFIX).split(" ")[0]
                if i and word.isdecimal():
                    rows[i] = row.replace(f" {word} ", f" {int(word) + 1} ", 1)
            tail = "\n".join(rows)
            text = f"{before}{PREFIX}4 {request}\n{PREFIX}5 sample {tail}"
            with self.subTest(request=request), self.assertRaises(ValueError):
                check(text)

    def test_listen(self):
        rows = fixture.route()
        for listen in (
            (),
            (LISTEN, LISTEN),
            ("listen 218107697",),
            ("listen 0218107698",),
            ("listen 218107698 ",),
            ("3 " + LISTEN,),
        ):
            with self.subTest(listen=listen), self.assertRaises(ValueError):
                check(trace(rows, listen))
        lines = trace(rows).splitlines(keepends=True)
        listen = lines.pop(4)
        for i in (0, 3, 5, 6, len(lines) - 1, len(lines)):
            with self.subTest(i=i), self.assertRaises(ValueError):
                check("".join([*lines[:i], listen, *lines[i:]]))

    def test_clock(self):
        good = trace(fixture.route())
        # A press may share the tick of the sample that follows it.
        self.assertEqual(check(good.replace("press 1 4000", "press 1 5000")), 4)
        self.assertEqual(check(good.replace("press 1 4000", "press 1 3001")), 4)
        # The game clock is coarse. The order of the rows decides.
        self.assertEqual(check(good.replace("press 1 4000", "press 1 3000")), 4)
        # The real clock starts high, with long pauses between plain samples.
        late = re.sub(
            r"( sample | press \d )(\d+)",
            lambda m: (
                f"{m[1]}{int(m[2]) + (11000000 if int(m[2]) < 6000 else 11020000)}"
            ),
            good,
        )
        self.assertEqual(check(late), 4)
        self.reject(
            good,
            [
                ("press 1 4000", f"press 1 {tick}")
                for tick in (
                    "2999",
                    "5001",
                    "0",
                    "-1",
                    "04000",
                    "+4000",
                    "4_000",
                    "4000.0",
                    "0x1000",
                    "",
                    str(2**64),
                )
            ]
            + [
                ("press 3 17000", "press 3 4000"),
                ("sample 5000", "sample 3999"),
                ("sample 5000", "sample 05000"),
                ("3 sample 3000", "3 sample 4001"),
            ],
        )

    def test_every_press_and_its_samples_are_required(self):
        rows = fixture.route()
        for i in (0, 1, 2, 5, 6, 14, 15, 16, 17, 21):
            with self.subTest(i=i), self.assertRaises(ValueError):
                check(trace(rows[:i] + rows[i + 1 :]))
        for extra in (
            rows + [CALLS[3]],
            rows + [CALLS[3], rows[17]],
            rows[:2] + [CALLS[0]] + rows[2:],
            rows[:1] + [CALLS[0], rows[0]] + rows[1:],
        ):
            with self.subTest(n=len(extra)), self.assertRaises(ValueError):
                check(trace(extra))
        good = trace(rows)
        for text in ("", good[:-1], good + good, good.replace("\n", "\r\n")):
            with self.assertRaises(ValueError):
                check(text)

    def test_press_only_at_the_lock(self):
        for i, state, supplies in ((0, "0 0", None), (15, SILVER, BOTH)):
            for pose in ("512 3900 2049 0", "512 4096 2049 3.14", "512 4096 2200 0"):
                rows = fixture.route()
                rows[i] = sample(state, pose, supplies=supplies)
                with (
                    self.subTest(i=i, pose=pose),
                    self.assertRaisesRegex(ValueError, "lock approach"),
                ):
                    check(trace(rows))

    def test_blocked_walk_and_passage(self):
        rows = fixture.route()
        with self.assertRaisesRegex(ValueError, "blocked approach"):
            check(trace(rows[:7] + rows[12:]))
        early = rows[:16] + rows[18:] + [rows[15]] + rows[16:18]
        with self.assertRaisesRegex(ValueError, "passage"):
            check(trace(early))
        rows[21] = sample(SILVER, f"-220 {WEST}", supplies=BOTH)
        with self.assertRaisesRegex(ValueError, "passage"):
            check(trace(rows))

    def test_inventory_and_private_script_stay_consistent(self):
        for i, bad in [
            (0, sample("0 0", supplies="1 0")),
            (2, sample(SILVER)),
            (3, sample(SILVER, "1024 610 2074 3.14")),
            (12, sample(BOTH)),
            (15, sample(BOTH)),
            (17, sample("0 0", supplies=BOTH)),
        ]:
            rows = fixture.route()
            rows[i] = bad
            with self.subTest(i=i), self.assertRaises(ValueError):
                check(trace(rows))
        # The engine would count here if it still ran the attached script.
        for row in (2, 6, 15, 17):
            for i in range(10):
                rows = fixture.route()
                fields = rows[row].split()
                fields[6 + i] = "1"
                rows[row] = " ".join(fields)
                with self.subTest(row=row, index=i), self.assertRaises(ValueError):
                    check(trace(rows))

    def test_the_trial_must_end_with_its_stop(self):
        good = trace(fixture.route())
        stop = good.splitlines()[-1]
        for bad in ("unexpected activation effect", f"{stop} x", stop[:-4] + "sample"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                check(good.replace(stop, bad))
        for text in (good.replace(stop + "\n", ""), good[:-1], good + "x"):
            with self.subTest(end=text[-40:]), self.assertRaises(ValueError):
                check(text)

    def test_samples_close_to_each_press(self):
        # The position is known only at the samples. Shift everything after one
        # row, so that the clock stays valid and only a single gap grows.
        rows = trace(fixture.route()).splitlines()
        first = next(i for i, row in enumerate(rows) if " press 1 " in row)
        for start, late in ((first, 9000), (first + 1, 9000)):
            for extra, valid in ((late, True), (late + 1, False)):
                shifted = [
                    row
                    if i < start
                    else re.sub(
                        r"( sample | press \d )(\d+)",
                        lambda m, extra=extra: f"{m[1]}{int(m[2]) + extra}",
                        row,
                    )
                    for i, row in enumerate(rows)
                ]
                text = "\n".join(shifted) + "\n"
                with self.subTest(start=start, extra=extra):
                    if valid:
                        self.assertEqual(check(text), 4)
                    else:
                        with self.assertRaisesRegex(ValueError, "too far"):
                            check(text)

    def test_live_session(self):
        session = (trace(fixture.route()), NONCE, "452", "1360", QUEST)
        with (
            TemporaryDirectory() as work,
            patch.object(press.activate, "digest") as digest,
            patch.object(press.play.player, "session", return_value=session),
            patch.object(
                press.activate.verify_search, "evidence", return_value=1
            ) as searched,
        ):
            root = Path(work)
            (root / "activate.bin").write_bytes(b"fixture")
            token = root / "activate20.txt"
            with self.assertRaises(OSError):
                press.verify(root, NONCE)
            for bad in ("0" * 32 + "\n", NONCE, NONCE + "\r\n"):
                token.write_bytes(bad.encode("ascii"))
                with self.assertRaises(ValueError):
                    press.verify(root, NONCE)
            token.write_text(NONCE + "\n")
            self.assertEqual(press.verify(root, NONCE), 4)
            digest.assert_called_once_with(b"fixture")
            searched.assert_called_once_with(root, NONCE, False)
            searched.return_value = 0
            with self.assertRaises(ValueError):
                press.verify(root, NONCE)
            searched.return_value = 1
            for name in ("activate19.txt", "play17.txt", "effects16.txt"):
                (root / name).write_text(NONCE + "\n")
                with self.subTest(name=name), self.assertRaises(ValueError):
                    press.verify(root, NONCE)
                (root / name).unlink()
            digest.side_effect = ValueError("Unexpected activation scripts")
            with self.assertRaisesRegex(ValueError, "activation scripts"):
                press.verify(root, NONCE)
