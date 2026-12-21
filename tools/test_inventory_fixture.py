"""Check inventory evidence against order, exact counts and the run identity."""

import hashlib
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import inventory_fixture as fixture

NONCE = "7" * 32


def sample(host=False):
    mode = "0 218107603 host" if host else "480 218107603 native"
    lines = [f"INVENTORY15 {NONCE} {mode}"]
    for sweep in (1, 2):
        for slot, owner in enumerate(range(218107776, 218107781)):
            for i, key in enumerate(range(218107712, 218107716)):
                result = f"{slot + 1} stop198" if slot == i else "0 return0"
                lines.append(f"{sweep} {owner} {218107744 + i} {key} {result}")
    return "\n".join([*lines, "PASS 40 32 8", ""])


class InventoryFixtureTest(unittest.TestCase):
    def test_extract_only_pinned_open_script(self):
        with self.assertRaises(ValueError):
            fixture.inventory_inputs(b"unknown ESP")
        with self.assertRaises(ValueError):
            fixture.check_digest(b"invalid")
        data = b"synthetic"
        script = fixture.audit.Script(code=b"placeholder")
        packed = fixture.ref_fixture.binding_inputs({0x01521173: script})
        with (
            patch.object(fixture.pilot, "ESP_SHA256", hashlib.sha256(data).hexdigest()),
            patch.object(fixture, "DIGEST", hashlib.sha256(packed).hexdigest()),
            patch.object(fixture.pilot, "records") as records,
            patch.object(fixture.audit, "parse", side_effect=lambda body: body),
        ):
            records.return_value = [
                ("SCPT", 0x01521173, script),
                ("SCPT", 0x01517A98, script),
            ]
            self.assertEqual(fixture.inventory_inputs(data), packed)
            for bad in [records.return_value[1:], records.return_value * 2]:
                records.return_value = bad
                with self.assertRaises(ValueError):
                    fixture.inventory_inputs(data)

    def test_trace_binds_keys_owners_and_script_outcomes(self):
        def verify(text):
            return fixture.check(text, NONCE, "480", "218107603", host=False)

        native = sample()
        self.assertEqual(verify(native), 40)
        self.assertEqual(
            fixture.check(sample(True), NONCE, "0", "218107603", host=True), 40
        )
        for before, after in [
            (NONCE, "6" * 32),
            ("480 ", "481 "),
            ("native", "host"),
            ("218107776", "218107777"),
            ("218107744", "218107745"),
            ("218107712", "218107714"),
            ("4 stop198", "1 stop198"),
            ("stop198", "return0"),
            ("0 return0", "0 stop198"),
            ("2 218107780", "1 218107780"),
            ("40 32 8", "40 33 7"),
        ]:
            with self.subTest(before=before), self.assertRaises(ValueError):
                verify(native.replace(before, after, 1))
        for bad in [
            native[:-1],
            native + "\n",
            sample(True),
            native.split("2 218107776")[0],
        ]:
            with self.assertRaises(ValueError):
                verify(bad)

    def test_verify_requires_original_inputs_and_model_proof(self):
        with (
            TemporaryDirectory() as work,
            patch.object(fixture.model_fixture, "verify") as models,
        ):
            root = Path(work)
            (root / "quest.txt").write_text(f"QUEST {NONCE} 480 218107603 0 0\n")
            (root / "inventory.txt").write_text(sample())
            (root / "inventory.bin").write_bytes(b"invalid")
            models.return_value = 8
            with self.assertRaises(ValueError):
                fixture.verify(root, NONCE)
            with patch.object(
                fixture, "DIGEST", hashlib.sha256(b"invalid").hexdigest()
            ):
                self.assertEqual(fixture.verify(root, NONCE), 40)
                models.assert_called_with(root, NONCE, host=False)
                models.return_value = 7
                with self.assertRaises(ValueError):
                    fixture.verify(root, NONCE)
