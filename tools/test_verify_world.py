"""Negative controls for a northbound walk in the generated scene."""

import unittest
from pathlib import Path
from unittest.mock import patch

import verify_world

NONCE = "e" * 32
WHO = NONCE + " 484 1316 "
CELL = str(0x302F4)
TRACE = (
    WHO
    + "armed\n"
    + WHO
    + "ready\n"
    + "".join(
        WHO + f"{i} position {i * 1000} 20 {CELL} 1024 {1024 + y} {2048 + z} 0\n"
        for i, (y, z) in enumerate(
            [(0, 25), (1380, 25), (2550, 1), (3200, 0), (3200, 0), (1450, 25)], 1
        )
    )
    + WHO
    + "7 stop\n"
)


class WalkTest(unittest.TestCase):
    def check(self, trace):
        return verify_world.check(trace, NONCE, 484, 1316)

    def test_out_and_back(self):
        self.assertEqual(self.check(TRACE), 6)

    def test_quickload_control(self):
        samples = [
            (0, 1289, 28, 0),
            (0, 660, 28, 0),
            (0, 1289, 28, 0),
            (0, 1956, 25, 0),
        ]
        verify_world.check_reload(samples, (1, 2, 3, 4))
        for indices in [(0, 2, 3, 4), (1, 3, 2, 4), (1, 2, 3, 5), (1, 2, 3, 3)]:
            with self.subTest(indices=indices), self.assertRaises(ValueError):
                verify_world.check_reload(samples, indices)
        for index, replacement in [
            (1, samples[0]),
            (2, (0, 1289, 27, 0)),
            (2, samples[1]),
            (3, samples[2]),
        ]:
            changed = samples.copy()
            changed[index] = replacement
            with self.subTest(index=index), self.assertRaises(ValueError):
                verify_world.check_reload(changed, (1, 2, 3, 4))

    def test_reject_stale_wrong_cell_and_incomplete_steps(self):
        for old, new in (
            (NONCE, "a" * 32),
            (" 484 ", " 456 "),
            (" 1316 ", " 120 "),
            (" 20 ", " 19 "),
            (" 4 position", " 5 position"),
            (" 4000 ", " 3000 "),
            (CELL, "1"),
            ("7 stop", "7 position"),
            (" 1024 1024 2073 ", " 1024 1024 nan "),
        ):
            with self.subTest(old=old), self.assertRaises(ValueError):
                self.check(TRACE.replace(old, new, 1))

    def test_reject_falls_teleports_and_missing_controls(self):
        for old, new in (
            (" 2404 ", " 4024 "),
            (" 3574 2049 ", " 3574 -900 "),
            (" 4224 ", " 5024 "),
            (" 4224 ", " 3974 "),
            (" 2474 ", " 4204 "),
            (" 1024 3574 ", " 500 3574 "),
        ):
            with self.subTest(old=old), self.assertRaises(ValueError):
                self.check(TRACE.replace(old, new, 1))

    def test_reject_wrong_scene(self):
        with (
            patch("verify_world.world_fixture.generate", return_value=b"expected"),
            patch("pathlib.Path.read_bytes", return_value=b"other"),
            self.assertRaisesRegex(ValueError, "scene"),
        ):
            verify_world.verify(Path("."), NONCE, Path("wrong.esp"), None)
