"""Refute wrong traces, untrusted expectations and mismatched runs using synthetic data."""

import hashlib
import struct
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import refute


class GeometryTest(unittest.TestCase):
    def test_outside_and_transposition(self):
        for x, y in ((-1, 2), (3, 1), (1, -1), (0, 3)):
            self.assertEqual(refute.predict(x, y, 0, 3, 511, 511), (1, 0, 0, 0, 0, 0))
        self.assertEqual(refute.predict(1, 2, 0, 3, 32, 0), (0, 0, 0, 0, 0, 0))
        self.assertEqual(refute.predict(2, 1, 0, 3, 32, 0), (1, 0, 0, 0, 0, 0))

    def test_coordinates_and_order(self):
        self.assertEqual(refute.predict(0, 0, 4, 3, 8, 0), (0, 2, -1, 0, 1, 0))
        self.assertEqual(refute.predict(0, 0, 1, 3, 0, 0), (1, 2, -1, 0, 1, 0))
        self.assertEqual(refute.predict(0, 1, 2, 3, 0, 1), (0, 1, 0, 0, 0, 0))
        self.assertEqual(refute.predict(1, 1, 8, 3, 8, 32), (0, 1, 1, 0, 0, 0))

    def test_expanded_covers_every_neighbor_combination(self):
        data = refute.expanded()
        self.assertEqual(data, refute.expanded())
        rows = list(refute.read_cases(data))
        self.assertGreater(len(rows), 3000)
        self.assertEqual(len(set(rows)), len(rows))
        self.assertEqual({row[3] for row in rows}, {1, 2, 3, 4, 5})
        for d in (1, 2, 4, 8):
            masks = {
                (grid, event)
                for x, y, heading, n, grid, event in rows
                if (x, y, n, heading) == (1, 1, 3, d)
            }
            self.assertEqual(len({(g & 170, e & 170) for g, e in masks}), 256)
        self.assertTrue(any(x < 0 or y < 0 for x, y, *_ in rows))


def encode(*rows):
    return struct.pack("<4sI", b"MOC1", len(rows)) + b"".join(
        struct.pack("<ii6I", *row) for row in rows
    )


class EvidenceTest(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.pair = b"test pair"
        self.digest = hashlib.sha256(self.pair).hexdigest()
        self.cases = encode((0, 0, 4, 3, 8, 0, 0, 2), (2, 2, 0, 3, 0, 0, 1, 0))
        self.header = "OBSB1 " + "a" * 32 + " 112 12000690 2"
        self.payload = "0 0 2 -1 0 1 0\n1 1 0 0 0 0 0\nPASS 2\n"
        self.root.joinpath("pair.bin").write_bytes(self.pair)
        self.root.joinpath("nonce.txt").write_text("a" * 32 + "\n", encoding="ascii")
        patcher = patch.object(refute, "PAIR_SHA256", self.digest)
        patcher.start()
        self.addCleanup(patcher.stop)

    def verify(self, *, header=None, payload=None, cases=None, host=False):
        data = self.cases if cases is None else cases
        self.root.joinpath("cases.bin").write_bytes(data)
        proof = (
            (header or self.header)
            + " "
            + self.digest
            + " "
            + hashlib.sha256(data).hexdigest()
            + "\n"
        )
        self.root.joinpath("result.txt").write_text(
            proof + (self.payload if payload is None else payload), encoding="ascii"
        )
        return refute.verify(self.root, host=host)

    def test_host_gate(self):
        self.assertEqual(self.verify(), 2)
        host = "OBSB1 " + "a" * 32 + " 0 0 0"
        self.assertEqual(self.verify(host=True, header=host), 2)
        with self.assertRaises(ValueError):
            self.verify(header=host)
        with self.assertRaises(ValueError):
            self.verify(host=True)

    def test_reject_stale_wrong_runtime_or_uninitialized(self):
        for old, new in (
            ("a" * 32, "b" * 32),
            ("112", "0"),
            ("12000690", "12000660"),
            (" 2", " 1"),
            ("OBSB1", "OBSB2"),
        ):
            with self.subTest(change=new), self.assertRaises(ValueError):
                self.verify(header=self.header.replace(old, new))

    def test_reject_changed_payload_or_cases(self):
        self.root.joinpath("pair.bin").write_bytes(b"other")
        with self.assertRaises(ValueError):
            self.verify()
        self.root.joinpath("pair.bin").write_bytes(self.pair)
        for bad in [
            encode(),
            self.cases[:-1],
            self.cases + b"x",
            b"X" + self.cases[1:],
            encode((0, 0, 4, 3, 8, 0, 0, 2), (2, 2, 0, 3, 0, 0, 0, 0)),
        ]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.verify(cases=bad)

    def test_reject_extra_missing_misleading_and_swapped_trace(self):
        for payload in [
            self.payload + "PASS 2\n",
            self.payload.replace("PASS 2", "PASS 1"),
            self.payload.replace("PASS 2", ""),
            self.payload.replace("0 0 2", "0 1 2"),
            self.payload.replace("1 1 0", "0 1 0"),
            self.payload.replace("-1 0 1 0", "1 0 -1 0"),
            self.payload.replace("0 0 2 -1 0 1 0", "0 0 1 -1 0 0 0"),
            self.payload.replace("1 1 0 0 0 0 0", "1 1 0 0 0 0 9"),
        ]:
            with self.subTest(payload=payload), self.assertRaises(ValueError):
                self.verify(payload=payload)

    def test_freshness_and_completeness_are_separately_pinned(self):
        self.verify()
        self.assertEqual(refute.verify(self.root, expected_nonce="a" * 32), 2)
        for expected in [
            {"expected_nonce": "b" * 32},
            {"require_base": True},
            {"require_expanded": True},
        ]:
            with self.subTest(expected=expected), self.assertRaises(ValueError):
                refute.verify(self.root, **expected)

    def test_wrong_prediction_cannot_be_confirmed_by_matching_trace(self):
        data = encode((0, 0, 4, 3, 8, 0, 1, 2), (2, 2, 0, 3, 0, 0, 1, 0))
        with self.assertRaisesRegex(ValueError, "wrong embedded prediction"):
            self.verify(cases=data, payload=self.payload.replace("0 0 2", "0 1 2"))

    def test_plugin_log_is_same_process_same_callback_and_in_order(self):
        self.verify()
        text = (
            "112 332 Load\n112 332 verified OblivionRemastered-Win64-Shipping.exe 1.512.105\n"
            "112 332 registered\n112 772 OBSE DataLoaded\n112 772 suite completed\n"
        )
        log = self.root / "bridge.log"
        log.write_text(text, encoding="ascii")
        self.assertEqual(refute.verify(self.root, plugin_log=True), 2)
        for bad in [
            text + text,
            text.replace("112", "113", 1),
            text.replace("772", "300", 1),
            text.replace("registered", "OBSE DataLoaded"),
            text.replace("suite completed", "failed"),
        ]:
            log.write_text(bad, encoding="ascii")
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                refute.verify(self.root, plugin_log=True)

    def test_reject_stale_case_hash_and_wrong_nonce(self):
        self.verify()
        self.root.joinpath("cases.bin").write_bytes(
            encode((2, 2, 0, 3, 0, 0, 1, 0), (2, 2, 0, 3, 0, 0, 1, 0))
        )
        with self.assertRaises(ValueError):
            refute.verify(self.root)
        self.root.joinpath("nonce.txt").write_text("not a nonce", encoding="ascii")
        with self.assertRaises(ValueError):
            self.verify()


if __name__ == "__main__":
    unittest.main()
