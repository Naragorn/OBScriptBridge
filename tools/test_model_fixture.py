"""Verify the original MOO key selector and reject stale model evidence."""

import hashlib
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import model_fixture as fixture

NONCE = "7" * 32
PATHS = tuple(bytes([0xA0 + i]) for i in range(8))
NATIVE = f"""MODEL14 {NONCE} 480 218107603 native
218107744 218107760 218107712 1 a0
218107745 218107761 218107713 2 a1
218107746 218107762 218107714 3 a2
218107747 218107763 218107715 3 a3
218107748 218107764 218107712 1 a4
218107749 218107765 218107713 2 a5
218107750 218107766 218107715 3 a6
218107751 218107767 218107713 2 a7
PASS 8 17
"""
HOST = f"""MODEL14 {NONCE} 0 234884819 host
234884960 234884976 234884928 1 a0
234884961 234884977 234884929 2 a1
234884962 234884978 234884930 3 a2
234884963 234884979 234884931 3 a3
234884964 234884980 234884928 1 a4
234884965 234884981 234884929 2 a5
234884966 234884982 234884931 3 a6
234884967 234884983 234884929 2 a7
PASS 8 17
"""


class ModelFixtureTest(unittest.TestCase):
    def test_pinned_input_required(self):
        with self.assertRaises(ValueError):
            fixture.model_inputs(b"unexpected ESP")
        with self.assertRaises(ValueError):
            fixture.check_digest(b"unexpected model")

    def test_only_the_key_selector_is_included(self):
        data = b"synthetic ESP"
        script = fixture.audit.Script(code=b"placeholder")
        other = fixture.audit.Script(code=b"not a key selector")
        packed = fixture.ref_fixture.binding_inputs({0x01517A98: script})
        with (
            patch.object(fixture.pilot, "ESP_SHA256", hashlib.sha256(data).hexdigest()),
            patch.object(fixture, "DIGEST", hashlib.sha256(packed).hexdigest()),
            patch.object(fixture.pilot, "records") as records,
            patch.object(fixture.audit, "parse", side_effect=lambda body: body),
        ):
            records.return_value = [
                ("SCPT", 0x01517A98, script),
                ("SCPT", 0x01517A99, other),
            ]
            self.assertEqual(fixture.model_inputs(data), packed)
            for bad in [records.return_value[1:], records.return_value * 2]:
                records.return_value = bad
                with self.assertRaises(ValueError):
                    fixture.model_inputs(data)

    def test_exact_trace_with_loaded_ids_and_model_bytes(self):
        def verify(text):
            return fixture.check(text, NONCE, "480", "218107603", PATHS, host=False)

        self.assertEqual(verify(NATIVE), 8)
        self.assertEqual(
            fixture.check(HOST, NONCE, "0", "234884819", PATHS, host=True), 8
        )
        for old, new in [
            (NONCE, "a" * 32),
            ("480", "0"),
            ("218107603", "218107604"),
            ("native", "host"),
            ("218107744", "218107745"),
            ("218107760", "218107761"),
            ("218107715", "218107714"),
            ("2 a7", "3 a7"),
            ("a7", "A7"),
            ("a4", "a400"),
            ("8 17", "8 18"),
            ("\n", "\r\n"),
        ]:
            with self.subTest(field=old), self.assertRaises(ValueError):
                verify(NATIVE.replace(old, new))
        for row in NATIVE.splitlines(keepends=True):
            for bad in ("", row + row):
                with self.subTest(row=row), self.assertRaises(ValueError):
                    verify(NATIVE.replace(row, bad))
        for bad in [HOST, NATIVE.rstrip(), NATIVE + "\n"]:
            with self.assertRaises(ValueError):
                verify(bad)

    def test_ref_trace_and_model_digest_are_required(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "model.bin").write_bytes(b"test")
            (root / "model.txt").write_bytes(NATIVE.encode("ascii"))
            quest = f"QUEST2 {NONCE} 480 218107603 1465 1694\n"
            (root / "quest.txt").write_bytes(quest.encode("ascii"))
            with (
                patch.object(fixture, "DIGEST", hashlib.sha256(b"test").hexdigest()),
                patch.object(fixture, "PATHS", PATHS),
                patch.object(fixture.ref_fixture, "verify", return_value=38) as anchor,
            ):
                self.assertEqual(fixture.verify(root, NONCE), 8)
                anchor.assert_called_once_with(root, NONCE, host=False)
                with self.assertRaises(ValueError):
                    fixture.verify(root, NONCE, host=True)
                (root / "model.bin").write_bytes(b"changed")
                with self.assertRaises(ValueError):
                    fixture.verify(root, NONCE)
                (root / "model.bin").write_bytes(b"test")
                anchor.return_value = 37
                with self.assertRaises(ValueError):
                    fixture.verify(root, NONCE)
                anchor.side_effect = ValueError("Ref mismatch")
                with self.assertRaisesRegex(ValueError, "Ref mismatch"):
                    fixture.verify(root, NONCE)
