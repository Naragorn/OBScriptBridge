"""Report only measured dispatches and keep classic comparisons narrow."""

import hashlib
import json
import unittest
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import audit_moo
from compatibility import Script, Visits, chain, pilot

OPEN = 0x01521173
GET_GATE = 0x0151A3B5
ACTIVATE = 0x0151AA8C
EVENT_HITS = {16: 4, 49: 4, 66: 3, 118: 4, 122: 4}
SEARCH_HITS = Counter(
    [
        20,
        53,
        77,
        94,
        112,
        233,
        260,
        272,
        294,
        311,
        352,
        356,
        371,
        294,
        311,
        335,
        348,
        375,
        388,
    ]
    * 2
)
INVENTORY_HITS = {26: 40, 53: 32, 188: 32, 192: 40, 341: 32, 345: 32, 358: 32}
OPEN_HITS = {
    26: 46,
    53: 36,
    72: 4,
    91: 1,
    135: 4,
    141: 3,
    184: 4,
    188: 36,
    192: 46,
    198: 2,
    216: 2,
    341: 36,
    345: 36,
    358: 36,
}
PLAY_HITS = {
    26: 49,
    53: 38,
    72: 6,
    91: 1,
    135: 6,
    141: 5,
    184: 6,
    188: 38,
    192: 49,
    198: 3,
    216: 3,
    227: 1,
    240: 1,
    270: 1,
    282: 1,
    299: 1,
    303: 1,
    337: 1,
    341: 39,
    345: 39,
    358: 39,
}
# Three more calls from the activation event, with one more opening.
CALL_HITS = Counter(PLAY_HITS) - Counter(OPEN_HITS)
ALL_HITS = dict(Counter(PLAY_HITS) + CALL_HITS)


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
        init, empty, bad = list(
            audit_moo.rows(items, visits, {}, False, dict.fromkeys(items, False))
        )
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
        bound = dict.fromkeys(scripts, True)
        rows = list(audit_moo.rows(scripts, visits, counts, True, bound))
        self.assertEqual([r["classic_top_level_cases"] for r in rows], [10, 20, 0])
        self.assertTrue(all(r["vm"] == "full-body" for r in rows))
        self.assertTrue(
            all(
                not r["classic_top_level_cases"]
                for r in audit_moo.rows(scripts, visits, counts, False, bound)
            )
        )

    def test_specialized_native_adapter_never_counts_as_vm_execution(self):
        items = {0x0151F5FB: Script(blocker="event-0@4")}
        (plate,) = audit_moo.rows(items, {}, {}, False, {0x0151F5FB: False})
        self.assertEqual(plate["private_adapter"], "plate")
        self.assertEqual(plate["vm"], "skipped")
        self.assertEqual(plate["entries"], 0)

    def test_ref_probes_require_exact_frame_and_statement_counts(self):
        audit = audit_moo.audit
        visits = {form: Visits(1) for form in audit.FULL | audit.FRAGMENTS.keys()}
        scripts = {form: Script() for form in visits}
        for form, sets in zip(
            sorted(audit.REF_PROBES), (2, 3, 6, 3, 3, 3), strict=True
        ):
            entries = audit.REF_PROBES[form]
            scripts[form].ops = {0: 0x1D, 4: 0x10, 20: 0x16, 55: 0x15, 68: 0x11}
            visits[form] = Visits(
                entries, Counter({20: entries, 55: sets, 68: entries})
            )
        key = audit.GET_KEY
        expected = dict.fromkeys((20, 70, 122, 172, 191, 195, 208), 52)
        expected.update({57: 16, 109: 13, 159: 11, 178: 12})
        visits[key] = Visits(52, Counter(expected))
        visits[OPEN] = Visits(52, Counter(ALL_HITS))
        visits[GET_GATE] = Visits(2, SEARCH_HITS.copy())
        visits[ACTIVATE] = Visits(4, Counter(EVENT_HITS))
        ids = b"".join(form.to_bytes(4, "little") for form in scripts)
        with (
            patch.object(audit, "TOTAL", len(scripts)),
            patch.object(
                audit_moo, "ID_DIGEST", audit_moo.hashlib.sha256(ids).hexdigest()
            ),
        ):
            audit_moo.check_coverage(scripts, visits)
            for entries, hits in [
                (48, expected),
                (52, {**expected, 57: 12, 109: 17}),
                (52, {**expected, 70: 46}),
                (52, {**expected, 209: 1}),
            ]:
                visits[key] = Visits(entries, Counter(hits))
                with (
                    self.subTest(entries=entries, hits=hits),
                    self.assertRaises(ValueError),
                ):
                    audit_moo.check_coverage(scripts, visits)
            visits[key] = Visits(52, Counter(expected))
            for form in (ACTIVATE, GET_GATE):
                good = visits[form]
                visits[form] = Visits(good.entries + 1, good.counts)
                with self.subTest(form=form), self.assertRaises(ValueError):
                    audit_moo.check_coverage(scripts, visits)
                visits[form] = good
            for entries, hits in [
                (40, INVENTORY_HITS),
                (46, OPEN_HITS),
                (49, PLAY_HITS),
                (51, ALL_HITS),
                (52, {**ALL_HITS, 345: 49, 358: 49}),
                (52, {**ALL_HITS, 198: 10}),
                (52, {**ALL_HITS, 202: 3}),
                (52, {**ALL_HITS, 227: 1}),
                (52, {**ALL_HITS, 91: 3, 141: 5}),
                (52, {**ALL_HITS, 216: 3}),
                (52, {**ALL_HITS, 240: 0}),
                (52, {**ALL_HITS, 282: 0}),
                (52, {**ALL_HITS, 286: 1}),
                (52, {**ALL_HITS, 318: 1}),
            ]:
                visits[OPEN] = Visits(entries, Counter(hits))
                with (
                    self.subTest(entries=entries, hits=hits),
                    self.assertRaises(ValueError),
                ):
                    audit_moo.check_coverage(scripts, visits)
            visits[OPEN] = Visits(52, Counter(ALL_HITS))
            for counts in [
                {20: 16, 55: 16, 68: 16},
                {20: 16, 55: 1, 68: 17},
                {20: 16, 68: 16},
                {20: 16, 55: 2, 68: 16, 99: 1},
            ]:
                visits[0x014404FF].counts = Counter(counts)
                with self.subTest(counts=counts), self.assertRaises(ValueError):
                    audit_moo.check_coverage(scripts, visits)
            visits[0x014404FF].counts = Counter({20: 16, 55: 2, 68: 16})
            visits[0x015FBB93].entries -= 1
            with self.assertRaises(ValueError):
                audit_moo.check_coverage(scripts, visits)

    def test_binding_requires_one_matching_observation_for_every_form(self):
        items = {10: Script(bindable=True, ref_parameters=(3,)), 20: Script()}
        observed = audit_moo.check_bindings(items, ["10 1", "20 0"])
        first, second = audit_moo.rows(items, {}, {}, False, observed)
        self.assertTrue(first["host_bound"])
        self.assertEqual(first["ref_parameter_slots"], (3,))
        self.assertFalse(second["host_bound"])
        self.assertEqual(first["vm"], "skipped")
        self.assertEqual(first["entries"], 0)
        for lines in [
            ["10 1"],
            ["10 1", "10 1"],
            ["10 1", "20 0", "30 0"],
            ["10 0", "20 0"],
            ["10 1", "20 1"],
            ["10 2", "20 0"],
            ["10 1", "21 0"],
            ["10 1 1", "20 0"],
        ]:
            with self.subTest(lines=lines), self.assertRaises(ValueError):
                audit_moo.check_bindings(items, lines)

    def test_full_real_suite_as_a_prerequisite(self):
        with self.assertRaises(ValueError):
            audit_moo.check_coverage({pilot.TILE: Script()}, {})

    def test_require_complete_game_ref_evidence_if_present(self):
        with TemporaryDirectory() as temp:
            path = Path(temp)
            self.assertFalse(audit_moo.game_refs(path, "nonce"))
            with self.assertRaises(OSError):
                audit_moo.game_refs(path, "nonce", required=True)
            for name in ("refs.txt", "refs.bin"):
                (path / name).touch()
                with self.assertRaises(OSError):
                    audit_moo.game_refs(path, "nonce")
                (path / name).unlink()
            (path / "refs.bin").touch()
            with patch.object(
                audit_moo.ref_fixture, "verify", return_value=38
            ) as check:
                self.assertTrue(audit_moo.game_refs(path, "nonce"))
                check.assert_called_once_with(path, "nonce")
                check.return_value = 37
                with self.assertRaises(ValueError):
                    audit_moo.game_refs(path, "nonce")

    def test_host_or_old_evidence_never_counts_as_game_ref(self):
        items = {0x015FBB93: Script(), pilot.TILE: Script()}
        bound = dict.fromkeys(items, True)
        counts = {pilot.TILE: 783}
        for classic, refs, expected in [
            (False, False, 0),
            (True, False, 0),
            (True, True, 3),
        ]:
            probe, tile = audit_moo.rows(items, {}, counts, classic, bound, refs)
            self.assertEqual(probe["remastered_ref_cases"], expected)
            self.assertEqual(probe["classic_top_level_cases"], 0)
            self.assertEqual(tile["remastered_ref_cases"], 0)

    def test_require_complete_game_model_evidence_if_present(self):
        with TemporaryDirectory() as temp:
            path = Path(temp)
            self.assertFalse(audit_moo.game_model(path, "nonce"))
            with self.assertRaises(OSError):
                audit_moo.game_model(path, "nonce", required=True)
            for name in ("model.txt", "model.bin"):
                (path / name).touch()
                with self.assertRaises(OSError):
                    audit_moo.game_model(path, "nonce")
                (path / name).unlink()
            (path / "model.txt").touch()
            with patch.object(
                audit_moo.model_fixture, "verify", return_value=8
            ) as check:
                self.assertTrue(audit_moo.game_model(path, "nonce"))
                check.assert_called_once_with(path, "nonce")
                check.return_value = 7
                with self.assertRaises(ValueError):
                    audit_moo.game_model(path, "nonce")

    def test_separate_model_ref_and_classic_evidence(self):
        key = 0x01517A98
        items = {
            key: Script(blocker="missing-invocation-context"),
            0x015FBB93: Script(),
        }
        bound = dict.fromkeys(items, True)
        visits = {key: Visits(8)}
        for classic, refs, model in [
            (False, False, False),
            (True, False, False),
            (True, True, False),
            (True, True, True),
        ]:
            selector, probe = audit_moo.rows(
                items, visits, {}, classic, bound, refs, model
            )
            self.assertEqual(selector["remastered_model_cases"], 8 if model else 0)
            self.assertEqual(selector["private_adapter"], "key selection")
            self.assertEqual(selector["vm"], "full-body")
            self.assertEqual(selector["first_static_gap"], "")
            self.assertEqual(selector["remastered_ref_cases"], 0)
            self.assertEqual(probe["remastered_model_cases"], 0)
            self.assertEqual(probe["remastered_ref_cases"], 3 if refs else 0)
        with self.assertRaises(ValueError):
            list(audit_moo.rows(items, visits, {}, True, bound, False, True))

    def test_inventory_evidence_is_optional_only_if_absent(self):
        with TemporaryDirectory() as temp:
            path = Path(temp)
            self.assertFalse(audit_moo.game_inventory(path, "nonce"))
            with self.assertRaises(OSError):
                audit_moo.game_inventory(path, "nonce", required=True)
            for name in ("inventory.txt", "inventory.bin"):
                (path / name).touch()
                with self.assertRaises(OSError):
                    audit_moo.game_inventory(path, "nonce")
                (path / name).unlink()
            (path / "inventory.txt").touch()
            with patch.object(
                audit_moo.inventory_fixture, "verify", return_value=40
            ) as check:
                self.assertTrue(audit_moo.game_inventory(path, "nonce"))
                check.assert_called_once_with(path, "nonce")
                check.return_value = 39
                with self.assertRaises(ValueError):
                    audit_moo.game_inventory(path, "nonce")

    def test_effects_require_a_separate_verified_capture(self):
        test = audit_moo.game_effects
        path = Path("effects")
        with patch.object(audit_moo.verify_effects, "verify", return_value=6) as proof:
            self.assertFalse(test(None, None))
            with self.assertRaises(ValueError):
                test(None, None, required=True)
            for root, nonce in [(path, None), (None, "nonce"), (path, "")]:
                with self.assertRaises(ValueError):
                    test(root, nonce)
            for game, nonce in [(path.resolve(), "other"), (Path("game"), "nonce")]:
                with self.assertRaises(ValueError):
                    test(path, "nonce", game=game, game_nonce=nonce)
            proof.assert_not_called()
            self.assertTrue(test(path, "nonce", required=True))
            proof.assert_called_once_with(path, "nonce")
            self.assertTrue(test(path, "nonce", game=Path("game"), game_nonce="other"))
            proof.return_value = 5
            with self.assertRaises(ValueError):
                test(path, "nonce")

    def test_play_requires_its_own_complete_game_evidence(self):
        test = audit_moo.game_play
        path = Path("play")
        with patch.object(audit_moo.verify_play, "verify", return_value=3) as proof:
            self.assertFalse(test(None, None))
            with self.assertRaises(ValueError):
                test(None, None, required=True)
            for root, nonce in [(path, None), (None, "n"), (path, "")]:
                with self.assertRaises(ValueError):
                    test(root, nonce)
            for other in ("game", "effects"):
                for root, nonce in [(path.resolve(), "unique"), (Path(other), "n")]:
                    with self.assertRaises(ValueError):
                        test(path, "n", **{other: root, other + "_nonce": nonce})
            proof.assert_not_called()
            self.assertTrue(test(path, "n", required=True))
            proof.assert_called_once_with(path, "n")
            self.assertTrue(
                test(
                    path,
                    "n",
                    game=Path("container"),
                    game_nonce="other",
                    effects=Path("effects"),
                    effects_nonce="another",
                )
            )
            proof.return_value = 2
            with self.assertRaises(ValueError):
                test(path, "n")

    def test_gate_lookup_requires_a_complete_iteration_and_both_breaks(self):
        check = audit_moo.check_search
        check(Visits(2, SEARCH_HITS.copy()))
        with self.assertRaises(ValueError):
            check(Visits(1, SEARCH_HITS.copy()))
        for offset in [*SEARCH_HITS, 264, 268, 286, 370]:
            for delta in (-1, 1):
                counts = SEARCH_HITS.copy()
                counts[offset] += delta
                with (
                    self.subTest(offset=offset, delta=delta),
                    self.assertRaises(ValueError),
                ):
                    check(Visits(2, counts))

    def test_event_requires_every_activation_and_the_latch(self):
        check = audit_moo.check_event
        check(Visits(4, Counter(EVENT_HITS)))
        for entries, hits in [
            (3, EVENT_HITS),
            (4, {**EVENT_HITS, 66: 4}),
            (4, {**EVENT_HITS, 66: 2}),
            (4, {**EVENT_HITS, 118: 3}),
            (4, {**EVENT_HITS, 70: 1}),
        ]:
            with self.subTest(hits=hits), self.assertRaises(ValueError):
                check(Visits(entries, Counter(hits)))

    def test_activation_requires_an_independent_capture(self):
        from argparse import Namespace

        names = ("effects", "play", "search")
        args = Namespace(
            activate=None,
            activate_nonce=None,
            require_activate=False,
            game=Path("game"),
            nonce="game",
            **{name: Path(name) for name in names},
            **{f"{name}_nonce": name for name in names},
        )
        test = audit_moo.game_activate
        self.assertFalse(test(args))
        args.require_activate = True
        with self.assertRaises(ValueError):
            test(args)
        with patch.object(audit_moo.verify_activate, "verify", return_value=4) as proof:
            for other in ("game", *names):
                for path, nonce in ((other, "own"), ("own", other), ("own", "")):
                    args.activate, args.activate_nonce = Path(path), nonce
                    with (
                        self.subTest(path=path, nonce=nonce),
                        self.assertRaises(ValueError),
                    ):
                        test(args)
            proof.assert_not_called()
            args.activate, args.activate_nonce = Path("own"), "own"
            self.assertTrue(test(args))
            proof.return_value = 3
            with self.assertRaises(ValueError):
                test(args)

    def test_press_requires_an_independent_capture(self):
        from argparse import Namespace

        names = ("effects", "play", "search", "activate")
        args = Namespace(
            press=None,
            press_nonce=None,
            require_press=False,
            game=Path("game"),
            nonce="game",
            **{name: Path(name) for name in names},
            **{f"{name}_nonce": name for name in names},
        )
        test = audit_moo.game_press
        self.assertFalse(test(args))
        args.require_press = True
        with self.assertRaises(ValueError):
            test(args)
        with patch.object(audit_moo.verify_press, "verify", return_value=4) as proof:
            for other in ("game", *names):
                for path, nonce in ((other, "own"), ("own", other), ("own", "")):
                    args.press, args.press_nonce = Path(path), nonce
                    with (
                        self.subTest(path=path, nonce=nonce),
                        self.assertRaises(ValueError),
                    ):
                        test(args)
            proof.assert_not_called()
            args.press, args.press_nonce = Path("own"), "own"
            self.assertTrue(test(args))
            proof.return_value = 3
            with self.assertRaises(ValueError):
                test(args)

    def test_saves_require_two_independent_captures(self):
        from argparse import Namespace

        names = ("effects", "play", "search", "activate", "press")
        args = Namespace(
            saves=None,
            saves_nonces=None,
            require_saves=False,
            game=Path("game"),
            nonce="game",
            **{name: Path(name) for name in names},
            **{f"{name}_nonce": name for name in names},
        )
        test = audit_moo.game_saves
        self.assertFalse(test(args))
        args.require_saves = True
        with self.assertRaises(ValueError):
            test(args)
        one, two = Path("one"), Path("two")
        bad = [
            ([one, two], None),
            (None, ["1", "2"]),
            ([one, two], ["1", ""]),
            ([one, two], ["", "2"]),
            ([one, two], ["1", "1"]),
            ([one, one], ["1", "2"]),
            ([one, Path("two/../one")], ["1", "2"]),
        ]
        for name in ("game", *names):
            other = Path(name)
            bad += [([other, two], ["1", "2"]), ([one, other], ["1", "2"])]
            bad += [([one, two], [name, "2"]), ([one, two], ["1", name])]
        with patch.object(audit_moo.verify_saves, "verify", return_value=9) as proof:
            for required in (True, False):
                args.require_saves = required
                for args.saves, args.saves_nonces in bad:
                    with (
                        self.subTest(saves=args.saves, nonces=args.saves_nonces),
                        self.assertRaises(ValueError),
                    ):
                        test(args)
            proof.assert_not_called()
            args.saves, args.saves_nonces = [one, two], ["1", "2"]
            self.assertTrue(test(args))
            proof.assert_called_once_with(one, two, ["1", "2"])
            proof.return_value = 8
            with self.assertRaises(ValueError):
                test(args)

    def test_each_capture_only_supports_its_own_column(self):
        from argparse import Namespace

        names = ("effects", "play", "search", "activate", "press")
        args = Namespace(
            game=None,
            nonce=None,
            saves=None,
            saves_nonces=None,
            require_saves=False,
            locks=None,
            locks_nonces=None,
            require_locks=False,
        )
        for name in names:
            for suffix in ("", "_nonce"):
                setattr(args, name + suffix, None)
            setattr(args, "require_" + name, False)
        self.assertEqual(audit_moo.player_evidence(args), (False,) * 7)
        for i, name in enumerate(names):
            module = getattr(audit_moo, "verify_" + name)
            setattr(args, name, Path(name))
            setattr(args, name + "_nonce", name)
            with patch.object(module, "verify", return_value=module.CASES) as proof:
                found = audit_moo.player_evidence(args)
            proof.assert_called_once_with(Path(name), name)
            self.assertEqual(found, tuple(j == i for j in range(7)))
            setattr(args, name, None)
            setattr(args, name + "_nonce", None)
        args.saves, args.saves_nonces = [Path("a"), Path("b")], ["a", "b"]
        with patch.object(audit_moo.verify_saves, "verify", return_value=9):
            found = audit_moo.player_evidence(args)
        self.assertEqual(found, (False,) * 5 + (True, 0))
        args.saves = args.saves_nonces = None
        args.locks = [Path(str(i)) for i in range(5)]
        args.locks_nonces = [f"n{i}" for i in range(5)]
        with patch.object(audit_moo.verify_locks, "verify_all", return_value=226) as v:
            found = audit_moo.player_evidence(args)
        v.assert_called_once_with(args.locks, args.locks_nonces)
        self.assertEqual(found, (False,) * 6 + (226,))

    def test_locks_require_five_independent_captures(self):
        args = audit_moo.arguments().parse_args(
            ["--esp", "e", "--host", "h", "--out", "o"]
        )
        self.assertEqual(audit_moo.game_locks(args), 0)
        args.require_locks = True
        with self.assertRaises(ValueError):
            audit_moo.game_locks(args)
        roots = [Path(str(i)) for i in range(5)]
        nonces = [f"n{i}" for i in range(5)]
        args.saves, args.saves_nonces = [Path("s"), Path("t")], ["s", "t"]
        args.press, args.press_nonce = Path("p"), "p"
        with patch.object(audit_moo.verify_locks, "verify_all") as proof:
            for bad in (Path("s"), Path("t"), Path("p"), Path("0"), Path("4/../0")):
                args.locks, args.locks_nonces = [*roots[:4], bad], nonces
                with self.subTest(bad=bad), self.assertRaises(ValueError):
                    audit_moo.game_locks(args)
            for bad in ("s", "t", "p", "n0", ""):
                args.locks, args.locks_nonces = roots, [*nonces[:4], bad]
                with self.subTest(bad=bad), self.assertRaises(ValueError):
                    audit_moo.game_locks(args)
            for args.locks, args.locks_nonces in ((roots, None), (None, nonces)):
                with self.assertRaises(ValueError):
                    audit_moo.game_locks(args)
            proof.assert_not_called()

    def test_event_credit_is_separate_from_the_direct_opening(self):
        items = {
            ACTIVATE: Script(blocker="missing-invocation-context"),
            OPEN: Script(),
        }
        visits = {
            ACTIVATE: Visits(4, Counter(EVENT_HITS)),
            OPEN: Visits(52, Counter(ALL_HITS)),
        }
        for live in (False, True):
            event, opener = audit_moo.rows(
                items, visits, {}, False, dict.fromkeys(items, False), activate=live
            )
            self.assertEqual(event["vm"], "full-body")
            self.assertEqual(event["first_static_gap"], "")
            self.assertFalse(event["host_bound"])
            self.assertEqual(event["host_activate_cases"], 4)
            self.assertEqual(event["remastered_activate_cases"], 4 if live else 0)
            self.assertEqual(event["remastered_press_cases"], 0)
            self.assertEqual(event["remastered_save_cases"], 0)
            self.assertNotIn("remastered_activate_cases", opener)
            self.assertEqual(opener["remastered_play_cases"], 0)
            self.assertEqual(opener["host_play_cases"], 3)
            self.assertEqual(opener["host_event_cases"], 3)
            self.assertEqual(opener["host_play_opened"], 2)
            self.assertEqual(opener["host_play_dispatches"], 4)
            self.assertEqual(opener["host_effect_cases"], 6)
            self.assertEqual(opener["host_effect_messages"], 4)
            self.assertEqual(opener["host_inventory_completed"], 32)
            self.assertEqual(opener["host_inventory_stopped_before_remove"], 8)
            self.assertEqual(opener["host_effect_stopped_before_play_group"], 2)

    def test_each_capture_reaches_only_its_own_report_fields(self):
        items = {ACTIVATE: Script(), OPEN: Script()}
        # Option values, nonce attribute, row field and cases of each capture.
        captures = {
            "press": (["a"], "press_nonce", "own", "remastered_press_cases", 4),
            "activate": (
                ["a"],
                "activate_nonce",
                "own",
                "remastered_activate_cases",
                4,
            ),
            "saves": (
                ["a", "b"],
                "saves_nonces",
                ["1", "2"],
                "remastered_save_cases",
                9,
            ),
            "locks": (
                [*"abcde"],
                "locks_nonces",
                [*"12345"],
                "remastered_lock_cases",
                226,
            ),
        }
        for name, (roots, option, nonce, _, _) in captures.items():
            argv = ["--esp", "esp", "--host", "host", "--out", "out"]
            argv += [f"--{name}", *roots, f"--{option.replace('_', '-')}"]
            argv += [*([nonce] if isinstance(nonce, str) else nonce)]
            argv += [f"--require-{name}"]
            args = audit_moo.arguments().parse_args(argv)
            args.esp = Path(__file__)
            digest = hashlib.sha256(args.esp.read_bytes()).hexdigest()

            def exercise(_data, _scripts, _host, work):
                (work / "bindings.txt").write_text("")

            visits = {
                ACTIVATE: Visits(4, Counter(EVENT_HITS)),
                OPEN: Visits(52, Counter(ALL_HITS)),
            }
            bound = dict.fromkeys(items, False)
            with (
                self.subTest(name=name),
                patch.object(pilot, "ESP_SHA256", digest),
                patch.object(pilot, "records", return_value=()),
                patch.object(audit_moo.audit, "TOTAL", 2),
                patch.object(audit_moo.audit, "collect", return_value=items),
                patch.object(audit_moo.audit, "hits", return_value=visits),
                patch.object(audit_moo, "check_coverage"),
                patch.object(audit_moo, "check_bindings", return_value=bound),
                patch.object(audit_moo, "exercise", exercise),
                patch.object(audit_moo.verify_press, "verify", return_value=4),
                patch.object(audit_moo.verify_activate, "verify", return_value=4),
                patch.object(audit_moo.verify_saves, "verify", return_value=9),
                patch.object(audit_moo.verify_locks, "verify_all", return_value=226),
                patch.object(chain, "write_private") as written,
                patch("builtins.print"),
            ):
                audit_moo.run(args)
                files = written.call_args.args[1]
                report = json.loads(files["compatibility.json"])
                for other, (_, key, value, field, cases) in captures.items():
                    own = other == name
                    summary = report["summary"]
                    self.assertEqual(summary[field], cases if own else 0)
                    self.assertEqual(summary[key], value if own else None)
                    self.assertEqual(report["scripts"][0].get(field, 0), summary[field])
                setattr(args, name, None)
                setattr(args, option, None)
                with self.assertRaises(ValueError):
                    audit_moo.run(args)

    def test_press_and_save_credit_change_no_other_field(self):
        items = {
            ACTIVATE: Script(blocker="missing-invocation-context"),
            OPEN: Script(),
        }
        visits = {
            ACTIVATE: Visits(4, Counter(EVENT_HITS)),
            OPEN: Visits(52, Counter(ALL_HITS)),
        }
        bound = dict.fromkeys(items, False)
        event, opener = audit_moo.rows(items, visits, {}, False, bound)
        pressed, same = audit_moo.rows(items, visits, {}, False, bound, press=True)
        self.assertEqual(same, opener)
        self.assertNotIn("remastered_press_cases", opener)
        self.assertEqual(pressed, {**event, "remastered_press_cases": 4})
        saved, same = audit_moo.rows(items, visits, {}, False, bound, saves=True)
        self.assertEqual(same, opener)
        self.assertNotIn("remastered_save_cases", opener)
        self.assertEqual(saved, {**event, "remastered_save_cases": 9})
        locked, same = audit_moo.rows(items, visits, {}, False, bound, locks=7)
        self.assertEqual(same, opener)
        self.assertEqual(locked, {**event, "remastered_lock_cases": 7})

    def test_search_requires_an_independent_capture(self):
        from argparse import Namespace

        args = Namespace(
            search=None,
            search_nonce=None,
            require_search=False,
            game=Path("a"),
            nonce="a",
            effects=Path("b"),
            effects_nonce="b",
            play=Path("c"),
            play_nonce="c",
        )
        test = audit_moo.game_search
        self.assertFalse(test(args))
        args.require_search = True
        with self.assertRaises(ValueError):
            test(args)
        with patch.object(audit_moo.verify_search, "verify", return_value=1) as proof:
            for path, nonce in [
                ("a", "d"),
                ("b", "d"),
                ("c", "d"),
                ("d", "a"),
                ("d", "b"),
                ("d", "c"),
                ("d", ""),
            ]:
                args.search, args.search_nonce = Path(path), nonce
                with self.assertRaises(ValueError):
                    test(args)
            proof.assert_not_called()
            args.search_nonce = "d"
            self.assertTrue(test(args))
            proof.return_value = 0
            with self.assertRaises(ValueError):
                test(args)

    def test_only_the_search_script_receives_search_credit(self):
        scripts = {GET_GATE: Script(), OPEN: Script()}
        for host in (False, True):
            for live in (False, True):
                visits = {GET_GATE: Visits(2, SEARCH_HITS.copy())} if host else {}
                lookup, opener = audit_moo.rows(
                    scripts,
                    visits,
                    {},
                    False,
                    dict.fromkeys(scripts, True),
                    search=live,
                )
                self.assertEqual(lookup["host_search_cases"], 2 * int(host))
                self.assertEqual(lookup["remastered_search_cases"], int(live))
                self.assertNotIn("host_search_cases", opener)
                self.assertNotIn("remastered_search_cases", opener)
                self.assertEqual(opener["remastered_play_cases"], 0)

    def test_unobserved_opening_receives_no_host_play_credit(self):
        for entries, hits in ((0, {}), (40, INVENTORY_HITS), (46, OPEN_HITS)):
            (row,) = audit_moo.rows(
                {OPEN: Script()},
                {OPEN: Visits(entries, Counter(hits))},
                {},
                False,
                {OPEN: True},
            )
            self.assertEqual(row["host_play_cases"], 0)
            self.assertEqual(row["host_play_dispatches"], 0)
            self.assertEqual(row["host_play_opened"], 0)
            self.assertEqual(row["host_effect_cases"], 6 if entries == 46 else 0)

    def test_inventory_entries_completion_and_game_cases_are_separate(self):
        key = 0x01517A98
        items = {OPEN: Script(blocker="unbound-call-01538432@318"), key: Script()}
        bound = dict.fromkeys(items, True)
        visits = {OPEN: Visits(49, Counter(PLAY_HITS)), key: Visits(48)}
        for model, inventory, effects, play in [
            (False, False, False, False),
            (True, False, False, False),
            (True, True, False, False),
            (False, False, True, False),
            (False, False, False, True),
            (True, True, True, False),
            (True, True, True, True),
        ]:
            opener, selector = audit_moo.rows(
                items,
                visits,
                {},
                model,
                bound,
                refs=model,
                model=model,
                inventory=inventory,
                effects=effects,
                play=play,
            )
            self.assertEqual(opener["vm"], "full-body")
            self.assertEqual(opener["entries"], 49)
            self.assertEqual(opener["host_inventory_completed"], 32)
            self.assertEqual(opener["host_inventory_stopped_before_remove"], 8)
            self.assertEqual(opener["host_effect_cases"], 6)
            self.assertEqual(opener["host_effect_messages"], 4)
            self.assertEqual(opener["host_effect_removals"], 2)
            self.assertEqual(opener["host_effect_returned"], 4)
            self.assertEqual(opener["host_effect_stopped_before_play_group"], 2)
            self.assertEqual(opener["remastered_effect_cases"], 6 if effects else 0)
            self.assertEqual(opener["host_play_cases"], 3)
            self.assertEqual(opener["host_play_dispatches"], 2)
            self.assertEqual(opener["host_play_opened"], 1)
            self.assertEqual(opener["remastered_play_cases"], 3 if play else 0)
            self.assertNotIn("host_play_cases", selector)
            self.assertNotIn("remastered_play_cases", selector)
            self.assertNotIn("host_effect_cases", selector)
            self.assertNotIn("remastered_effect_cases", selector)
            self.assertEqual(opener["first_static_gap"], "unbound-call-01538432@318")
            self.assertEqual(opener["private_adapter"], "unlock")
            self.assertEqual(
                opener["remastered_inventory_cases"], 40 if inventory else 0
            )
            self.assertEqual(opener["remastered_model_cases"], 0)
            self.assertEqual(selector["remastered_inventory_cases"], 0)
            self.assertEqual(selector["remastered_model_cases"], 8 if model else 0)
            self.assertNotIn("host_inventory_completed", selector)
            self.assertNotIn("host_inventory_stopped_before_remove", selector)
        with self.assertRaises(ValueError):
            list(
                audit_moo.rows(
                    items, visits, {}, True, bound, refs=True, inventory=True
                )
            )
