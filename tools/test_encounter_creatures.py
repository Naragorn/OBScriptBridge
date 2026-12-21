"""Test the private creature overrides without shipping either game file."""

import hashlib
import struct
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

import encounter_creatures as creatures
import pilot_fixture as pilot
from quest_fixture import field, record

GOLD = SimpleNamespace(boss=0x01523415, grunt=0x0152341C)
SILVER = SimpleNamespace(boss=0x01523413, grunt=0x0152341A)


def template(form):
    return record(
        b"CREA",
        form,
        b"".join(
            [
                field(b"EDID", f"Stock{form}\0".encode()),
                field(b"FULL", b"Stock\0"),
                field(b"MODL", b"model\0"),
                field(b"SPLO", struct.pack("<I", 42)),
                field(b"SPLO", struct.pack("<I", 44)),
                field(b"NIFZ", b"stock mesh\0\0"),
                field(b"ACBS", bytes(16)),
                field(b"SNAM", bytes(8)),
                field(b"SNAM", b"P" * 8),
                field(b"DATA", bytes(20)),
                field(b"BNAM", struct.pack("<f", 1.0)),
            ]
        ),
    )


def original(form):
    return record(
        b"CREA",
        form,
        b"".join(
            [
                field(b"FULL", f"Trial{form}\0".encode()),
                field(b"MODL", b"other\0"),
                field(b"SPLO", struct.pack("<I", 99)),
                field(b"SPLO", struct.pack("<I", 44)),
                field(b"SPLO", struct.pack("<I", 42)),
                field(b"NIFZ", b"other mesh\0\0"),
                field(b"ACBS", b"A" * 16),
                field(b"SNAM", b"C" * 8),
                field(b"DATA", b"D" * 20),
                field(b"BNAM", struct.pack("<f", 1.05)),
            ]
        ),
    )


def digest(data):
    return hashlib.sha256(data).hexdigest()


class CreatureTest(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.altar = Path(directory.name) / "AltarESPMain.esp"
        self.esp = Path(directory.name) / "moo.esp"
        stock, source = {}, {}
        data = bytearray()
        for id in (0x1E5EC, 0x1E5EA, 0x1E5F4):
            chunk = template(id)
            stock[id] = len(data), len(chunk), digest(chunk)
            data.extend(chunk)
        self.altar.write_bytes(data)
        data = bytearray()
        for id in (GOLD.boss, GOLD.grunt, SILVER.boss, SILVER.grunt):
            source[id] = len(data)
            data.extend(original(id))
        self.esp.write_bytes(data)
        for binding in (
            patch.object(creatures, "STOCK", stock),
            patch.object(creatures, "SOURCE", source),
            patch.object(pilot, "ESP_SHA256", digest(data)),
        ):
            binding.start()
            self.addCleanup(binding.stop)

    def test_only_selected_stats_name_and_ordered_spells(self):
        for plan, grunt in ((GOLD, 0x1E5EA), (SILVER, 0x1E5F4)):
            ids = 0x1E5EC, grunt
            self.assertEqual(creatures.bases(plan), ids)
            rows = creatures.records(self.altar, self.esp, plan)
            self.assertIsInstance(rows, list)
            for raw, base, source in zip(
                rows, ids, (plan.boss, plan.grunt), strict=True
            ):
                self.assertEqual(
                    pilot.RECORD.unpack_from(raw), (b"CREA", len(raw) - 20, 0, base, 0)
                )
                fields = list(pilot.fields(raw[20:]))
                original_fields = list(pilot.fields(original(source)[20:]))
                tags = {b"ACBS", b"FULL", b"DATA", b"SPLO", b"BNAM"}
                self.assertEqual(
                    [x for x in fields if x[0] in tags],
                    [x for x in original_fields if x[0] in tags],
                )
                other = list(pilot.fields(template(base)[20:]))
                self.assertEqual(
                    [x for x in fields if x[0] not in tags],
                    [x for x in other if x[0] not in tags],
                )
                self.assertEqual([t for t, _ in fields][3:7], [b"SPLO"] * 3 + [b"NIFZ"])

    def test_unrelated_or_mixed_rosters_rejected(self):
        for boss, grunt in ((GOLD.boss, SILVER.grunt), (0, GOLD.grunt), (GOLD.boss, 0)):
            with self.assertRaises(ValueError):
                creatures.bases(SimpleNamespace(boss=boss, grunt=grunt))

    def test_modified_input_rejected(self):
        for path in (self.altar, self.esp):
            data = path.read_bytes()
            for offset in (0, 25):
                with self.subTest(path=path, offset=offset):
                    path.write_bytes(data[:offset] + b"!" + data[offset + 1 :])
                    with self.assertRaises(ValueError):
                        creatures.records(self.altar, self.esp, GOLD)
            path.write_bytes(data)

    def test_mismatched_form_rejected_even_if_digest_matches(self):
        with (
            patch.dict(creatures.SOURCE, {GOLD.boss: creatures.SOURCE[SILVER.boss]}),
            self.assertRaises(ValueError),
        ):
            creatures.records(self.altar, self.esp, GOLD)
        with (
            patch.dict(creatures.STOCK, {0x1E5EC: creatures.STOCK[0x1E5EA]}),
            self.assertRaises(ValueError),
        ):
            creatures.records(self.altar, self.esp, GOLD)
