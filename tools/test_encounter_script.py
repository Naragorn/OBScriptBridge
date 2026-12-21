"""Check native encounter commands and reject alternate key sources."""

import struct
import unittest
from pathlib import Path
from unittest.mock import patch

import encounter_script as battle
import keyhole_script as key
from test_keyhole_script import Switch


class ScriptTest(unittest.TestCase):
    def test_only_boss_receives_matching_loot(self):
        for count, index, item in [(7, 5, 0x1000F40), (4, 1, 0x1000F41)]:
            plan = battle.Commands(count, index, item, 0x98496)
            self.assertEqual(
                plan.references, [item, 0x98496, *range(0x1000F60, 0x1000F60 + count)]
            )
            spawn = plan.spawn()
            self.assertEqual(len(spawn), count + 2)
            for i, block in enumerate(spawn[:count]):
                self.assertEqual(struct.unpack("<4H", block), (28, 10 + i, 0x1021, 0))
            for slot, block in enumerate(spawn[count:], 8):
                self.assertEqual(
                    struct.unpack("<5HcHci", block),
                    (28, 10 + index, 0x1002, 10, 2, b"r", slot, b"n", 1),
                )
            self.assertEqual(len(plan.engage()), count)
            for i, block in enumerate(plan.engage()):
                self.assertEqual(
                    struct.unpack("<5HcH", block), (28, 10 + i, 0x1016, 5, 1, b"r", 3)
                )

    def test_every_living_member_blocks_the_exit(self):
        plan = battle.Commands(7, 5, 0x1000F40, 0x98496)
        value = plan.living()
        self.assertEqual(value[:2], b" 7")
        for i in range(7):
            self.assertEqual(
                value[2 + i * 11 : 13 + i * 11],
                b" r" + struct.pack("<H", 10 + i) + b"X.\x10\x00\x00 -",
            )
        self.assertEqual(len(value), 79)

    def test_invalid_assignments(self):
        for n, i, k, p in [
            (0, 0, 0x1000F40, 0x98496),
            (7, -1, 0x1000F40, 0x98496),
            (4, 4, 0x1000F41, 0x98496),
            (4, 1, 0x1000F40, 0x98496),
            (7, 5, 0x1000F40, 0),
        ]:
            with self.assertRaises(ValueError):
                battle.Commands(n, i, k, p)

    def test_no_switch_can_grant_a_key(self):
        stock = (
            key.set_local(6, key.lit(1)),
            key.cmd(16, struct.pack("<HI", 0, 4)) + key.cmd(17),
            [-4, *range(100, 108), -5, 20, 109],
        )
        with (
            patch.object(key, "stock_switch", return_value=stock),
            patch.object(key, "specialize", return_value=key.Rule("Needs a key.", 1)),
        ):
            data = key.dispatch(
                Path("test.esp"), 0x1000F51, 0x1000F40, 0x1000F41, supplies=False
            )
        for owner in (0x1000F3A, 0x1000F3B):
            switch = Switch(data, owner)
            switch.activate()
            self.assertEqual(switch.inventory, {})
            self.assertFalse(any(switch.vars))
