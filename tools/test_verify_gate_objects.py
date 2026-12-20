"""Independent expectations for the gate event positions."""

import unittest

from test_verify_dynamic import NONCE, QUEST, WHO
from verify_gate_objects import check


def evidence(seed):
    gold = seed == 1871
    y = 4096 if gold else 3584
    button = (512, y + 88, 2152, "1.57079637")
    items = [
        (0x1E7A5, 0, y, 2122, "3.14159274"),
        (0x228B7, *(button if gold else (1024, -8192, -8192, "0"))),
        (0x4BC6E, 1024, y - 512, 2025, "0"),
        (0x1E7A5, 1024, y - 768, 2122, "1.57079637"),
        (0x52022, 1024, y - 256, 2122, "1.57079637"),
        (52, 1024, y, 2096, "3.14159274"),
        (52, 512, y, 2096, "0"),
        (52, 512, y, 2096, "4.71238899"),
        (0x228B7, *((8192, -8192, -8192, "0") if gold else button)),
        (0x228B7, 1024, 512, 2160, "4.71238899"),
        (0x228B7, 1536, 512, 2160, "4.71238899"),
        (52, 1024, 610, 2096, "3.14159274"),
        (52, 1536, 610, 2096, "3.14159274"),
    ]
    text = f"GATE9 {WHO}{QUEST}\n"
    for i, parts in enumerate(items, (QUEST & 0xFF000000) + 0xF31):
        text += f"object {i} " + " ".join(map(str, parts)) + "\n"
    live = text.split("\n", 1)[1].replace("object ", "live ")
    return text + live + "checked 13 8\n"


class PlacementTest(unittest.TestCase):
    def test_post_pair_float_rounding(self):
        fixed, poses = evidence(1871).split("live ", 1)
        check(
            fixed + "live " + poses.replace("3.14159274", "-3.1415925", 1),
            NONCE,
            480,
            1388,
            QUEST,
            1871,
        )
        for value in ("nan", "inf", "0", "3.141"):
            with self.assertRaises(ValueError):
                check(
                    fixed + "live " + poses.replace("3.14159274", value, 1),
                    NONCE,
                    480,
                    1388,
                    QUEST,
                    1871,
                )

    def test_layout(self):
        for seed in (1871, 66468):
            data = evidence(seed)
            check(data, NONCE, 480, 1388, QUEST, seed)
            for before, after in [
                ("GATE9", "WORLD8"),
                ("480 1388", "480 1392"),
                ("2122", "2121"),
                ("1.57079637", "0"),
                ("checked 13 8", "checked 13 7"),
                ("2025", "2048"),
                ("object ", ""),
            ]:
                with self.assertRaises(ValueError):
                    check(data.replace(before, after, 1), NONCE, 480, 1388, QUEST, seed)
            with self.assertRaises(ValueError):
                check(data, NONCE, 480, 1388, QUEST, 66468 if seed == 1871 else 1871)
