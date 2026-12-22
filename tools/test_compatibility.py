"""Refuse inflated coverage, corrupted statement boundaries and mixed inputs."""

import hashlib
import struct
import unittest

import compatibility as audit
import pilot_fixture as pilot


def line(op, payload=b""):
    return struct.pack("<HH", op, len(payload)) + payload


def function(*lines, kind=7, args=b"", end=0x11, cleanup=b""):
    body = b"".join(lines) + line(end)
    block = struct.pack("<HIBB", kind, len(body), 1, len(args) // 3) + args
    block += bytes([len(cleanup) // 2]) + cleanup
    return line(29) + line(16, block) + body


def record(code, references=(), declarations=(), slots=0):
    fields = [
        (b"EDID", b"fixture\0"),
        (b"SCHR", struct.pack("<5I", 0, len(references), len(code), slots, 0)),
        (b"SCDA", code),
        *((b"SLSD", struct.pack("<I12xB7x", *row)) for row in declarations),
        *references,
    ]
    return b"".join(pilot.FIELD.pack(tag, len(body)) + body for tag, body in fields)


class CompatibilityTest(unittest.TestCase):
    def test_only_the_opener_can_animate_the_bound_gate(self):
        refs = [(b"SCRV", struct.pack("<I", n)) for n in (2, 5)]
        refs.append((b"SCRO", struct.pack("<I", 0x01538432)))
        forward = struct.pack("<HHci", 2, 3, b"n", 1)

        def gap(form=audit.OPEN, switch=forward, gate=forward, owner=2):
            code = function(
                line(0x160E, b"\x02\0\x04\0a %nf\x02\0"),
                line(0x1013, switch),
                struct.pack("<HH", 0x1C, owner),
                line(0x1013, gate),
                line(0x1883, b"\x01\x05\x00R\x03\x00\x00"),
            )
            body = record(code, refs, [(2, 0), (5, 0)], 5)
            script = audit.collect([("SCPT", form, body)], expected=1)[form]
            self.assertFalse(script.error)
            return script.blocker

        self.assertEqual(gap(), "unbound-call-01538432@62")
        self.assertEqual(gap(form=99), "opcode-160E@17")
        for owner in (1, 3):
            self.assertEqual(gap(owner=owner), "reference-prefix@45")
        for bad in [
            forward[:-1],
            forward + b"\0",
            b"\x01" + forward[1:],
            forward.replace(b"\x03", b"\x04"),
            forward.replace(b"n", b"s"),
            forward[:-4] + bytes(4),
            forward[:-1] + b"\x80",
        ]:
            with self.subTest(operands=bad):
                self.assertEqual(gap(switch=bad), "opcode-1013@32")
                self.assertEqual(gap(gate=bad), "reference-prefix@45")

    def test_only_the_opener_can_advance_past_valid_effects(self):
        refs = [(b"SCRV", struct.pack("<I", n)) for n in (2, 4)]
        refs.append((b"SCRO", struct.pack("<I", 20)))
        args = b"\x02\0\x04\x04\0\x04"
        message = b"\x02\0\x04\0a %nf\x04\0"
        removal = b"\x02\0r\x02\0n\x01\0\0\0"

        def gap(form=audit.OPEN, text=message, owner=1, item=removal):
            code = function(
                line(0x160E, text),
                struct.pack("<HH", 0x1C, owner),
                line(0x1052, item),
                line(0x1013),
                args=args,
            )
            body = record(code, refs, [(2, 0), (4, 0)], 4)
            script = audit.collect([("SCPT", form, body)], expected=1)[form]
            self.assertFalse(script.error)
            return script.blocker

        self.assertEqual(gap(), "opcode-1013@56")
        self.assertEqual(gap(form=99), "opcode-160E@23")
        for bad in [
            message[:-1],
            message + b"\0",
            b"\x01" + message[1:],
            message.replace(b"a %n", b"a %x"),
            message.replace(b"a %n", b"%n%n"),
            message.replace(b"a %n", b"$ %n"),
            message.replace(b"a %n", b"| %n"),
            message.replace(b"f", b"r"),
            message[:-2] + b"\x01\0",
        ]:
            with self.subTest(message=bad):
                self.assertEqual(gap(text=bad), "opcode-160E@23")
        for bad in [
            removal[:-1],
            removal + b"\0",
            b"\x01" + removal[1:],
            removal.replace(b"r", b"f"),
            removal.replace(b"n", b"s"),
            removal[:3] + b"\x03" + removal[4:],
            removal[:-4] + bytes(4),
            removal[:-4] + b"\xff" * 4,
        ]:
            with self.subTest(removal=bad):
                self.assertEqual(gap(item=bad), "reference-prefix@38")
        self.assertEqual(gap(owner=3), "reference-prefix@38")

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
            (function(line(0x1E)), "missing-invocation-context"),
        ]:
            with self.subTest(reason=reason):
                self.assertEqual(audit.parse(record(raw)).blocker, reason)

    def test_ref_binding_and_next_gap_are_distinct(self):
        refs = [(b"SCRV", struct.pack("<I", 34))]
        fields = [(34, 0), (1, 0), (34, 0), (2, 1)]
        args = b"\x22\0\x04\x01\0\x00\x02\0\x01"
        script = audit.parse(
            record(function(line(0x1666), args=args), refs, fields, 40)
        )
        self.assertEqual(script.ref_parameters, (34,))
        self.assertTrue(script.bindable)
        self.assertEqual(script.blocker, "opcode-1666@26")
        prefix = struct.pack("<HH", 28, 1)
        code = function(prefix + line(0x1021), args=args)
        self.assertEqual(
            audit.parse(record(code, refs, fields, 40)).blocker, "reference-prefix@26"
        )

    def test_binder_limits_and_unsupported_types(self):
        slots = [(i, 1) for i in range(1, 12)]
        args = b"".join(struct.pack("<HB", *slot) for slot in slots)
        for raw, fields, count, reason in [
            (function(args=args[:-3]), slots, 96, "missing-invocation-context"),
            (function(args=args), slots, 97, "argument-limit@4"),
            (function(), (), 97, "local-limit@4"),
            (function(cleanup=b"\x01\0"), [(1, 0)], 1, "function-local-cleanup@4"),
            (function(args=b"\x01\0\x02"), [(1, 1)], 1, "parameter-type-2@4"),
            (function(args=b"\x01\0\x03"), [(1, 0)], 1, "parameter-type-3@4"),
            (function(kind=1), (), 0, "event-1@4"),
            (line(29), (), 0, "no-block"),
        ]:
            with self.subTest(reason=reason):
                script = audit.parse(record(raw, declarations=fields, slots=count))
                self.assertEqual(script.blocker, reason)
                self.assertEqual(
                    script.bindable, reason == "missing-invocation-context"
                )

    def test_inconsistent_parameter_metadata(self):
        ref = [(b"SCRV", struct.pack("<I", 1))]
        arg = b"\x01\0\x04"
        for args, refs, fields in [
            (arg, (), [(1, 0)]),
            (arg, ref, []),
            (arg, ref, [(1, 1)]),
            (arg, ref, [(1, 1), (1, 0)]),
            (arg, ref * 2, [(1, 0)]),
            (arg * 2, ref, [(1, 0)]),
            (b"\x01\0\x01", (), [(1, 0)]),
            (b"\x01\0\x00", ref, [(1, 0)]),
            (b"\x02\0\x01", (), [(2, 1)]),
            (b"\x00\0\x01", (), [(0, 1)]),
        ]:
            with (
                self.subTest(args=args, refs=refs, fields=fields),
                self.assertRaises(ValueError),
            ):
                audit.parse(record(function(args=args), refs, fields, 1))

    def test_standalone_probe_is_not_a_bound_call_target(self):
        call = line(0x1883, b"\x01\x05\x00R\x01\x00\x00")
        for target in (0x015FBB93, 0x01517A98, 0x01521173, 0x0151A3B5):
            with self.subTest(target=target):
                self.assertIn(target, audit.FULL)
                script = audit.parse(
                    record(function(call), [(b"SCRO", struct.pack("<I", target))])
                )
                self.assertEqual(script.blocker, f"unbound-call-{target:08X}@17")

    def test_search_breaks_are_specific_to_the_two_bound_loops(self):
        def gap(form=0x0151A3B5, first=260, second=348, data=b""):
            code = function(
                line(0x1765, bytes(first - 21)),
                line(0x176E),
                line(0x1765, bytes(second - first - 8)),
                line(0x176E, data),
            )
            return audit.collect([("SCPT", form, record(code))], expected=1)[
                form
            ].blocker

        self.assertEqual(gap(), "missing-invocation-context")
        self.assertEqual(gap(form=10), "opcode-176E@260")
        self.assertEqual(gap(first=262), "opcode-176E@262")
        self.assertEqual(gap(second=351), "opcode-176E@351")
        self.assertEqual(gap(data=b"x"), "opcode-176E@348")

    def test_activation_event_is_specific_to_the_bound_keyhole(self):
        def event(kind=2, extra=b"\0\0", tail=b""):
            body = line(0x1E) + line(0x11)
            block = struct.pack("<HI", kind, len(body)) + extra
            return line(0x1D) + line(0x10, block) + body + tail

        def scan(code, form=0x0151AA8C):
            return audit.collect([("SCPT", form, record(code))], expected=1)[form]

        found = scan(event())
        self.assertEqual(found.blocker, "missing-invocation-context")
        self.assertFalse(found.bindable or found.error)
        self.assertEqual(scan(event(), form=10).blocker, "event-2@4")
        self.assertEqual(scan(event(kind=3)).blocker, "event-3@4")
        # A filter or a second block would need its own dispatch rules.
        self.assertTrue(scan(event(extra=b"\1\0")).error)
        self.assertTrue(scan(event(extra=b"")).error)
        for kind in (0, 2):
            self.assertTrue(scan(event(tail=event(kind=kind)[4:])).error)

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

    def test_leading_ref_command_is_separate_from_outer_gap(self):
        def probe(op, prefix, expr, kind=b"SCRV", size=None):
            data = (
                prefix + struct.pack("<H", len(expr) if size is None else size) + expr
            )
            return audit.parse(
                record(
                    function(line(op, data)),
                    [(kind, struct.pack("<I", 3))],
                    [(3, 0)],
                    3,
                )
            )

        token = b" r\x01\0X\x3b\x15\x02\0hi"
        for op, prefix in [
            (0x15, b"s\x01\0"),
            (0x15, b"r\x02\0f\x01\0"),
            (0x16, b"\x01\0"),
            (0x18, b"\x01\0"),
        ]:
            script = probe(op, prefix, token)
            self.assertEqual(script.ref_commands, {17: (3, 0x153B)})
            self.assertEqual(script.blocker, "missing-invocation-context")
        for expr, kind in [
            (b" 1" + token, b"SCRV"),
            (token, b"SCRO"),
            (b" r\x01\0s\x02\0", b"SCRV"),
        ]:
            self.assertFalse(probe(0x16, b"\0\0", expr, kind).ref_commands)
        for bad in [
            token[:5],
            token[:-1],
            token.replace(b"\x01", b"\x00"),
            token.replace(b"\x01", b"\x02"),
        ]:
            with self.assertRaises(ValueError):
                probe(0x16, b"\0\0", bad)
        with self.assertRaises(ValueError):
            probe(0x16, b"\0\0", token, size=len(token) - 1)
