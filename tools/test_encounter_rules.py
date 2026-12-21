"""Public tests use synthetic records and the independent keyed-room model."""

import struct
import unittest
from pathlib import Path
from unittest.mock import patch

import encounter_rules as rules
import keyhole_script as tes


def leveled(entries, chance=0, flags=3):
    return [
        (b"LVLD", bytes([chance])),
        (b"LVLF", bytes([flags])),
        *((b"LVLO", struct.pack("<h2xIh2x", *row)) for row in entries),
    ]


class EncounterRules(unittest.TestCase):
    def test_gold_and_silver_branches(self):
        for seed, markers, boss_index, difficulty, slot in [
            (
                1871,
                ((4, 21), (4, 22), (4, 23), (5, 22), (5, 23), (6, 23), (8, 26)),
                5,
                3,
                46,
            ),
            (66468, ((4, 22), (5, 26), (6, 22), (6, 23)), 1, 2, 41),
        ]:
            with self.subTest(seed=seed):
                branch = rules.branch(seed)
                self.assertEqual(branch.markers, markers)
                self.assertEqual(branch.boss_index, boss_index)
                self.assertEqual(branch.difficulty, difficulty)
                self.assertEqual(branch.slot, slot)

    def test_bad_seed_and_untrusted_file_fail_closed(self):
        with self.assertRaises(ValueError):
            rules.branch(1)
        with (
            patch.object(Path, "read_bytes", return_value=b"changed"),
            self.assertRaisesRegex(ValueError, "MOO"),
        ):
            rules.select(Path("modified.esp"), 1871)

    def test_ordinal_is_one_based_before_selecting_sorted_marker(self):
        self.assertEqual(rules.boss_index(7, 0), 0)
        self.assertEqual(rules.boss_index(7, 0.99999), 6)
        self.assertEqual(rules.boss_index(1, 0.99), 0)
        for count, fraction in ((0, 0.5), (1, -0.1), (7, 1)):
            with self.assertRaises(ValueError):
                rules.boss_index(count, fraction)

    def test_controlled_level_99_choice_respects_chance_and_duplicates(self):
        rows = leveled([(1, 10, 1), (1, 10, 1), (6, 11, 1), (100, 12, 1)], chance=33)
        self.assertEqual(rules.choose(rows, 1, roll=33), 10)
        self.assertEqual(rules.choose(rows, 2), 11)
        for index, roll in ((0, 32), (3, 99), (-1, 99), (0, 100)):
            with self.assertRaises(ValueError):
                rules.choose(rows, index, roll=roll)

    def test_unexpected_list_policy_and_item_count(self):
        for rows in (
            leveled([(1, 10, 1)], flags=1),
            leveled([(1, 10, 2)]),
            leveled([]),
        ):
            with self.assertRaises(ValueError):
                rules.choose(rows, 0)

    def test_boss_and_grunt_lookups_use_distinct_arrays(self):
        code = bytearray(1048)
        refs = (0, 42, 43)
        for offset, slot, ref in [(1008, 1791, 2), (1028, 1792, 1)]:
            struct.pack_into(
                "<HH7xH1xB1xcH", code, offset, 0x1765, 16, slot, 1, b"R", ref
            )
        self.assertEqual(rules.creature_lists(code, refs, 1), (43, 42))
        for at in (1008, 1019, 1022, 1024, 1025, 1039, 1042, 1044, 1045):
            with self.subTest(offset=at), self.assertRaises(ValueError):
                bad = code.copy()
                bad[at] ^= 0x80
                rules.creature_lists(bad, refs, 1)

    def test_rewards_require_matching_key_treasure_and_living_token(self):
        for difficulty, start in ((2, 662), (3, 718)):
            code = bytearray(2150)
            code[start : start + 37] = (
                tes.set_local(15, tes.form(11), is_ref=True)
                + tes.set_local(19, tes.lit(difficulty))
                + tes.set_local(20, tes.form(12), is_ref=True)
            )
            for offset, index in ((1730, 9), (2101, 38)):
                code[offset : offset + 14] = tes.cmd(
                    0x1666, tes.args(tes.ref(index), tes.number(1))
                )
            refs = [0] * 39
            refs[9], refs[11], refs[12], refs[38] = -15, 123, 456, 789
            options = [100, 101]
            options[difficulty - 2] = rules.POTIONS
            rows = {
                (123, b"KEYM"): [],
                (456, b"LVLI"): leveled([(1, 567, 1)]),
                (567, b"LVLI"): leveled([(1, x, 1) for x in options]),
                (789, b"CLOT"): [],
            }
            scripts = {rules.SPAWN: (code, refs), rules.LIVING: (b"", [0, 0, 789])}
            with (
                self.subTest(difficulty=difficulty),
                patch.object(
                    rules,
                    "script",
                    side_effect=lambda _, form, entries=scripts: entries[form],
                ),
                patch.object(
                    rules,
                    "moo_fields",
                    side_effect=lambda _, form, tag, entries=rows: entries[form, tag],
                ),
            ):
                self.assertEqual(rules.rewards(None, difficulty), (123, 789))
                for offset in (start + 5, start + 23, start + 29, 1740, 2111):
                    with self.subTest(offset=offset), self.assertRaises(ValueError):
                        code[offset] ^= 1
                        rules.rewards(None, difficulty)
                    code[offset] ^= 1
                scripts[rules.LIVING] = (b"", [0, 0, 999])
                with self.assertRaises(ValueError):
                    rules.rewards(None, difficulty)

    def test_mismatched_stock_file_is_rejected(self):
        with self.assertRaises(ValueError):
            rules.verify_potion(Path(__file__))


if __name__ == "__main__":
    unittest.main()
