"""Refuse inflated coverage, corrupted statement boundaries and mixed inputs."""

import hashlib
import struct
import unittest

import compatibility as audit
import pilot_fixture as pilot


def line(op, payload=b""):
    return struct.pack("<HH", op, len(payload)) + payload


def function(*lines, kind=7, args=b"", end=0x11):
    body = b"".join(lines) + line(end)
    block = struct.pack("<HIBB", kind, len(body), 1, len(args) // 3) + args + b"\0"
    return line(29) + line(16, block) + body


def record(code, references=()):
    fields = [
        (b"EDID", b"fixture\0"),
        (b"SCHR", struct.pack("<5I", 0, len(references), len(code), 0, 0)),
        (b"SCDA", code),
        *references,
    ]
    return b"".join(pilot.FIELD.pack(tag, len(body)) + body for tag, body in fields)


class CompatibilityTest(unittest.TestCase):
    def test_reference_prefix_is_not_a_length(self):
        ref = struct.pack("<HH", 28, 1)
        code = function(ref + line(0x1021))
        script = audit.parse(record(code, [(b"SCRO", struct.pack("<I", 20))]))
        self.assertEqual(list(script.ops), [0, 4, 17, 21, 25])
        self.assertEqual(script.blocker, "reference-prefix@17")
        with self.assertRaises(ValueError):
            audit.parse(record(code))

    def test_function_and_event_dependencies_are_distinct(self):
        for raw, reason in [
            (function(kind=3), "event-3@4"),
            (function(line(0x1666)), "opcode-1666@17"),
            (function(args=b"\x01\x00\x04"), "parameter-type-4@4"),
            (function(line(0x1E)), "missing-invocation-context"),
        ]:
            with self.subTest(reason=reason):
                self.assertEqual(audit.parse(record(raw)).blocker, reason)

    def test_bad_envelope(self):
        good = function(line(0x1E))
        for raw in [
            b"",
            good[:-1],
            good[4:],
            good + b"x",
            function(end=0x1E),
            good[:10] + bytes(4) + good[14:],
            function(line(0x1883, b"\x01\x05\x00R\x02\x00\x00")),
        ]:
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                audit.parse(record(raw))

    def test_duplicate_or_missing_scripts(self):
        row = ("SCPT", 1, record(function()))
        for rows in ([row, row], [row], []):
            with self.assertRaises(ValueError):
                audit.collect(rows, expected=2)

    def test_bad_script_still_gets_one_row(self):
        items = audit.collect(
            [("SCPT", 2, b""), ("SCPT", 1, record(function()))], expected=2
        )
        self.assertEqual(list(items), [1, 2])
        self.assertTrue(items[2].error)
        self.assertFalse(items[1].error)

    def test_hits_require_exact_body_and_offsets(self):
        raw = function(line(0x1E))
        scripts = {pilot.TILE: audit.parse(record(raw))}
        h = f"{pilot.TILE} {hashlib.sha256(raw).hexdigest()} 2 17:2"
        stats = audit.hits([h], scripts)
        self.assertEqual(stats[pilot.TILE].counts, {17: 2})
        for item in [
            h + " 18:1",
            h + " 17:2",
            h.replace("17:2", "17:0"),
            h.replace(" 2 ", " 0 "),
            h.replace(" 2 ", " 3 "),
            h.replace(" 2 ", "x 2 "),
            h.replace("17:2", "0:2"),
        ]:
            with self.subTest(item=item), self.assertRaises(ValueError):
                audit.hits([item], scripts)
        with self.assertRaises(ValueError):
            audit.hits([h, h], scripts)

    def test_prefix_cannot_end_a_block(self):
        code = function(struct.pack("<HH", 28, 1))
        with self.assertRaises(ValueError):
            audit.parse(record(code, [(b"SCRO", struct.pack("<I", 20))]))

    def test_each_overlapping_slice_needs_its_own_digest(self):
        form = audit.chain.EVENTS
        raw = bytes(308)
        script = audit.Script(code=raw, ops={17: 21, 188: 21})
        h = f"{form} {hashlib.sha256(raw[17:]).hexdigest()} 1 0:1 171:1"
        with self.assertRaises(ValueError):
            audit.hits([h], {form: script})
        h2 = f"{form} {hashlib.sha256(raw[188:233]).hexdigest()} 1 0:1"
        stats = audit.hits([h, h2], {form: script})
        self.assertEqual(stats[form].counts, {17: 1, 188: 2})

    def test_unmapped_call_is_explicit(self):
        call = line(0x1883, b"\x01\x05\x00R\x01\x00\x00")
        code = function(call)
        script = audit.parse(record(code, [(b"SCRO", struct.pack("<I", 123))]))
        self.assertEqual(script.blocker, "unbound-call-0000007B@17")
        self.assertEqual(script.calls, {123})
