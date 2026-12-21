"""Report only measured dispatches and keep classic comparisons narrow."""

import unittest
from collections import Counter

import audit_moo
from compatibility import Script, Visits, chain, pilot


class ReportTest(unittest.TestCase):
    def test_fragment_and_empty_body(self):
        items = {
            chain.INIT: Script(
                "init", bytes(8000), {392: 0x16}, blocker="opcode-1234@2"
            ),
            44: Script("empty", bytes(4), {0: 29}, blocker="no-block"),
            46: Script(error="invalid body"),
        }
        visits = {chain.INIT: Visits(2, Counter({392: 2}))}
        init, empty, bad = list(audit_moo.rows(items, visits, {}, False))
        self.assertEqual(init["vm"], "fragment")
        self.assertEqual(init["dispatches"], {392: 2})
        self.assertEqual(init["first_static_gap"], "opcode-1234@2")
        self.assertEqual(empty["vm"], "skipped")
        self.assertEqual(empty["first_static_gap"], "no-block")
        self.assertEqual(bad["vm"], "error")
        self.assertEqual(bad["error"], "invalid body")
        self.assertFalse(
            any(row["classic_top_level_cases"] for row in (init, empty, bad))
        )

    def test_classic_results_only_on_the_pair(self):
        scripts = {i: Script() for i in [pilot.SIDES, pilot.TILE, chain.ALCOVE]}
        visits = {i: Visits(2, Counter({16: 2})) for i in scripts}
        counts = {pilot.SIDES: 10, pilot.TILE: 20}
        rows = list(audit_moo.rows(scripts, visits, counts, True))
        self.assertEqual([r["classic_top_level_cases"] for r in rows], [10, 20, 0])
        self.assertTrue(all(r["vm"] == "full-body" for r in rows))
        self.assertTrue(
            all(
                not r["classic_top_level_cases"]
                for r in audit_moo.rows(scripts, visits, counts, False)
            )
        )

    def test_specialized_native_adapter_never_counts_as_vm_execution(self):
        items = {0x0151F5FB: Script(blocker="event-0@4")}
        (plate,) = audit_moo.rows(items, {}, {}, False)
        self.assertEqual(plate["private_adapter"], "plate")
        self.assertEqual(plate["vm"], "skipped")
        self.assertEqual(plate["entries"], 0)

    def test_full_real_suite_as_a_prerequisite(self):
        with self.assertRaises(ValueError):
            audit_moo.check_coverage({pilot.TILE: Script()}, {})
