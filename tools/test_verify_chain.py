"""Refute wrong branch outcomes, missing script work and mixed launch evidence."""

import hashlib
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import chain_fixture
import verify_chain

NONCE = "7" * 32
FORM = 0x0D000ED3
TRACE = f"""CHAIN4 {NONCE} 480 {FORM} 99 96 2880 13 14 15 20
case 11 0 1 19 32 2 1 2 1 2 14 1172785751
case 22 1 0 19 33 2 2 2 1 2 13 623337549
case 211 1 1 19 33 2 1 2 1 3 13 823390736
case 122 1 1 19 32 2 2 2 1 3 14 947885015
case 211 1 1 20 0 1 0 0 -1 0 0 4092221299
case 12 0 1 0 0 0 0 0 -1 0 0 1699257804
case 111 0 0 0 0 0 0 0 -1 0 0 3248675824
case 121 1 1 0 0 0 0 0 -1 0 0 3838510735
case 1124411 1 1 0 0 1 1 1 0 0 0 1058793773
case 2214811 1 1 0 0 1 1 2 0 0 0 814509984
case 2218822 1 1 0 0 1 2 1 0 0 0 2196793697
case 1128422 1 1 0 0 1 2 2 0 0 0 2795267908
restored 13
PASS 12
"""


class ChainTraceTest(unittest.TestCase):
    def check(self, text):
        return verify_chain.check(text, NONCE, 480, FORM)

    def test_exact_cases(self):
        self.assertEqual(self.check(TRACE), 12)

    def test_reject_different_inputs_outputs_or_execution_counts(self):
        rows = TRACE.splitlines(keepends=True)
        for index, row in enumerate(rows):
            fields = row.split()
            for column, value in enumerate(fields):
                changed = fields.copy()
                changed[column] = str(int(value) + 1) if value.isdecimal() else "0"
                invalid = rows.copy()
                invalid[index] = " ".join(changed) + "\n"
                with (
                    self.subTest(row=index, field=column),
                    self.assertRaises(ValueError),
                ):
                    self.check("".join(invalid))

    def test_reject_missing_duplicate_or_reordered_evidence(self):
        rows = TRACE.splitlines(keepends=True)
        for row in rows:
            for replacement in ("", row + row):
                with self.subTest(row=row), self.assertRaises(ValueError):
                    self.check(TRACE.replace(row, replacement))
        for bad in (
            TRACE.replace(rows[1] + rows[2], rows[2] + rows[1]),
            TRACE.replace("\n", "\r\n"),
            TRACE.rstrip(),
            TRACE + "\n",
        ):
            with self.assertRaises(ValueError):
                self.check(bad)

    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        files = ("chain.bin", "events.bin", "tunnel.bin")
        self.assertEqual(set(files), set(chain_fixture.DIGESTS))
        expected = {}
        for file in files:
            payload = file.encode()
            (self.root / file).write_bytes(payload)
            expected[file] = hashlib.sha256(payload).hexdigest()
        pins = patch.dict(chain_fixture.DIGESTS, expected)
        pins.start()
        self.addCleanup(pins.stop)
        self.header = f"QUEST2 {NONCE} 480 {FORM} 1465 1694\n"
        (self.root / "quest.txt").write_bytes(self.header.encode())
        (self.root / "chain.txt").write_bytes(TRACE.encode())

    def test_reject_modified_or_missing_chain_payloads(self):
        with patch("verify_quest.verify"):
            for name in chain_fixture.DIGESTS:
                file = self.root / name
                original = file.read_bytes()
                with self.subTest(payload=name):
                    file.write_bytes(original + b"!")
                    with self.assertRaises(ValueError):
                        verify_chain.verify(self.root, NONCE)
                    file.unlink()
                    with self.assertRaises(OSError):
                        verify_chain.verify(self.root, NONCE)
                    file.write_bytes(original)

    def test_verify_ties_chain_to_quest(self):
        with patch("verify_quest.verify") as base:
            root = self.root
            quest = self.header
            self.assertEqual(verify_chain.verify(root, NONCE), 12)
            base.assert_called_once_with(root, NONCE, host=False)
            for stale in (
                TRACE.replace(" 480 ", " 484 "),
                TRACE.replace(str(FORM), str(FORM + 1)),
            ):
                (root / "chain.txt").write_bytes(stale.encode())
                with self.assertRaises(ValueError):
                    verify_chain.verify(root, NONCE)
            (root / "quest.txt").write_bytes(quest.replace(" 480 ", " 0 ").encode())
            (root / "chain.txt").write_bytes(TRACE.replace(" 480 ", " 0 ").encode())
            self.assertEqual(verify_chain.verify(root, NONCE, host=True), 12)
            base.assert_called_with(root, NONCE, host=True)
            base.side_effect = ValueError("Invalid base run")
            with self.assertRaisesRegex(ValueError, "Invalid base run"):
                verify_chain.verify(root, NONCE, host=True)
