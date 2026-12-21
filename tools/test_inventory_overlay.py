"""Check the inventory overlay independently of its native consumer."""

import hashlib
import io
import struct
import unittest
from pathlib import Path
from unittest.mock import patch

import inventory_overlay as overlay
import pilot_fixture as pilot
from quest_fixture import field, record
from test_model_overlay import build, source
from test_world_fixture import records

ART = [(b"MODL", b"Stock.nif\0"), (b"MODB", bytes(4))]
BODY = b"".join(field(k, v) for k, v in ART) + field(b"DATA", bytes(5))
STOCK = record(b"CONT", 0x78915, BODY)


def generate(host, stock=STOCK):
    with (
        patch("model_overlay.generate", return_value=host),
        patch("pathlib.Path.open", return_value=io.BytesIO(stock)),
        patch.object(
            overlay, "TEMPLATE", (0, len(BODY), hashlib.sha256(BODY).digest())
        ),
    ):
        return overlay.generate(Path("AltarESPMain.esp"), Path("moo.esp"))


class InventoryOverlayTest(unittest.TestCase):
    def setUp(self):
        self.host = build(source()[0])

    def test_preserve_host_and_persistent_group(self):
        payload = generate(self.host)
        self.assertEqual(payload, generate(self.host))
        rows = list(records(payload))
        self.assertEqual(len(rows), 45)
        self.assertEqual(struct.unpack_from("<II", payload, 30), (44, 0xF95))
        self.assertEqual(
            [
                label.to_bytes(4, "little")
                for p, t, _, label, _ in rows
                if not p and t == b"GRUP"
            ],
            [b"SCPT", b"ACTI", b"CONT", b"KEYM", b"QUST", b"CELL"],
        )
        original = [
            row for row in records(self.host) if row[1] not in (b"GRUP", b"TES4")
        ]
        self.assertEqual(
            [
                row
                for row in rows
                if row[1] not in (b"GRUP", b"TES4") and row[2] < 0x01000F80
            ],
            original,
        )
        owners = [row for row in rows if row[1] == b"REFR" and row[2] >= 0x01000F80]
        self.assertEqual(len(owners), 5)
        for i, (path, _, form, flags, body) in enumerate(owners):
            self.assertEqual(path[-2:], ((6, 0x302F4), (8, 0x302F4)))
            self.assertEqual((form, flags), (0x01000F80 + i, 0x400))
            self.assertEqual(
                list(pilot.fields(body)),
                [
                    (b"NAME", struct.pack("<I", 0x01000F90 + i)),
                    (b"DATA", struct.pack("<6f", i * 1024, -9216, -8192, 0, 0, 0)),
                ],
            )

    def test_private_inventories(self):
        bases = [row for row in records(generate(self.host)) if row[1] == b"CONT"]
        self.assertEqual(len(bases), 5)
        for i, (path, _, form, flags, body) in enumerate(bases):
            self.assertEqual(path, ((0, int.from_bytes(b"CONT", "little")),))
            self.assertEqual((form, flags), (0x01000F90 + i, 0))
            fields = list(pilot.fields(body))
            name = f"OBScriptBridgeInventory{i}\0".encode("ascii")
            items = (
                [(b"CNTO", struct.pack("<Ii", 0x01000F40 + i, i + 1))] if i < 4 else []
            )
            self.assertEqual(
                fields,
                [(b"EDID", name), (b"FULL", name), *ART, *items, (b"DATA", bytes(5))],
            )

    def test_reject_damaged_inputs(self):
        for stock in (
            b"",
            STOCK[:-1],
            STOCK.replace(b"CONT", b"ACTI"),
            STOCK.replace(b"Stock", b"Error"),
        ):
            with self.subTest(stock=stock), self.assertRaises(ValueError):
                generate(self.host, stock)
        for bad in (
            self.host[:34],
            self.host[:-1],
            self.host.replace(struct.pack("<I", 0xF78), bytes(4), 1),
            self.host.replace(struct.pack("<I", 0x302F4), bytes(4), 1),
            self.host + b"extra",
            self.host.replace(b"KEYM", b"ACTI"),
        ):
            with self.subTest(size=len(bad)), self.assertRaises(ValueError):
                generate(bad)
