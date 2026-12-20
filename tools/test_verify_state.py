"""Refuse stale data, incomplete trials and results from a different thread."""

import unittest

from verify_state import check


class StateTrace(unittest.TestCase):
    def setUp(self):
        self.prefix = "1" * 32 + " 42 21 "
        self.a = "7.5 0 0 1 0 1 1 2 2909906702"
        self.b = "0 -2.25 1 0 1 2 0 2 2655584914"
        self.quest = 0x01000ED3

    def trace(self, steps):
        lines = ["armed", "ready"]
        for i, (op, result) in enumerate(steps, 1):
            lines.append(f"{i} {op} {self.quest} {result}")
        lines.append(f"{len(steps) + 1} stop")
        return "".join(self.prefix + line + "\n" for line in lines)

    def verify(self, text, plan):
        check(text, "1" * 32, 42, 21, self.quest, plan)

    def test_reload_needs_query(self):
        steps = [
            ("query", "empty"),
            ("edit-a", self.a),
            ("edit-b", self.b),
            ("query", self.a),
        ]
        plan = "0ABa"
        data = self.trace(steps)
        self.verify(data, plan)
        for invalid in (
            self.trace(steps[:-1] + [("query", self.b)]),
            self.trace(steps[:-1] + [("edit-a", self.a)]),
            data.replace(" 42 ", " 43 ", 1),
            data.replace(" 21 ", " 22 ", 1),
            data.replace("2909906702", "2909906701"),
            data.replace("ready", "error"),
            data.replace("1" * 32, "2" * 32, 1),
            data.replace(str(self.quest), str(self.quest + 2)),
            data.replace("4 query", "3 query"),
            data.rstrip(),
            data + "extra\n",
        ):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                self.verify(invalid, plan)

    def test_cold_query(self):
        self.verify(self.trace([("query", self.a)]), "a")
