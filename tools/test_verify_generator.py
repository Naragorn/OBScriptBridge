"""Refute wrong gate state, movement, signed cells or scheduler evidence."""

import hashlib
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import generator_fixture
import verify_generator

NONCE = "7" * 32
FORM = 0x0D000ED3
SEED_CELLS = (
    "0,19,2,-640,4 1,19,10,-640,0 2,19,1026,-640,0 3,18,3,-512,0 "
    "3,19,12,-512,0 4,18,10,-512,197 5,18,10,-512,198 6,18,10,-512,0 "
    "7,18,10,-512,0 8,18,1026,-512,0 9,18,1026,-384,0 9,19,0,0,15 "
    "10,10,2,0,0 10,18,9,-256,0 10,19,5,-256,13 10,20,1025,-256,0 "
    "10,21,6,-128,0 11,10,10,0,38 11,19,0,0,15 11,20,0,0,15 11,21,10,-128,0 "
    "12,9,0,0,15 12,10,10,0,13 12,11,0,0,15 12,13,0,0,15 12,18,3,-128,0 "
    "12,19,5,-128,0 12,20,5,-128,14 12,21,12,-128,0 13,10,9,0,0 "
    "13,11,5,0,37 13,12,5,0,0 13,13,5,0,13 13,14,5,0,70 13,15,5,0,69 "
    "13,16,5,0,102 13,17,6,0,0 13,18,10,-128,0 13,20,0,0,15 14,13,0,0,15 "
    "14,15,3,0,0 14,16,5,0,101 14,17,12,0,0 14,18,10,-128,0 15,15,10,0,0 "
    "15,18,10,-128,0 15,21,0,0,15 16,15,10,0,0 16,18,9,-128,0 "
    "16,19,5,-128,0 16,20,5,-128,0 16,21,5,-128,13 16,22,6,-128,0 "
    "17,15,10,0,134 17,21,0,0,15 17,22,10,-128,0 18,15,10,0,133 "
    "18,22,1026,-128,0 19,15,9,0,0 19,16,5,0,0 19,17,5,0,0 19,18,5,0,0 "
    "19,19,5,0,166 19,20,5,0,165 19,21,5,0,0 19,22,12,0,0"
)
TRACE = f"""GEN5 {NONCE} 480 {FORM} 48 475039447 16
case 11 24 20 33 15 2 2 2 2 0 0 4 10 12 1 0 0 2734522223
cells 10,10,1,0,0 10,11,1028,-128,0 10,12,4,-128,0
case 22 24 20 33 15 2 2 2 2 0 0 4 12 10 2 0 0 2700383503
cells 10,10,2,0,0 11,10,1032,-128,0 12,10,8,-128,0
case 44 24 20 33 15 2 2 2 2 0 0 4 10 8 4 0 0 3329146235
cells 10,8,1,-128,0 10,9,1025,-128,0 10,10,4,0,0
case 88 24 20 33 15 2 2 2 2 0 0 4 8 10 8 0 0 3826798235
cells 8,10,2,-128,0 9,10,1026,-128,0 10,10,8,0,0
case 111 24 20 33 15 3 3 3 3 0 0 6 10 13 1 0 0 67642733
cells 10,10,1,0,0 10,11,1028,-128,0 10,12,1028,-256,0 10,13,4,-256,0
case 1142 24 20 33 15 4 3 3 3 0 1 6 10 11 0 0 0 1013148760
cells 10,10,1,0,0 10,11,1029,-128,0 10,12,4,-128,0
case 111 25 20 33 14 3 0 3 3 1 0 8 10 13 1 0 1 3466188885
cells 10,10,1,0,0 10,11,5,0,38 10,12,5,0,37 10,13,4,0,0
case 222 25 20 33 14 3 0 3 3 1 0 8 13 10 2 0 1 4233549401
cells 10,10,2,0,0 11,10,10,0,38 12,10,10,0,37 13,10,8,0,0
case 444 25 20 33 14 3 0 3 3 1 0 8 10 7 4 0 1 3187014938
cells 10,7,1,0,0 10,8,5,0,37 10,9,5,0,38 10,10,4,0,0
case 888 25 20 33 14 3 0 3 3 1 0 8 7 10 8 0 1 1713237337
cells 7,10,2,0,0 8,10,10,0,37 9,10,10,0,38 10,10,8,0,0
case 11111 25 20 33 14 5 0 5 5 2 0 14 10 15 1 0 2 557742852
cells 10,10,1,0,0 10,11,5,0,38 10,12,5,0,37 10,13,5,0,70 10,14,5,0,69 10,15,4,0,0
case 111 25 20 33 15 3 0 3 3 0 0 8 10 13 1 0 0 2789535414
cells 10,10,1,0,0 10,11,5,0,0 10,12,5,0,0 10,13,4,0,0
case 1142 25 19 32 14 4 0 3 3 0 0 8 10 11 0 0 0 143893258
cells 9,11,0,0,15 10,10,1,0,0 10,11,5,0,14 10,12,4,0,0 11,11,0,0,15
case 222 25 19 33 14 3 0 3 3 0 0 10 13 10 2 0 0 2478469050
cells 10,10,2,0,0 11,9,0,0,15 11,10,10,0,13 11,11,0,0,15 12,9,0,0,15 12,10,10,0,13 12,11,0,0,15 13,10,8,0,0
case 1248 25 20 33 15 4 0 4 4 0 0 8 10 10 0 0 0 2946572485
cells 10,10,3,0,0 10,11,6,0,0 11,10,9,0,0 11,11,12,0,0
case 11248222 25 20 33 14 8 0 8 8 0 0 18 13 11 2 0 0 4205148420
cells 10,10,1,0,0 10,11,7,0,20 10,12,6,0,0 11,11,11,0,0 11,12,12,0,0 12,11,10,0,20 13,11,8,0,0
auto 1111 25 20 33 14 4 0 4 4 1 0 16 10 29 1 2 1 1019216464 5 5 1 1 0 4
cells 10,25,1,0,0 10,26,5,0,38 10,27,5,0,37 10,28,5,0,20 10,29,4,0,4
auto 1111 24 20 33 15 4 4 4 4 0 0 13 10 29 1 0 0 3766533770 5 5 1 1 0 4
cells 10,25,1,0,0 10,26,1028,-128,0 10,27,1028,-256,0 10,28,1028,-384,0 10,29,4,-384,4
auto 1111 25 19 32 14 4 0 4 4 0 0 19 10 29 1 0 0 1705209593 5 5 1 1 0 4
cells 9,26,0,0,15 9,27,0,0,15 9,28,0,0,15 10,25,1,0,0 10,26,5,0,14 10,27,5,0,14 10,28,5,0,14 10,29,4,0,4 11,26,0,0,15 11,27,0,0,15 11,28,0,0,15
seed 2221111111244222221111111888444488881118844488888881888 6 55 9 55 55 6 0 306 0 19 8 0 6 326638915 56 56 0 1 0 55
cells {SEED_CELLS}
restored 63
PASS 20
"""


class GeneratorTraceTest(unittest.TestCase):
    def check(self, text):
        return verify_generator.check(text, NONCE, 480, FORM)

    def test_exact_cases(self):
        self.assertEqual(self.check(TRACE), 20)

    def test_seed_draw_order(self):
        rolls = verify_generator.percentages(6)
        self.assertEqual(
            [next(rolls) for _ in range(12)],
            [14, 14, 50, 86, 30, 96, 0, 77, 50, 18, 78, 47],
        )
        with self.assertRaises(ValueError):
            verify_generator.seeded_run(1)  # Requires a retry, outside this probe.

    def test_reject_altered_scheduler_and_seed(self):
        for old, new in (
            ("seed 222", "seed 122"),
            (" 6 55 9 55", " 7 55 9 55"),
            (" 306 0 19", " 305 0 19"),
            ("56 56 0 1 0 55", "57 57 0 1 0 55"),
            ("326638915", "326638914"),
            ("0,19,2,-640,4", "0,19,2,-640,0"),
            ("12,20,5,-128,14", "12,20,5,-128,13"),
            ("13,14,5,0,70", "13,14,5,0,69"),
        ):
            with self.subTest(change=new), self.assertRaises(ValueError):
                self.check(TRACE.replace(old, new, 1))

    def test_recheck_reserved_activator_after_connection(self):
        tunnel = verify_generator.Tunnel(verify_generator.GATES, (10, 10))
        for move in (1, 1, 2, 4, 8):
            tunnel.move(move)
        self.assertEqual(tunnel.pending, (10, 11))
        self.assertEqual(tunnel.tiles[tunnel.pending], 7)
        for move in (2, 2, 2):
            tunnel.move(move)
        self.assertIsNone(tunnel.pending)
        self.assertEqual(tunnel.gates, 0)
        self.assertEqual(tunnel.events, {(10, 11): 20, (12, 11): 20})

    def test_reject_stale_marker_and_limit_gate_count(self):
        for count, first, expected in ((0, 15, 0), (15, 20, 15), (14, 20, 15)):
            tunnel = verify_generator.Tunnel(verify_generator.GATES, (10, 10))
            tunnel.gates = count
            for move in (1, 1):
                tunnel.move(move)
            tunnel.events[tunnel.pending] = first
            tunnel.move(1)
            self.assertIsNone(tunnel.pending)
            self.assertEqual(tunnel.gates, expected)
            if count == expected:
                self.assertEqual(tunnel.events, {(10, 11): first, (10, 12): 20})
            else:
                self.assertEqual(tunnel.events, {(10, 11): 486, (10, 12): 485})

    def test_require_exact_cells_with_unchanged_digests(self):
        for old, new in (
            ("9,26,0,0,15 ", ""),
            ("10,29,4,-384,4", "10,29,4,384,4"),
            ("10,11,7,0,20", "10,11,7,0,38"),
            ("10,10,3,0,0 10,11,6,0,0", "10,11,6,0,0 10,10,3,0,0"),
            ("cells 10,8", "cells 0,0,0,0,0 10,8"),
            ("cells 8,10,2,-128,0", "cells 8,10,2,-128,0 8,10,2,-128,0"),
            ("11,28,0,0,15", "11,28,0,0,15 "),
        ):
            with self.subTest(change=new), self.assertRaises(ValueError):
                self.check(TRACE.replace(old, new, 1))

    def test_registry(self):
        tiles = verify_generator.TILES
        self.assertEqual(len(tiles), 48)
        self.assertEqual(tiles[8], (0, 270, 0))
        self.assertEqual(tiles[1028], (29, 180, 0))
        self.assertNotIn(1031, tiles)

    def test_reject_changed_or_truncated_evidence(self):
        rows = TRACE.splitlines(keepends=True)
        for i, row in enumerate(rows):
            fields = row.split()
            # Change one column per row, including early exits and both gate counters.
            field = i % len(fields)
            changed = fields.copy()
            changed[field] = "99999"
            for bad in ("", row + row, " ".join(changed) + "\n"):
                with self.subTest(line=i, change=bad), self.assertRaises(ValueError):
                    self.check(TRACE.replace(row, bad))
        for bad in (
            TRACE.replace(" 5 5 1 1 0 4", "", 1),
            TRACE.replace(" 5 5 1 1 0 4", " 5 5 1 1 1 4", 1),
            TRACE.replace("1019216464", "1019216465"),
            TRACE.replace(" 4 3 3 3 0 1 6", " 4 3 3 3 0 0 6"),
            TRACE.replace(" 4 0 3 3 0 0 8", " 4 0 3 3 0 1 8"),
            TRACE.replace("475039447", "475039448"),
            TRACE.replace(" 2 1 1019216464", " 0 1 1019216464"),
            TRACE.replace("\n", "\r\n"),
            TRACE.rstrip(),
            TRACE + "\n",
        ):
            with self.assertRaises(ValueError):
                self.check(bad)

    def test_bind_to_verified_launch_and_input(self):
        payload = b"synthetic generator bytes"
        expected = hashlib.sha256(payload).hexdigest()
        with (
            TemporaryDirectory() as name,
            patch("verify_chain.verify") as base,
            patch.object(generator_fixture, "DIGEST", expected),
        ):
            root = Path(name)
            quest = f"QUEST2 {NONCE} 480 {FORM} 1465 1694\n"
            (root / "quest.txt").write_bytes(quest.encode())
            evidence = root / "generator.txt"
            evidence.write_bytes(TRACE.encode())
            binary = root / "generator.bin"
            binary.write_bytes(payload)
            self.assertEqual(verify_generator.verify(root, NONCE), 20)
            base.assert_called_once_with(root, NONCE, host=False)
            for stale in (
                TRACE.replace(" 480 ", " 484 "),
                TRACE.replace(str(FORM), str(FORM + 1)),
                TRACE.replace(NONCE, "2" * 32),
            ):
                evidence.write_bytes(stale.encode())
                with self.assertRaises(ValueError):
                    verify_generator.verify(root, NONCE)
            evidence.write_bytes(TRACE.replace(" 480 ", " 0 ").encode())
            (root / "quest.txt").write_bytes(quest.replace(" 480 ", " 0 ").encode())
            self.assertEqual(verify_generator.verify(root, NONCE, host=True), 20)
            base.assert_called_with(root, NONCE, host=True)
            binary.write_bytes(b"modified")
            with self.assertRaises(ValueError):
                verify_generator.verify(root, NONCE, host=True)
            binary.unlink()
            with self.assertRaises(OSError):
                verify_generator.verify(root, NONCE, host=True)
