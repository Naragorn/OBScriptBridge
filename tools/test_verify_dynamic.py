"""Cross-check the two layouts with hand-specified rooms, events and walks."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import verify_dynamic
import world_fixture

NONCE = "f" * 32
WHO = f"{NONCE} 480 1388 "
QUEST = 0x0D000ED3
POOL_LOG = (
    "parked refs=91 paired=0 entries=0 3d=0\n"
    "readback refs=91 paired=0 entries=0 3d=0\n"
    "inspect refs=91 paired=91 entries=91 3d=91\n"
)
ANGLES = {0: "0", 90: "1.57079637", 180: "3.14159274", 270: "4.71238899"}


def layout(seed):
    if seed == 1871:
        left, bottom, door = 4, 21, 5
        rows = [
            [32, 48, 48, 48, 16],
            *[[96, 240, 240, 240, 144]] * 4,
            [64, 196, 192, 192, 128],
        ]
        events = {(3, 28): 37, (4, 28): 44, (4, 24): 17, (6, 21): 18}
        actors = [(4, 21), (4, 22), (4, 23), (5, 22), (5, 23), (6, 23), (8, 26)]
    else:
        left, bottom, door = 1, 22, 4
        rows = [
            [32, 48, 48, 48, 48, 16],
            *[[96, 240, 240, 240, 240, 144]] * 3,
            [64, 192, 192, 196, 192, 128],
        ]
        events = {
            (2, 28): 37,
            (3, 28): 43,
            (1, 22): 18,
            (1, 23): 17,
            (2, 23): 16,
            (3, 23): 16,
            (5, 24): 17,
        }
        actors = [(4, 22), (5, 26), (6, 22), (6, 23)]
    events.update(dict.fromkeys(actors, 40))
    events.update({(0, 28): 4, (15, 29): 4, (door, 27): 39})
    tiles = {(x, 28): 10 for x in range(1, 15)}
    tiles.update({(15, y): 5 for y in range(24, 28)})
    tiles.update(
        {
            (0, 28): 2,
            (door, 28): 14,
            (door, 27): 5,
            (15, 23): 1,
            (15, 28): 13,
            (15, 29): 4,
        }
    )
    for y, row in enumerate(rows, bottom):
        for x, mask in enumerate(row, left):
            tiles[x, y] = 2048 + mask
    return tiles, events


def world(seed, quest=QUEST):
    tiles, events = layout(seed)
    ox, oy = (5, 22) if seed == 1871 else (4, 23)
    lines = [f"WORLD8 {WHO}{quest} {seed}", "roots 2 34 66"]
    parts = []
    for (x, y), tile in sorted(tiles.items()):
        lines.append(f"tile {x} {y} {tile} 0 {events.get((x, y), 0)}")
        parts.extend(world_fixture.tile_parts((x - ox) * 512, (y - oy) * 512, tile))
    ref = quest + 3
    for base in sorted({p.base for p in parts}):
        for p in parts:
            if p.base == base:
                lines.append(
                    f"ref {ref} {base} {1024 + p.x} {1024 + p.y} {2048 + p.z} {ANGLES[p.yaw]}"
                )
                ref += 1
    return "\n".join([*lines, "PASS 91", "INSPECT 91", ""])


def walk(seed, delta=0):
    shift = 0 if seed == 1871 else -512
    wall = 3153.08 + shift + delta
    samples = [(0, 28), (950, 28), (2550 + shift, 2), (wall, 6), (wall, 6), (920, 28)]
    rows = ["armed", "ready", f"1 build {seed} 91", "2 inspect 91"]
    for i, (y, z) in enumerate(samples, 3):
        rows.append(f"{i} position {i * 1000} 20 197364 1024 {1024 + y} {2048 + z} 0")
    return "".join(WHO + row + "\n" for row in [*rows, "9 stop"])


class DynamicTest(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.esp = self.root / "OBScriptBridge.esp"
        self.esp.write_bytes(b"parked")
        self.altar = self.root / "AltarESPMain.esp"
        baseline = patch("verify_dynamic.verify_rooms.verify")
        self.baseline = baseline.start()
        self.addCleanup(baseline.stop)
        pool = patch("verify_dynamic.pool_fixture.generate", return_value=b"parked")
        self.pool = pool.start()
        self.addCleanup(pool.stop)
        self.write("bridge.log", "480 1388 OBSE DataLoaded\n")
        self.write("pool.log", POOL_LOG)
        self.write("quest.txt", f"QUEST2 {NONCE} 480 {QUEST} 1465 1694\n")

    def write(self, name, data):
        (self.root / name).write_bytes(data.encode("ascii"))

    def check(self, seed=1871, scene=None, route=None, quickload=None):
        self.write("world.txt", world(seed) if scene is None else scene)
        self.write("state.log", walk(seed) if route is None else route)
        return verify_dynamic.verify(
            self.root, NONCE, self.esp, self.altar, seed, quickload
        )

    def test_require_all_pairs_after_cell_load(self):
        for damaged in (
            "",
            POOL_LOG.replace("paired=91", "paired=90"),
            POOL_LOG.replace("3d=0", "3d=1"),
            POOL_LOG.replace("entries=91", "entries=0"),
        ):
            self.write("pool.log", damaged)
            with self.assertRaises(ValueError):
                self.check()

    def test_quickload_uses_trial_step_numbers(self):
        extra = "".join(
            f"{WHO}{i} position {i * 1000} 20 197364 1024 {1024 + y} {2048 + z} 0\n"
            for i, (y, z) in enumerate([(305, 28), (920, 28), (2048, 2)], 9)
        )
        route = walk(66468).replace(WHO + "9 stop", extra + WHO + "12 stop")
        steps = (8, 9, 10, 11)
        self.assertEqual(self.check(66468, route=route, quickload=steps), 9)
        with self.assertRaises(ValueError):
            self.check(66468, route=route.replace("1944", "1945", 1), quickload=steps)
        with self.assertRaises(ValueError):
            self.check(66468, route=route, quickload=(6, 7, 8, 9))

    def test_both_layouts_on_same_pool(self):
        for seed in (1871, 66468):
            with self.subTest(seed=seed):
                self.assertEqual(self.check(seed), 6)
                self.baseline.assert_called_with(self.root, NONCE)
                self.pool.assert_called_with(self.altar)

    def test_reject_unverified_baseline_or_pool(self):
        self.esp.write_bytes(b"wrong pool")
        with self.assertRaises(ValueError):
            self.check()
        self.esp.write_bytes(b"parked")
        self.baseline.side_effect = ValueError("invalid rooms")
        with self.assertRaisesRegex(ValueError, "invalid rooms"):
            self.check()

    def test_reject_inconsistent_process_or_unverified_seed(self):
        with self.assertRaises(ValueError):
            self.check(84751)
        self.write("bridge.log", "482 1388 OBSE DataLoaded\n")
        with self.assertRaises(ValueError):
            self.check()

    def test_reference_ids_follow_the_live_load_index(self):
        quest = 0x17000ED3
        self.write("quest.txt", f"QUEST2 {NONCE} 480 {quest} 1465 1694\n")
        self.assertEqual(self.check(scene=world(1871, quest)), 6)
        with self.assertRaises(ValueError):
            self.check(scene=world(1871).replace(str(QUEST), str(quest), 1))

    def test_reject_changed_world_evidence(self):
        original = world(1871)
        for old, new in [
            (NONCE, "0" * 32),
            ("480 1388", "480 1387"),
            (str(QUEST), str(QUEST + 1)),
            ("1871\n", "66468\n"),
            ("2 34 66", "2 2 66"),
            ("2 34 66", "0 34 66"),
            ("2 34 66", "2 34"),
            ("roots", "slots"),
            ("5 27 5 0 39", "5 27 5 0 0"),
            ("5 27 5 0 39", "5 27 5 1 39"),
            ("5 26 2244", "5 26 2240"),
            ("tile 0 28", "tile 1 28"),
            (str(QUEST + 3), str(QUEST + 4)),
            (str(0x1C088), str(0x1C615)),
            ("1024 3072 2048", "1024 2560 2048"),
            ("1.57079637", "1.57079638"),
            ("4.71238899", "nan"),
            ("PASS 91", "PASS 90"),
            ("INSPECT 91\n", ""),
            ("INSPECT 91\n", "INSPECT 91\n\n"),
        ]:
            with self.subTest(old=old, new=new):
                self.assertIn(old, original)
                with self.assertRaises(ValueError):
                    self.check(scene=original.replace(old, new, 1))
        lines = original.splitlines()
        lines[58], lines[59] = lines[59], lines[58]
        with self.assertRaises(ValueError):
            self.check(scene="\n".join(lines) + "\n")

    def test_reject_other_room_and_short_or_long_routes(self):
        for seed, other in [(1871, 66468), (66468, 1871)]:
            with self.subTest(seed=seed):
                with self.assertRaises(ValueError):
                    self.check(
                        seed, scene=world(other).replace(str(other), str(seed), 1)
                    )
                for delta in (-512, -110, 110, 512):
                    with self.assertRaises(ValueError):
                        self.check(seed, route=walk(seed, delta))
                with self.assertRaises(ValueError):
                    self.check(
                        seed, route=walk(other).replace(str(other), str(seed), 1)
                    )

    def test_reject_missing_or_stale_controls(self):
        for old, new in [
            ("1 build 1871", "1 build 66468"),
            ("2 inspect 91", "2 inspect 90"),
            (WHO + "2 inspect 91\n", ""),
            ("3 position", "2 position"),
            ("9 stop", "8 stop"),
            ("3000 20", "3000 21"),
            ("197364", "197365"),
        ]:
            with self.subTest(old=old), self.assertRaises(ValueError):
                self.check(route=walk(1871).replace(old, new, 1))
