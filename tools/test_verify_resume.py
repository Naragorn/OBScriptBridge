"""Exercise the two saves and a real departure from the encounter cell."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import verify_resume
from test_verify_dynamic import NONCE, POOL_LOG, QUEST, WHO, world
from test_verify_encounter import actors, trial
from test_verify_gate_objects import evidence

COLD = "b" * 32


def traces(seed, change=None):
    """Start from the independent encounter history, save before and after loot."""
    rows = [line.split()[3:] for line in trial(seed).splitlines()[4:-1]]
    y = 4096 if seed == 1871 else 3584
    saved = rows[9].copy()
    saved[5:7] = ["512", str(y)]
    # One unsuccessful activation before saving at the switch.
    for row in [saved, *rows[10:]]:
        row[12] = str(int(row[12]) + 1)
        row[13] = "1"
    spent, near, middle, past = rows[-4:]
    outside = ["0", "position", "0", "20", str(0x231AD), "12", "8", "17", "0"]

    def at(x, dy):
        row = spent.copy()
        row[5:7] = [str(x), str(y + dy)]
        return row

    def trace(who, steps):
        lines = ["armed", "ready", f"1 build {seed} 91", "2 inspect 91"]
        tick = 0
        for i, (name, row) in enumerate(steps, 3):
            tick += 3000 if name == "start" else 1000
            values = [str(i), row[1], str(tick), *row[3:]]
            if change and change[0] == name:
                values[change[1]] = str(change[2])
            lines.append(" ".join(values))
        lines.append(f"{len(lines) - 1} stop")
        return "".join(who + line + "\n" for line in lines)

    def blocked(x):
        row = saved.copy()
        row[5] = str(x)
        return row

    warm = [("start", row) for row in rows[:10]]
    warm += [("save_a", saved), *(("first", row) for row in rows[10:])]
    warm += [
        ("restore", saved),
        ("approaching", blocked(340)),
        ("blocked", blocked(25)),
        ("stopped", blocked(25)),
        ("again", rows[11]),
        ("save_b", spent),
        ("replay", near),
        ("replay", middle),
        ("replay", past),
        ("restore_b", spent),
    ]
    cold = [
        ("cold", spent),
        ("near", near),
        ("middle", middle),
        ("past", past),
        ("outside", outside),
        ("entry", at(1024, 0)),
        ("approach", at(1024, -265)),
        ("plate", at(1024, -530)),
        ("front", at(1024, -790)),
        ("inside", at(1024, -1050)),
        *(("wait", at(1024, -1050)) for _ in range(5)),
        ("next", near),
        ("cross", middle),
        ("end", past),
    ]
    return trace(WHO, warm), trace(f"{COLD} 480 1388 ", cold)


class ResumeTest(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        for name in (
            "verify_encounter.verify_rooms.verify",
            "verify_encounter.encounter_fixture.generate",
        ):
            mock = patch(name, return_value=b"fixture")
            self.addCleanup(mock.stop)
            mock.start()

    def check(self, seed=66468, change=None, second=COLD, hashes="aabbb"):
        warm, cold = self.root / "first", self.root / "second"
        for root, nonce, state in zip(
            (warm, cold), (NONCE, second), traces(seed, change), strict=True
        ):
            root.mkdir(exist_ok=True)
            checkpoints = (
                ("save-a", "load-a", "save-b", "load-b")
                if root == warm
                else ("cold-b",)
            )
            digests = hashes[:4] if root == warm else hashes[4:]
            data = {
                "save.log": "".join(
                    f"{nonce} {tag} {value * 64}\n"
                    for tag, value in zip(checkpoints, digests, strict=True)
                ),
                "state.log": state,
                "actor.txt": actors(seed),
                "world.txt": world(seed),
                "gate.txt": evidence(seed),
                "pool.log": POOL_LOG,
                "bridge.log": "480 1388 OBSE DataLoaded\n",
                "quest.txt": f"QUEST2 {NONCE} 480 {QUEST} 1465 1694\n",
                "OBScriptBridge.esp": "fixture",
            }
            for name, value in data.items():
                (root / name).write_bytes(value.replace(NONCE, nonce).encode("ascii"))
        return verify_resume.verify(warm, cold, (NONCE, second), seed, "moo", "altar")

    def test_both_seeds_even_if_proton_recycles_ids(self):
        for seed in (1871, 66468):
            with self.subTest(seed=seed):
                self.assertEqual(self.check(seed), (27, 17))

    def test_distinct_trials(self):
        with self.assertRaises(ValueError):
            self.check(second=NONCE)

    def test_independent_save_digests(self):
        for hashes in ("abbbb", "aabab", "aabbc", "aaaaa", "xxbbb"):
            with self.subTest(hashes=hashes), self.assertRaises(ValueError):
                self.check(hashes=hashes)

    def test_corruption(self):
        for change in (
            ("start", 5, "nan"),
            ("save_a", 13, 0),
            ("restore", 5, 1200),
            ("restore", 10, 1),
            ("restore", 23, 4),
            ("approaching", 5, 120),
            ("stopped", 5, 32),
            ("blocked", 6, 2900),
            ("again", 10, 0),
            ("save_b", 11, 0),
            ("restore_b", 5, 800),
            ("cold", 5, 820),
            ("cold", 23, 3),
            ("cold", 10, 1),
            ("cold", 25 + 11 + 3, 1),
            ("middle", 6, 2000),
            ("outside", 4, 197364),
            ("outside", 0, 3),
            ("outside", 2, 1),
            ("outside", 5, "inf"),
            ("entry", 5, 100),
            ("plate", 5, 2100),
            ("inside", 15, 2),
            ("inside", 26, 0),
            ("wait", 24, 1),
            ("wait", 2, 40000),
            ("next", 16, 0),
            ("wait", 7, -130),
            ("cross", 5, 400),
            ("end", 5, -12),
            ("end", 12, 3),
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.check(change=change)
