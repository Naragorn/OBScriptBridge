"""Refute impossible inventory, gate, plate and movement histories."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import verify_gates
from test_verify_dynamic import NONCE, POOL_LOG, QUEST, WHO, world
from test_verify_gate_objects import evidence


def trial(seed, plate_first=False):
    y = 4096 if seed == 1871 else 3584
    rows = ["armed", "ready", f"1 build {seed} 91", "2 inspect 91"]
    tick = 0
    lock = (0, 0, 0, 0, 0)
    stage = "0 0 0 0 0 0"

    def record(x, at=y, *, sample=True, delay=1000):
        nonlocal tick
        tick += delay
        header = f"{len(rows) - 1} {'sample' if sample else 'position'} {tick} 20 197364 {x} {at} 2051 1.57"
        if sample:
            good, bad, opened, attempts, denied = lock
            gold, silver = (good, bad) if seed == 1871 else (bad, good)
            header += f" {gold} {silver} {opened} {attempts} {denied} {opened} {stage} {gold + opened * (seed == 1871)} {silver + opened * (seed != 1871)}"
        rows.append(header)

    def plate():
        nonlocal stage
        for state, wait, offset in [
            ("2 1 1 0 0 0", 1000, 512),
            ("3 1 1 1 0 0", 3000, 900),
            ("4 1 1 1 1 0", 3000, 900),
            ("5 1 1 0 1 0", 3000, 900),
            ("6 1 1 0 1 0", 3000, 900),
            ("-1 1 0 0 1 1", 3000, 900),
        ]:
            stage = state
            record(1024, y - offset, delay=wait)
        for offset in (700, 500, 300, 100):
            record(1024, y - offset)

    record(512)
    if plate_first:
        plate()
    lock = (0, 0, 0, 1, 1)
    record(512)
    record(200, sample=False)
    record(64)
    record(64.5)
    lock = (0, 1, 0, 1, 1)
    record(1536 if seed == 1871 else 1024, 610)
    lock = (0, 1, 0, 2, 2)
    record(512)
    lock = (1, 1, 0, 2, 2)
    record(1024 if seed == 1871 else 1536, 610)
    lock = (0, 1, 1, 3, 2)
    record(512)
    record(512)
    record(205)
    record(-110)
    record(-300)
    if not plate_first:
        plate()
    rows.append(f"{len(rows) - 1} stop")
    return "".join(WHO + row + "\n" for row in rows)


class GateTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.esp = self.root / "OBScriptBridge.esp"
        self.moo = self.root / "original.esp"
        self.altar = self.root / "AltarESPMain.esp"
        self.esp.write_bytes(b"fixture")
        baseline = patch("verify_gates.verify_rooms.verify")
        self.baseline = baseline.start()
        self.addCleanup(baseline.stop)
        fixture = patch("verify_gates.gate_fixture.generate", return_value=b"fixture")
        self.fixture = fixture.start()
        self.addCleanup(fixture.stop)
        self.write("bridge.log", "480 1388 OBSE DataLoaded\n")
        self.write("quest.txt", f"QUEST2 {NONCE} 480 {QUEST} 1465 1694\n")
        self.write("pool.log", POOL_LOG)

    def write(self, name, data):
        (self.root / name).write_bytes(data.encode("ascii"))

    def check(self, seed=1871, route=None, scene=None):
        self.write("gate.txt", evidence(seed))
        self.write("state.log", trial(seed) if route is None else route)
        self.write("world.txt", world(seed) if scene is None else scene)
        return verify_gates.verify(
            self.root, NONCE, self.esp, self.moo, self.altar, seed
        )

    def test_both_materials_and_plate_orders(self):
        for seed in (1871, 66468):
            for first in (False, True):
                self.assertEqual(self.check(seed, trial(seed, first)), 22)
        self.fixture.assert_called_with(self.altar, self.moo)
        self.baseline.assert_called_with(self.root, NONCE)

    def test_require_baseline_and_actual_sources(self):
        self.esp.write_bytes(b"bad")
        with self.assertRaises(ValueError):
            self.check()
        self.esp.write_bytes(b"fixture")
        for filename, wrong in (
            ("pool.log", POOL_LOG.replace("paired=91", "paired=90")),
            ("bridge.log", "481 1388 OBSE DataLoaded\n"),
        ):
            self.write(filename, wrong)
            with self.assertRaises(ValueError):
                self.check()
            self.write("pool.log", POOL_LOG)
        self.baseline.side_effect = ValueError("invalid rooms")
        with self.assertRaisesRegex(ValueError, "invalid rooms"):
            self.check()

    def test_require_correct_generated_key_and_scene(self):
        with self.assertRaises(ValueError):
            self.check(scene=world(1871).replace(" 0 44\n", " 0 43\n", 1))
        with self.assertRaises(ValueError):
            self.check(
                route=trial(66468).replace("66468", "1871").replace("3584", "4096")
            )

    def test_identity_ticks_and_route(self):
        for old, new in [
            ("armed", "ready"),
            ("2 inspect 91", "2 inspect 90"),
            ("1 build 1871", "1 build 1"),
            ("3 sample", "4 sample"),
            ("20 197364", "21 197364"),
            ("197364", "197365"),
            ("2000 20", "1000 20"),
            (" 2051 ", " nan "),
            (" 64.5 ", " 131 "),
            (" -300 ", " -120 "),
            (" 64 4096 ", " 64 3584 "),
            (" 64.5 ", " -400 "),
            (" stop", " inspect"),
        ]:
            self.mutation(old, new)

    def mutation(self, old, new):
        route = trial(1871)
        self.assertIn(old, route)
        with self.subTest(old=old, new=new), self.assertRaises(ValueError):
            self.check(route=route.replace(old, new, 1))

    def test_refuse_fake_inventory_and_gate_evidence(self):
        for old, new in [
            ("0 0 0 1 1 0 0 0 0 0 0 0 0 0\n", "0 0 0 1 1 1 0 0 0 0 0 0 0 0\n"),
            ("0 1 0 2 2 0 0 0 0 0 0 0 0 1\n", "0 1 0 1 1 0 0 0 0 0 0 0 0 1\n"),
            ("1 1 0 2 2 0 0 0 0 0 0 0 1 1\n", "0 1 0 2 2 0 0 0 0 0 0 0 0 1\n"),
            ("0 1 1 3 2 1 0 0 0 0 0 0 1 1\n", "1 0 1 3 2 1 0 0 0 0 0 0 1 1\n"),
            ("0 1 1 3 2 1 0 0 0 0 0 0 1 1\n", "0 1 1 4 2 1 0 0 0 0 0 0 1 1\n"),
        ]:
            self.mutation(old, new)

    def test_require_the_wrong_key_before_its_refusal(self):
        self.mutation(
            "0 1 0 1 1 0 0 0 0 0 0 0 0 1\n",
            "0 0 0 1 1 0 0 0 0 0 0 0 0 0\n",
        )

    def test_later_samples_do_not_hide_an_early_release(self):
        rows = trial(1871, plate_first=True).splitlines()
        for i in range(5, 11):
            fields = rows[i].split()
            fields[5] = str(i * 500)
            rows[i] = " ".join(fields)
        with self.assertRaises(ValueError):
            self.check(route="\n".join(rows) + "\n")

    def test_require_observed_stages_near_plate_and_continuous_crossing(self):
        for data in (
            trial(1871).replace("1536 610", "1536 4600"),
            trial(1871).replace("512 4096", "8000 4096"),
            trial(1871).replace("1024 3584", "7777 1111"),
            trial(1871).replace("1024 3196", "1024 3584"),
            trial(1871).replace("1024 3996", "1024 3796"),
            trial(1871).replace("1024 3596", "2000 3596"),
            trial(1871).replace("17000 20", "14500 20"),
            trial(1871).replace("3 1 1 1 0 0 1 1\n", "2 1 1 0 0 0 1 1\n"),
            trial(1871, True).replace("17000 20", "15999 20"),
            trial(1871).replace(" -300 ", " -8000 "),
            trial(1871).replace(" -110 4096 ", " -110 3584 "),
        ):
            with self.assertRaises(ValueError):
                self.check(route=data)

    def test_plate_states_and_wait(self):
        for old, new in [
            (" 2 1 1 0 0 0 1 1\n", " 2 1 0 0 0 0 1 1\n"),
            (" 3 1 1 1 0 0 1 1\n", " 3 1 1 0 0 0 1 1\n"),
            (" 4 1 1 1 1 0 1 1\n", " 4 1 1 1 0 0 1 1\n"),
            (" 6 1 1 0 1 0 1 1\n", " 2 1 1 0 0 0 1 1\n"),
            (" -1 1 0 0 1 1 1 1\n", " -1 1 1 0 1 1 1 1\n"),
            ("29000 20", "27999 20"),
        ]:
            self.mutation(old, new)
