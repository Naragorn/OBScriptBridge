"""Classic logs expose only the top-level return for each suite input."""

import hashlib
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import compare_classic
import refute

HEADER = (
    "plugin loaded game=010201A0 xOBSE=22 pid=4321 listener=1\n"
    "PostLoadGame success\n"
    "byte-identical caller 294 callee 226 idx=7 quest=0018ABCD script=0018BCDE\n"
    "refs match, quest vars 00881234 0088125C arities 3 2\n"
)
TRAILER = "mismatches 0\nrestored=1 ok=1\n"
LOG = HEADER + "0 1\n1 0\n" + TRAILER


class ClassicLogTest(unittest.TestCase):
    def test_require_complete_classic_proof(self):
        self.assertEqual(compare_classic.parse_classic(LOG, 2, 4321), [1, 0])
        with self.assertRaises(ValueError):
            compare_classic.parse_classic(LOG, 2, 321)
        with self.assertRaises(ValueError):
            compare_classic.parse_classic(LOG, 1)

    def test_reject_incomplete_or_false_markers(self):
        for before, after in (
            ("010201A0", "010201A1"),
            ("xOBSE=22", "xOBSE=23"),
            ("pid=4321", "pid=0"),
            ("listener=1", "listener=0"),
            ("PostLoadGame success", "PostLoadGame failed"),
            ("caller 294", "caller 293"),
            ("callee 226", "callee 227"),
            ("idx=7", "idx=0"),
            ("idx=7", "idx=255"),
            ("0018ABCD", "00000000"),
            ("00881234", "0088125C"),
            ("refs match", "refs failed"),
            ("arities 3 2", "arities 2 3"),
            ("mismatches 0", "mismatches 1"),
            ("restored=1", "restored=0"),
            ("ok=1", "ok=0"),
            (TRAILER, ""),
            (TRAILER, TRAILER + "unexpected\n"),
        ):
            with self.subTest(field=before), self.assertRaises(ValueError):
                compare_classic.parse_classic(LOG.replace(before, after), 2)

    def test_reject_wrong_indices_and_non_binary_values(self):
        for row in ("1 1", "00 1", "0 2", "0 nan", "0 1.0", "0 1 4", "", "0 1\n0 1"):
            with self.subTest(row=row), self.assertRaises(ValueError):
                compare_classic.parse_classic(LOG.replace("0 1\n", row + "\n"), 2)


class ComparisonTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.log = root / "classic.txt"
        self.inputs = root / "inputs"
        self.inputs.mkdir()
        self.game = root / "pilot"
        self.game.mkdir()
        pair = b"synthetic test pair"
        digest = hashlib.sha256(pair).hexdigest()
        fake = patch.object(refute, "PAIR_SHA256", digest)
        fake.start()
        self.addCleanup(fake.stop)
        for folder in (self.game, self.inputs):
            (folder / "pair.bin").write_bytes(pair)
        data = refute.expanded()
        (self.game / "cases.bin").write_bytes(data)
        (self.inputs / "expanded.bin").write_bytes(data)
        nonce = "e" * 32
        (self.game / "nonce.txt").write_text(nonce + "\n", encoding="ascii")
        (self.game / "bridge.log").write_text(
            "112 332 Load\n112 332 verified OblivionRemastered-Win64-Shipping.exe 1.512.105\n"
            "112 332 registered\n112 772 OBSE DataLoaded\n112 772 suite completed\n",
            encoding="ascii",
        )
        cases = hashlib.sha256(data).hexdigest()
        game = [f"OBSB1 {nonce} 112 12000690 2 {digest} {cases}\n"]
        classic = [HEADER]
        for i, row in enumerate(refute.read_cases(data)):
            trace = refute.predict(*row)
            game.append(" ".join(map(str, (i, *trace))) + "\n")
            classic.append(f"{i} {trace[0]}\n")
        game.append("PASS 4935\n")
        (self.game / "result.txt").write_text("".join(game), encoding="ascii")
        self.log.write_bytes(
            ("".join(classic) + TRAILER).replace("\n", "\r\n").encode()
        )

    def compare(self, nonce=None):
        return compare_classic.compare(self.log, self.game, self.inputs, 4321, nonce)

    def test_expanded_data_and_run_identity(self):
        self.assertEqual(self.compare("e" * 32), 4935)
        with self.assertRaises(ValueError):
            self.compare("b" * 32)
        (self.game / "bridge.log").write_text("failed\n", encoding="ascii")
        with self.assertRaises(ValueError):
            self.compare()

    def test_reject_drift_from_measured_classic_run(self):
        for name in ("EXPANDED_SHA256", "CLASSIC_RETURNS_SHA256"):
            with (
                self.subTest(reference=name),
                patch.object(refute, name, "0" * 64),
                self.assertRaisesRegex(ValueError, "classic reference"),
            ):
                self.compare()

    def test_mismatch_despite_both_pass_markers(self):
        text = self.log.read_text(encoding="ascii")
        self.log.write_text(text.replace("\n0 1\n", "\n0 0\n"), encoding="ascii")
        with self.assertRaisesRegex(ValueError, "Case 0"):
            self.compare()

    def test_reject_different_classic_inputs(self):
        for name in ("expanded.bin", "pair.bin"):
            path = self.inputs / name
            data = path.read_bytes()
            path.write_bytes(data[:-1])
            with self.subTest(input=name), self.assertRaises(ValueError):
                self.compare()
            path.write_bytes(data)


if __name__ == "__main__":
    unittest.main()
