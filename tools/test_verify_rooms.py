"""Independent small maps and explicit negative controls for the room probes."""

import hashlib
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import rooms_fixture
import verify_rooms

NONCE = "7" * 32
FORM = 0x0D000ED3


def scheduled(name, key, attempts, draws):
    # A horizontal corridor at y=27 intersects the starting tunnel. Every
    # other nonzero point is listed explicitly, including the keyed room.
    cells = {(x, 27): (10, 0) for x in range(1, 29)}
    cells.update(
        {
            (0, 27): (2, 4),
            (29, 27): (8, 4),
            (15, 23): (1, 0),
            (15, 24): (13, 0),
            (15, 25): (5, key + 32),
            (15, 26): (5, 37),
            (15, 27): (15, 0),
            (15, 28): (5, 0),
            (15, 29): (4, 4),
            (14, 24): (10, 39),
            (11, 23): (2080, 40),
            (11, 24): (2144, 0),
            (11, 25): (2112, 0),
            (12, 23): (2096, 0),
            (12, 24): (2288, 40),
            (12, 25): (2240, 0),
            (13, 23): (2064, 17),
            (13, 24): (2200, 0),
            (13, 25): (2176, 40),
        }
    )
    points = " ".join(
        f"{x},{y},{tile},0,{event}" for (x, y), (tile, event) in sorted(cells.items())
    )
    route = " 1:1" * 4 + " 3:8" * 15 + " 2:2" * 14 + " 1:1" * 2
    return (
        f"case {name} 0 3 0 1 0 {key} 35 1 1 0 1 1 1 1 1 1 1 {attempts} 3 {draws} 14\n"
        f"moves{route}\ncells {points}\ndiggers 1:15,29,1 2:29,27,2 3:0,27,8\n"
    )


TRACE = f"""ROOM6 {NONCE} 480 {FORM} 16
{scheduled("iron", 9, 1, 213)}{scheduled("bronze", 10, 2, 214)}{scheduled("silver", 11, 3, 217)}{scheduled("gold", 12, 4, 221)}case front 1 1 1 0 0 0 0 0 0 1 1 1 1 1 0 0 0 0 0 0 4
moves
cells 10,10,10,-128,0 11,7,32,-128,0 11,8,96,-128,0 11,9,96,-128,0 11,10,98,-128,0 11,11,96,-128,0 11,12,64,-128,0 12,7,48,-128,0 12,8,240,-128,0 12,9,240,-128,0 12,10,240,-128,0 12,11,240,-128,0 12,12,192,-128,0 13,7,48,-128,0 13,8,240,-128,0 13,9,240,-128,0 13,10,240,-128,0 13,11,240,-128,0 13,12,192,-128,0 14,7,16,-128,0 14,8,144,-128,0 14,9,144,-128,0 14,10,144,-128,0 14,11,144,-128,0 14,12,128,-128,0
diggers 1:10,10,2
case blocked 0 1 1 0 0 0 0 0 0 1 1 1 0 0 0 0 0 0 0 0 4
moves
cells 10,10,8,-128,0 14,12,0,0,15
diggers 1:10,10,2
case border 0 1 1 0 0 0 0 0 0 1 1 1 0 0 0 0 0 0 0 0 4
moves
cells 28,10,8,0,0
diggers 1:28,10,2
case pending 0 1 1 0 1 0 0 1 1 0 1 1 1 1 1 0 0 0 0 2 4
moves
cells 6,9,32,0,0 6,10,96,0,0 6,11,64,0,0 7,9,48,0,0 7,10,240,0,0 7,11,192,0,0 8,9,16,0,0 8,10,152,0,0 8,11,128,0,0 9,10,10,0,20 10,10,12,0,0
diggers 1:10,10,1
case plate 1 1 1 0 0 0 0 0 1 0 1 1 1 1 1 0 0 0 0 2 4
moves
cells 6,9,32,0,0 6,10,96,0,0 6,11,64,0,0 7,9,48,0,0 7,10,240,0,0 7,11,192,0,0 8,9,16,0,0 8,10,152,0,0 8,11,128,0,0 9,10,10,0,15 10,10,12,0,0
diggers 1:10,10,1
case halfsplit 1 2 2 0 0 0 0 1 0 0 0 0 0 0 0 0 0 0 0 2 0
moves
cells 10,10,8,0,0
diggers 1:10,10,2 2:10,10,4
case nosplit 0 1 1 0 0 0 0 1 0 0 0 0 0 0 0 0 0 0 0 2 0
moves
cells 10,10,8,0,0
diggers 1:10,10,2
case north 1 1 1 0 0 0 0 0 0 1 1 1 1 1 0 0 0 0 0 0 4
moves
cells 9,11,32,0,0 9,12,96,0,0 9,13,64,0,0 10,10,5,0,0 10,11,49,0,0 10,12,240,0,0 10,13,192,0,0 11,11,16,0,0 11,12,144,0,0 11,13,128,0,0
diggers 1:10,10,1
case south 1 1 1 0 0 0 0 0 0 1 1 1 1 1 0 0 0 0 0 0 4
moves
cells 9,7,32,0,0 9,8,96,0,0 9,9,64,0,0 10,7,48,0,0 10,8,240,0,0 10,9,196,0,0 10,10,5,0,0 11,7,16,0,0 11,8,144,0,0 11,9,128,0,0
diggers 1:10,10,4
case west 1 1 1 0 0 0 0 0 0 1 1 1 1 1 0 0 0 0 0 0 4
moves
cells 7,9,32,0,0 7,10,96,0,0 7,11,64,0,0 8,9,48,0,0 8,10,240,0,0 8,11,192,0,0 9,9,16,0,0 9,10,152,0,0 9,11,128,0,0 10,10,10,0,0
diggers 1:10,10,8
case seed1871 0 2 0 1 0 12 21 1 1 0 1 1 1 1 1 1 1 4 2 113 28
moves 1:1 1:1 1:1 1:1 1:1 2:8 2:8 2:8 2:8 2:8 2:8 2:8 2:8 2:8 2:8 2:8 2:8 2:8 2:8 2:8 1:1
cells 0,28,2,0,4 1,28,10,0,0 2,28,10,0,0 3,28,10,0,37 4,21,2080,0,40 4,22,2144,0,40 4,23,2144,0,40 4,24,2144,0,17 4,25,2144,0,0 4,26,2112,0,0 4,28,10,0,44 5,21,2096,0,0 5,22,2288,0,40 5,23,2288,0,40 5,24,2288,0,0 5,25,2288,0,0 5,26,2244,0,0 5,27,5,0,39 5,28,14,0,0 6,21,2096,0,18 6,22,2288,0,0 6,23,2288,0,40 6,24,2288,0,0 6,25,2288,0,0 6,26,2240,0,0 6,28,10,0,0 7,21,2096,0,0 7,22,2288,0,0 7,23,2288,0,0 7,24,2288,0,0 7,25,2288,0,0 7,26,2240,0,0 7,28,10,0,0 8,21,2064,0,0 8,22,2192,0,0 8,23,2192,0,0 8,24,2192,0,0 8,25,2192,0,0 8,26,2176,0,40 8,28,10,0,0 9,28,10,0,0 10,28,10,0,0 11,28,10,0,0 12,28,10,0,0 13,28,10,0,0 14,28,10,0,0 15,23,1,0,0 15,24,5,0,0 15,25,5,0,0 15,26,5,0,0 15,27,5,0,0 15,28,13,0,0 15,29,4,0,4
diggers 1:15,29,1 2:0,28,8
restored 90
PASS 15
"""


class RoomTest(unittest.TestCase):
    def check(self, text):
        return verify_rooms.check(text, NONCE, 480, FORM)

    def test_exact_trace(self):
        self.assertEqual(self.check(TRACE), 15)

    def test_float_range_before_multiplication(self):
        model = verify_rooms.Probe((15, 23), 1)
        fraction = 1074010326 / 2**32
        self.assertEqual(model.rand(3, 6.999, fraction), 4)
        self.assertEqual(model.rand(6.999, 3, fraction), 4)
        self.assertEqual(model.rand(1, 1, 0.9), 1)

    def test_seed_shares_percent_and_rand_stream(self):
        model = verify_rooms.Probe((15, 23), 1, seed=1871)
        self.assertEqual(model.percent(), 23)
        self.assertEqual(model.rand(0, 100), 2)
        self.assertEqual(model.percent(), 67)
        self.assertEqual(model.rand(0, 100), 46)
        self.assertEqual(model.calls, {"draws": 2, "rand": 2})

    def test_keyhole_boundaries(self):
        model = verify_rooms.Probe((10, 10), 1)
        # Integer ratings normalize to 3, 13, 30 and 53, totaling 99.
        for roll, key in ((2, 9), (3, 10), (15, 10), (16, 11), (45, 11), (46, 12)):
            self.assertEqual(model.keyhole((roll + 0.5) / 99), key)

    def test_treasure_threshold(self):
        for roll, event in ((49, 17), (50, None)):
            model = verify_rooms.Probe((10, 10), 1)
            model.bounds = (11, 23, 3, 3)
            model.tiles.update(verify_rooms.rectangle(*model.bounds))
            with patch.object(model, "percent", side_effect=[roll, 99]):
                model.populate(9, 32)
            self.assertEqual(model.events.get((13, 23)), event)

    def test_omit_duplicate_or_damage_line(self):
        for line in TRACE.splitlines(keepends=True):
            for bad in ("", line + line, line.rstrip() + " \n"):
                with self.subTest(line=line[:20]), self.assertRaises(ValueError):
                    self.check(TRACE.replace(line, bad, 1))
        for bad in (TRACE.replace("\n", "\r\n"), TRACE + "\n", TRACE.rstrip()):
            with self.assertRaises(ValueError):
                self.check(bad)

    def test_reject_subtle_differences(self):
        for old, new in (
            (" 16\ncase iron", " 15\ncase iron"),
            ("1:1 3:8", "1:1 2:8"),
            (" 3:0,27,8", " 3:0,27,0"),
            ("0,27,2,0,4", "0,27,2,0,0"),
            (" 221 14", " 220 14"),
            ("15,25,5,0,41", "15,25,5,0,42"),
            ("14,24,10,0,39", "14,24,10,0,20"),
            ("13,23,2064,0,17", "13,23,2064,0,40"),
            ("13,24,2200,0,0", "13,24,152,0,0"),
            ("12,24,2288,0,40", "12,24,2288,0,0"),
            ("11,10,98,-128,0", "11,10,98,0,0"),
            (" 14,12,0,0,15", ""),
            ("case pending 0", "case pending 1"),
            ("9,10,10,0,15", "9,10,10,0,20"),
            ("case halfsplit 1 2 2", "case halfsplit 1 3 3"),
            ("seed1871", "seed1872"),
            ("113 28", "113 27"),
            ("4,24,2144,0,17", "4,24,2144,0,18"),
            ("8,26,2176,0,40", "8,26,2176,0,0"),
            ("5,26,2244,0,0", "5,26,2240,0,0"),
            ("restored 90", "restored 89"),
        ):
            with self.subTest(change=new), self.assertRaises(ValueError):
                self.check(TRACE.replace(old, new, 1))

    def test_bind_launch_and_inputs(self):
        raw = b"synthetic room data"
        with (
            TemporaryDirectory() as name,
            patch("verify_generator.verify") as earlier,
            patch.object(rooms_fixture, "DIGEST", hashlib.sha256(raw).hexdigest()),
        ):
            root = Path(name)
            old = root / "quest.txt"
            evidence = root / "rooms.txt"
            blob = root / "rooms.bin"
            old.write_bytes(f"QUEST2 {NONCE} 480 {FORM} 1465 1694\n".encode())
            evidence.write_bytes(TRACE.encode())
            blob.write_bytes(raw)
            self.assertEqual(verify_rooms.verify(root, NONCE), 15)
            earlier.assert_called_once_with(root, NONCE, host=False)
            for stale in (
                TRACE.replace(" 480 ", " 484 "),
                TRACE.replace(str(FORM), str(FORM + 1)),
                TRACE.replace(NONCE, "2" * 32),
            ):
                evidence.write_bytes(stale.encode())
                with self.assertRaises(ValueError):
                    verify_rooms.verify(root, NONCE)
            old.write_bytes(f"QUEST2 {NONCE} 0 {FORM} 1465 1694\n".encode())
            evidence.write_bytes(TRACE.replace(" 480 ", " 0 ").encode())
            self.assertEqual(verify_rooms.verify(root, NONCE, host=True), 15)
            earlier.assert_called_with(root, NONCE, host=True)
            blob.write_bytes(b"modified")
            with self.assertRaises(ValueError):
                verify_rooms.verify(root, NONCE, host=True)
            blob.unlink()
            with self.assertRaises(OSError):
                verify_rooms.verify(root, NONCE, host=True)
