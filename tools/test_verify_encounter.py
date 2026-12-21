"""Exercise both encounter layouts with explicit actor and inventory histories."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import verify_encounter as verify
from test_verify_dynamic import NONCE, POOL_LOG, QUEST, WHO, world
from test_verify_gate_objects import evidence


def roster(seed):
    if seed == 1871:
        points = [(1, 1), (1, 2), (1, 3), (2, 2), (2, 3), (3, 3), (5, 6)]
        boss, grunt = 5, 0x1E5EA
    else:
        points = [(2, 1), (3, 5), (4, 1), (4, 2)]
        boss, grunt = 1, 0x1E5F4
    return points, boss, grunt


def actors(seed):
    points, boss, grunt = roster(seed)
    rows = [f"ACTOR10 {WHO}{QUEST} {seed}"]
    for i, (x, y) in enumerate(points):
        form = 0x0D000F60 + i
        base = 0x1E5EC if i == boss else grunt
        rows.append(f"actor {form} {base} {x * 512} {y * 512} 2100 0")
    return "\n".join(rows) + "\n"


def trial(seed, mutations=()):
    gold = seed == 1871
    points, boss, _ = roster(seed)
    size, y = len(points), 4096 if gold else 3584
    lines = ["armed", "ready", f"1 build {seed} 91", "2 inspect 91"]
    tick = 0

    def sample(label, stage, *, delay=3000, x=1024, dy=-1024, taken=0, opened=0):
        nonlocal tick
        tick += delay
        active = stage >= 4
        killed = label == "partial"
        all_dead = label == "dead" or stage >= 6
        living = (size - int(killed or all_dead)) if active and stage < 6 else 0
        hand = int(taken >= 1) - opened
        s = [
            hand if gold else 0,
            0 if gold else hand,
            opened,
            opened,
            0,
            opened,
            -1 if stage == 7 else stage,
            int(stage >= 2),
            int(2 <= stage <= 6),
            int(stage in (3, 4)),
            int(active),
            int(stage == 7),
            0,
            0,
            3 + int(taken == 2),
            living,
        ]
        for i, (px, py) in enumerate(points):
            key = int(active and i == boss and taken == 0)
            s.extend(
                [
                    int(not active),
                    int(all_dead or (killed and i == 0)),
                    key if gold else 0,
                    0 if gold else key,
                    int(active and i == boss and taken < 2),
                    int(active),
                    int(active),
                    int(stage == 5 and not all_dead and i == boss),
                    512 * px,
                    512 * py,
                    2050 if active else 2100,
                ]
            )
        row = [len(lines) - 1, "sample", tick, 20, 197364, x, y + dy, 2051, 0, *s]
        for name, column, value in mutations:
            if name == label:
                row[column] = value
        lines.append(" ".join(map(str, row)))

    sample("idle", 0, dy=0)
    sample("touch", 2, dy=-512)
    sample("markers", 3)
    sample("spawn", 4)
    sample("combat", 5)
    sample("deployed", 5, delay=3000)
    sample("partial", 5, delay=1000)
    sample("dead", 5, delay=1000)
    sample("clear", 6)
    sample("release", 7)
    sample("key", 7, taken=1)
    sample("loot", 7, taken=2)
    sample("switch", 7, x=512, dy=0, taken=2, opened=1)
    sample("near", 7, x=240, dy=0, taken=2, opened=1, delay=1000)
    sample("middle", 7, x=-70, dy=0, taken=2, opened=1, delay=1000)
    sample("past", 7, x=-305, dy=0, taken=2, opened=1, delay=1000)
    lines.append(f"{len(lines) - 1} stop")
    return "".join(WHO + line + "\n" for line in lines)


class EncounterTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.esp = self.root / "OBScriptBridge.esp"
        self.moo = self.root / "moo.esp"
        self.altar = self.root / "AltarESPMain.esp"
        self.esp.write_bytes(b"fixture")
        generator = patch(
            "verify_encounter.encounter_fixture.generate", return_value=b"fixture"
        )
        self.generate = generator.start()
        self.addCleanup(generator.stop)
        baseline = patch("verify_encounter.verify_rooms.verify")
        self.baseline = baseline.start()
        self.addCleanup(baseline.stop)
        self.write("pool.log", POOL_LOG)
        self.write("bridge.log", "480 1388 OBSE DataLoaded\n")
        self.write("quest.txt", f"QUEST2 {NONCE} 480 {QUEST} 1465 1694\n")

    def write(self, name, data):
        (self.root / name).write_bytes(data.encode("ascii"))

    def check(self, seed=1871, *, trace=None, placement=None):
        self.write("gate.txt", evidence(seed))
        self.write("actor.txt", actors(seed) if placement is None else placement)
        self.write("state.log", trial(seed) if trace is None else trace)
        self.write("world.txt", world(seed))
        return verify.verify(self.root, NONCE, self.esp, self.moo, self.altar, seed)

    def test_both_rosters_and_nonzero_starting_potions(self):
        for seed in (1871, 66468):
            self.assertEqual(self.check(seed), 16)
            self.generate.assert_called_with(self.altar, self.moo, seed)
            self.baseline.assert_called_with(self.root, NONCE)

    def test_inventory_order_and_pending_spawn_pairing(self):
        boss = 25 + 5 * 11
        pending = [("spawn", boss + 5, 0), ("spawn", boss + 6, 0)]
        potion_first = [
            ("key", 9, 0),
            ("key", boss + 2, 1),
            ("key", 23, 4),
            ("key", boss + 4, 0),
        ]
        together = [("key", 23, 4), ("key", boss + 4, 0)]
        for changes in (potion_first, together):
            route = trial(1871, pending + changes)
            self.assertEqual(self.check(trace=route), 16)

    def test_inventory_transfer_requires_an_observed_corpse(self):
        boss = 25 + 5 * 11
        premature = [
            mutation
            for label in ("dead", "clear", "release")
            for mutation in [(label, 9, 1), (label, boss + 2, 0)]
        ]
        with self.assertRaisesRegex(ValueError, "Missing dead boss"):
            self.check(trace=trial(1871, premature))

    def test_no_living_group_held_after_one_poll(self):
        # Stage 5 starts at 15000. Everybody is already dead by 20000.
        with self.assertRaisesRegex(ValueError, "sustained living lock"):
            self.check(
                trace=trial(1871, [("deployed", 2, 17998), ("partial", 2, 17999)])
            )

    def test_combat_in_the_inn_does_not_count_as_combat_in_the_arena(self):
        for seed in (1871, 66468):
            points, boss, _ = roster(seed)
            inn = [
                (label, 25 + i * 11 + 10, -130)
                for label in ("spawn", "combat", "deployed", "partial")
                for i in range(len(points))
            ]
            with self.subTest(seed=seed), self.assertRaisesRegex(ValueError, "arena"):
                self.check(seed, trace=trial(seed, inn))
            # A brief transition below the arena is allowed before the first poll.
            early = [r for r in inn if r[0] in ("spawn", "combat")]
            self.assertEqual(self.check(seed, trace=trial(seed, early)), 16)
            for i, offset, value in [
                (boss, 10, -130),
                (0, 10, 1999),
                (0, 10, 2401),
                (0, 8, -769),
                (0, 8, 3201),
                (0, 9, -1),
                (0, 9, 3601),
                (0, 5, 0),
                (0, 6, 0),
                (boss, 5, 0),
                (boss, 6, 0),
                (boss, 7, 0),
            ]:
                # The earlier, still transitioning sample cannot rescue this trace.
                mutation = ("deployed", 25 + i * 11 + offset, value)
                with (
                    self.subTest(seed=seed, mutation=mutation),
                    self.assertRaisesRegex(ValueError, "arena"),
                ):
                    self.check(seed, trace=trial(seed, [mutation]))

    def test_nominal_room_footprint_depends_on_seed(self):
        for seed, left, right, top in (
            (1871, 256, 2816, 3328),
            (66468, -768, 2304, 2816),
        ):
            for x, y in (
                (left, 256),
                (right, top),
                (512 if seed == 1871 else -512, 1024),
            ):
                changes = [("deployed", 33, x), ("deployed", 34, y)]
                with self.subTest(seed=seed, x=x, y=y):
                    self.assertEqual(self.check(seed, trace=trial(seed, changes)), 16)
            for x, y in (
                (left - 1, 1024),
                (right + 1, 1024),
                (1024, 255),
                (1024, top + 1),
                (3000, 1024),
            ):
                changes = [("deployed", 33, x), ("deployed", 34, y)]
                with (
                    self.subTest(seed=seed, x=x, y=y),
                    self.assertRaisesRegex(ValueError, "arena"),
                ):
                    self.check(seed, trace=trial(seed, changes))

    def test_player_level_and_subsequent_live_actor_drop(self):
        for seed in (1871, 66468):
            for mutation in [
                ("deployed", 7, -130),
                ("deployed", 7, 2401),
                ("partial", 25 + 2 * 11 + 10, -130),
            ]:
                with (
                    self.subTest(seed=seed, mutation=mutation),
                    self.assertRaisesRegex(ValueError, "arena"),
                ):
                    self.check(seed, trace=trial(seed, [mutation]))
            # A living fighter may leave via the doorway. Corpses can fall.
            changes = [("partial", 25 + 2 * 11 + 9, 3900), ("partial", 25 + 10, -130)]
            self.assertEqual(self.check(seed, trace=trial(seed, changes)), 16)

    def test_independent_inputs(self):
        for old, new in [
            ("ACTOR10", "ACTOR9"),
            ("480 1388", "480 1399"),
            (str(0x1E5EC), str(0x1E5EA)),
            ("2100 0", "2096 0"),
            (str(0x0D000F60), str(0x0D000F61)),
            ("512 512", "512 513"),
        ]:
            with self.subTest(old=old), self.assertRaises(ValueError):
                self.check(placement=actors(1871).replace(old, new, 1))
        self.write("pool.log", POOL_LOG.replace("paired=91", "paired=90"))
        with self.assertRaises(ValueError):
            self.check()
        self.write("pool.log", POOL_LOG)
        self.esp.write_bytes(b"other")
        with self.assertRaises(ValueError):
            self.check()

    def test_refuse_mutated_evidence(self):
        first = 9 + 16
        boss = first + 5 * 11
        for mutation in [
            ("idle", first, 0),
            ("spawn", first, 1),
            ("spawn", first + 1, 1),
            ("partial", first + 2, 1),
            ("dead", boss + 2, 0),
            ("clear", boss + 1, 0),
            ("dead", boss + 4, 0),
            ("key", boss + 2, 1),
            ("key", 9, 0),
            ("release", boss + 3, 1),
            ("key", 10, 1),
            ("loot", 23, 3),
            ("loot", first + 4, 1),
            ("past", 23, 3),
            ("past", 9, 1),
            ("switch", 21, 1),
            ("switch", 5, 2000),
            ("past", 5, -229),
            ("middle", 6, 2500),
            ("touch", 5, -2000),
            ("clear", 24, 1),
            ("combat", 24, 0),
            ("partial", 24, 4),
            ("combat", 17, 0),
            ("clear", 20, 1),
            ("spawn", first + 9, "nan"),
            ("spawn", first + 5, 2),
            ("spawn", 4, 0),
            ("spawn", 2, 3000),
            ("spawn", 0, 4),
        ]:
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                self.check(trace=trial(1871, [mutation]))

    def test_missing_combat_or_observed_corpse(self):
        for changes in [
            [
                (label, 25 + 5 * 11 + 7, 0)
                for label in ("combat", "deployed", "partial")
            ],
            [(label, 25 + 5 * 11 + 1, 0) for label in ("dead", "clear", "release")],
            [(label, 25 + 5 * 11 + 2, 0) for label in ("dead", "clear", "release")],
            [("key", 9, 0), ("key", 25 + 5 * 11 + 2, 0)],
        ]:
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.check(trace=trial(1871, changes))

    def test_torn_rows_and_wrong_thread(self):
        for old, new in [
            ("480 1388 5 ", "480 1200 5 "),
            ("2050\n", "\n"),
            (" stop", " sample"),
        ]:
            with self.subTest(old=old), self.assertRaises(ValueError):
                self.check(trace=trial(1871).replace(old, new, 1))
