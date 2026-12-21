"""Reject stale, mixed or incomplete evidence for the player key checks."""

import hashlib
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import verify_player_inventory as player
from test_verify_dynamic import NONCE, POOL_LOG, QUEST, WHO, world
from test_verify_gate_objects import evidence


def trial():
    rows = ["armed", "ready", "1 build 1871 91", "2 inspect 91"]
    for step, x, state, keys in (
        (4, 1024, "0 0", "218107712 0 141 218107713 0 141"),
        (7, 1536, "0 1", "218107712 0 141 218107713 1 198"),
        (10, 1024, "1 1", "218107712 1 198 218107713 1 198"),
    ):
        values = f"{state} 0 0 0 0 0 0 0 0 0 0 {state}"
        pose = f"20 197364 {x} 610 2051 3.14159274"
        rows.append(f"{step - 1} sample {step * 1000 - 20} {pose} {values}")
        rows.append(f"{step} keys 218107603 20 {keys}")
        rows.append(f"{step + 1} sample {step * 1000 + 20} {pose} {values}")
    return "".join(WHO + row + "\n" for row in [*rows, "12 stop"])


def check(text):
    return player.check(text, NONCE, 480, 1388, QUEST)


class PlayerTrialTest(unittest.TestCase):
    def test_strict_order_and_identity(self):
        good = trial()
        self.assertEqual(check(good), 6)
        for line in good.splitlines(keepends=True):
            for bad in ("", line + line, line.replace("1388", "1392")):
                with self.subTest(line=line, bad=bad), self.assertRaises(ValueError):
                    check(good.replace(line, bad))
        for old, new in [
            (NONCE, "1" * 32),
            ("480", "484"),
            ("1871", "66468"),
            ("7 keys", "6 keys"),
            ("7 keys", "7 sample"),
            ("9 sample", "9 position"),
            ("12 stop", "13 stop"),
            ("\n", "\r\n"),
            ("12 stop\n", "12 stop"),
        ]:
            with self.subTest(field=old), self.assertRaises(ValueError):
                check(good.replace(old, new))

    def test_both_sides_of_every_check_require_the_same_idle_state(self):
        good = trial()
        for row in good.splitlines():
            if " sample " not in row:
                continue
            for field in range(1, 15):
                values = row.split(" ")
                values[-field] = "1" if values[-field] == "0" else "0"
                with self.subTest(row=row, field=field), self.assertRaises(ValueError):
                    check(good.replace(row, " ".join(values)))
            with self.assertRaises(ValueError):
                check(good.replace(row, row + " 0"))

    def test_key_ids_counts_and_expected_stops(self):
        good = trial()
        for old, new in [
            ("218107603", "218107604"),
            ("218107603 20", "218107603 21"),
            ("218107712", "218107713"),
            ("218107713", "234884929"),
            ("0 141", "1 198"),
            ("1 198", "0 141"),
            ("0 141", "0 91"),
            ("1 198", "1 202"),
            ("0 141", "00 141"),
            ("198\n", "198 0\n"),
        ]:
            with self.subTest(old=old, new=new), self.assertRaises(ValueError):
                check(good.replace(old, new, 1))

    def test_sample_position_time_and_player(self):
        good = trial()
        for old, new in [
            ("20 197364", "21 197364"),
            ("197364", "197365"),
            ("1536 610", "1024 610"),
            ("1536 610", "1_536 610"),
            ("1024 610", "1024 900"),
            ("2051", "2140"),
            ("2051", "nan"),
            ("3.14159274", "inf"),
            ("3.14159274", "3.14159274\t"),
            ("3980", "0"),
            ("4020", "3980"),
            ("6980", "3970"),
        ]:
            with self.subTest(old=old, new=new), self.assertRaises(ValueError):
                check(good.replace(old, new))


class PlayerRunTest(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.write("quest.txt", f"QUEST2 {NONCE} 480 {QUEST} 1465 1694\n")
        self.write("bridge.log", "480 1388 OBSE DataLoaded\n")
        self.write("pool.log", POOL_LOG)
        self.write("world.txt", world(1871))
        self.write("gate.txt", evidence(1871))
        self.write("player.bin", "synthetic input")
        self.write("state.log", trial())
        anchor = patch.object(player.verify_rooms, "verify")
        self.anchor = anchor.start()
        self.addCleanup(anchor.stop)
        digest = hashlib.sha256(b"synthetic input").hexdigest()
        pin = patch.object(player.inventory_fixture, "DIGEST", digest)
        pin.start()
        self.addCleanup(pin.stop)

    def write(self, name, value):
        (self.root / name).write_bytes(value.encode("ascii"))

    def test_same_run_evidence(self):
        self.assertEqual(player.verify(self.root, NONCE), 6)
        self.anchor.assert_called_once_with(self.root, NONCE)
        with self.assertRaises(ValueError):
            player.verify(self.root, "1" * 32)
        self.anchor.side_effect = ValueError("invalid room suite")
        with self.assertRaisesRegex(ValueError, "invalid room suite"):
            player.verify(self.root, NONCE)

    def test_require_complete_world_and_gate_evidence(self):
        for name, value in [
            ("player.bin", "wrong script"),
            ("pool.log", "incomplete"),
            ("world.txt", world(66468)),
            ("gate.txt", evidence(66468)),
            ("bridge.log", "480 1392 OBSE DataLoaded\n"),
            ("bridge.log", "481 1388 OBSE DataLoaded\n"),
            ("quest.txt", f"QUEST2 {NONCE} 481 {QUEST} 1465 1694\n"),
        ]:
            saved = (self.root / name).read_bytes()
            self.write(name, value)
            with self.subTest(name=name), self.assertRaises(ValueError):
                player.verify(self.root, NONCE)
            (self.root / name).write_bytes(saved)
