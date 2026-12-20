"""Refute quest evidence independently of the plugin and its ESP."""

import hashlib
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import refute
import verify_quest

NONCE = "7" * 32
NATIVE = (
    "NATIVE 4060090067 4060090068 OBScriptBridge.esp OBScriptBridgeQuest 1465 1694\n"
)
QUEST = f"""QUEST2 {NONCE} 480 4060090067 1465 1694
original 0 0
expanded 4935 11395 3840
arrays 19 29 37 41
clear 19 29 28 29 0 1 0 2 1
terrain 19 29 28 29 0 0 0 2 1
replace 37 29 28 29 0 1 0 2 1
event 19 29 29 29 0 0 0 2 1
replaceEvent 19 37 29 29 0 1 0 2 1
smaller 41 29 29 29 0 1 0 1 0
first 19 29 29 29 1 0 1 2 1
both 37 29 29 29 1 1 2 3 1
second 19 29 29 28 2 0 2 4 2
both2 19 37 29 28 2 1 2 4 2
cleared 19 29 29 28 2 1 2 4 2
recheck 19 29 28 29 0 1 0 2 1
reject 0 29
reject 19 4294967295
restored 0 0
PASS 12
"""


class QuestTraceTest(unittest.TestCase):
    def check(self, text):
        return verify_quest.check_quest(text, NONCE, "480", (4935, 11395, 3840))

    def test_mobile_load_index(self):
        self.assertEqual(self.check(QUEST), 0xF2000ED3)
        for index in (1, 254):
            form = (index << 24) + 0xED3
            self.assertEqual(self.check(QUEST.replace("4060090067", str(form))), form)

    def test_reject_stale_wrong_form_or_aliases(self):
        for old, new in (
            (NONCE, "3" * 32),
            ("480", "481"),
            ("4060090067", "3795"),
            ("4060090067", "4278193875"),
            ("4060090067", "4060090068"),
            ("4060090067", "8355057363"),
            ("1465 1694", "1694 1465"),
            ("original 0 0", "original 0 1"),
            ("4935", "4934"),
            ("11395", "11394"),
            ("3840", "3841"),
            ("41", "19"),
            ("41", "0"),
            ("41", "041"),
            ("41", "4294967295"),
            ("41", "4294967296"),
        ):
            with self.subTest(field=(old, new)), self.assertRaises(ValueError):
                self.check(QUEST.replace(old, new))

    def test_reject_missing_duplicate_or_changed_probes(self):
        lines = QUEST.splitlines(keepends=True)
        for i in range(4, len(lines)):
            line = lines[i]
            for bad in ("", line + line, line[:-2] + "X\n"):
                with self.subTest(line=i, change=bad), self.assertRaises(ValueError):
                    self.check(QUEST.replace(line, bad))

    def test_reject_even_if_summary_valid(self):
        for old, new in (
            ("replace 37 29", "replace 19 29"),
            ("replaceEvent 19 37", "replaceEvent 19 29"),
            ("0 1 0 1 0", "0 0 0 2 1"),
            ("1 0 1 2 1", "1 0 2 3 1"),
            ("2 0 2 4 2", "2 1 2 4 2"),
            ("reject 0 29", "reject 0 37"),
            ("reject 19 4294967295", "reject 19 0"),
            ("\n", "\r\n"),
            ("PASS 12\n", "PASS 12"),
            ("PASS 12\n", "PASS 12\n\n"),
        ):
            with self.subTest(field=old), self.assertRaises(ValueError):
                self.check(QUEST.replace(old, new))


class QuestRunTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.root = Path(tmp.name)
        cls.data = refute.expanded()
        (cls.root / "cases.bin").write_bytes(cls.data)
        (cls.root / "nonce.txt").write_text(NONCE + "\n", encoding="ascii")
        pair = b"synthetic test pair"
        (cls.root / "pair.bin").write_bytes(pair)
        digest = hashlib.sha256(pair).hexdigest()
        patcher = patch.object(refute, "PAIR_SHA256", digest)
        patcher.start()
        cls.addClassCleanup(patcher.stop)
        cases = hashlib.sha256(cls.data).hexdigest()
        rows = [f"OBSB1 {NONCE} 480 12000690 2 {digest} {cases}\n"]
        for i, row in enumerate(refute.read_cases(cls.data)):
            rows.append(" ".join(map(str, (i, *refute.predict(*row)))) + "\n")
        cls.trace = "".join(rows) + "PASS 4935\n"

    def setUp(self):
        self.write("result.txt", self.trace)
        self.write("native.txt", NATIVE)
        self.write("quest.txt", QUEST)
        self.write(
            "bridge.log",
            "480 484 Load\n480 484 verified OblivionRemastered-Win64-Shipping.exe 1.512.105\n"
            "480 484 registered\n480 1516 OBSE DataLoaded\n480 1516 suite completed\n",
        )

    def write(self, name, text):
        (self.root / name).write_bytes(text.encode("ascii"))

    def test_proof_tied_to_expanded_trace_and_loader(self):
        self.assertEqual(verify_quest.verify(self.root, NONCE), 4935)
        with self.assertRaises(ValueError):
            verify_quest.verify(self.root, "1" * 32)
        self.write("bridge.log", "480 484 Load\n")
        with self.assertRaises(ValueError):
            verify_quest.verify(self.root, NONCE)

    def test_host_gate(self):
        self.write("quest.txt", QUEST.replace(" 480 ", " 0 "))
        with self.assertRaises(ValueError):
            verify_quest.verify(self.root, NONCE)
        self.write("result.txt", self.trace.replace("480 12000690 2", "0 0 0"))
        (self.root / "native.txt").unlink()
        self.assertEqual(verify_quest.verify(self.root, NONCE, host=True), 4935)
        with self.assertRaises(ValueError):
            verify_quest.verify(self.root, NONCE)

    def test_native_must_identify_the_same_quest_and_script(self):
        for bad in (
            NATIVE.replace("4060090068", "4060090067"),
            NATIVE.replace("4060090067", "16781011"),
            NATIVE.replace("4060090068", "16781012"),
            NATIVE.replace("Bridge.esp", "Bridge.esm"),
            NATIVE.replace("BridgeQuest", "OtherQuest"),
            NATIVE.replace("1694", "1695"),
            NATIVE.replace("\n", "\r\n"),
            NATIVE + NATIVE,
            "",
        ):
            self.write("native.txt", bad)
            with self.subTest(native=bad), self.assertRaises(ValueError):
                verify_quest.verify(self.root, NONCE)


if __name__ == "__main__":
    unittest.main()
