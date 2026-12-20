"""Decode the native statements independently and exercise the switch and supply."""

import struct
import unittest
from pathlib import Path
from unittest.mock import patch

import keyhole_script as key
import pilot_fixture as pilot

SCRIPT = 0x01001100
KEY = 0x01001300


def decode(raw):
    [(kind, form, body)] = pilot.records(raw)
    assert kind == "SCPT"
    parts = list(pilot.fields(body))
    script = pilot.single(parts, b"SCDA")
    locals_ = [struct.unpack("<I12xB7x", v) for k, v in parts if k == b"SLSD"]
    refs = [
        int.from_bytes(v, "little") * (-1 if k == b"SCRV" else 1)
        for k, v in parts
        if k in (b"SCRO", b"SCRV")
    ]
    assert struct.unpack("<5I", pilot.single(parts, b"SCHR")) == (
        0,
        len(refs),
        len(script),
        len(locals_),
        0,
    )
    end = 16 + struct.unpack_from("<I", script, 10)[0]
    if end < len(script):
        assert struct.unpack_from("<HHHI", script, end) == (
            16,
            6,
            0,
            len(script) - end - 10,
        )
        assert script[-4:] == struct.pack("<HH", 17, 0)
    assert struct.unpack_from("<HHHHHIH", script) == (
        29,
        0,
        16,
        8,
        2,
        end - 16,
        0,
    )
    lines = []
    pos = 16
    while pos < end:
        cmd, size = struct.unpack_from("<HH", script, pos)
        pos += 4
        target = 0
        if cmd == 28:
            target = size
            cmd, size = struct.unpack_from("<HH", script, pos)
            pos += 4
        lines.append((cmd, target, script[pos : pos + size]))
        pos += size
    assert lines.pop() == (17, 0, b"") and pos == end
    return form, pilot.single(parts, b"EDID"), locals_, refs, lines


def u16(data):
    return struct.unpack_from("<H", data)[0]


class Switch:
    def __init__(self, raw, owner=100):
        self.owner = owner
        _, _, self.slots, self.refs, self.lines = decode(raw)
        self.vars = [0] * (len(self.slots) + 1)
        self.inventory = {}
        self.openings = self.animations = 0
        self.messages = []

    def value(self, expression):
        stack = []
        while expression:
            assert expression[0] == 32
            token = expression[1:2]
            expression = expression[2:]
            if token in (b"s", b"f", b"Z"):
                index = u16(expression)
                stack.append(
                    self.refs[index - 1] if token == b"Z" else self.vars[index]
                )
                expression = expression[2:]
            elif token in (b"0", b"1"):
                stack.append(int(token))
            elif token == b"+":
                stack.append(stack.pop() + stack.pop())
            elif token == b"=":
                assert expression[:1] == b"="
                stack.append(stack.pop() == stack.pop())
                expression = expression[1:]
            elif token == b"X":
                op, count = struct.unpack_from("<HH", expression)
                assert count == 0
                stack.append(
                    {0x10CD: self.actor, 0x1113: self.parent, 0x10CE: self.owner}[op]
                )
                expression = expression[4:]
            else:
                assert token == b"r"
                target, command, op, size, count, tag, ref = struct.unpack_from(
                    "<Hc3HBH", expression
                )
                assert command == b"X"
                assert self.refs[target - 1] == 20
                assert (op, size, count, tag) == (0x102F, 5, 1, ord("r"))
                stack.append(self.inventory.get(self.refs[ref - 1], 0))
                expression = expression[12:]
        assert len(stack) == 1
        return stack[0]

    def activate(self, actor=20, parent=99):
        self.actor, self.parent = actor, parent
        pc = 0
        while pc < len(self.lines):
            op, target, data = self.lines[pc]
            pc += 1
            if op == 22:
                assert u16(data[2:]) == len(data) - 4
                if not self.value(data[4:]):
                    pc += u16(data)
                    op, _, data = self.lines[pc]
                    assert op in (23, 25)
                    pc += 1
            elif op == 23:
                pc += u16(data)
                assert self.lines[pc][0] == 25
            elif op == 25:
                pass
            elif op == 30:
                return
            elif op == 21:
                assert u16(data[3:]) == len(data) - 5
                self.vars[u16(data[1:])] = self.value(data[5:])
            elif op == 0x1059:
                assert u16(data) == 1 and data[-6:] == bytes(6)
                assert u16(data[2:]) == len(data) - 10
                self.messages.append(data[4:-6].decode("ascii"))
            elif op == 0x1013:
                assert struct.unpack("<HHcI", data) == (2, 3, b"n", 1)
                self.animations += 1
            else:
                n, r, index, tag, amount = struct.unpack("<HcHcI", data)
                assert (n, r, tag, amount) == (2, b"r", b"n", 1)
                if op == 0x100D:
                    assert self.vars[-self.refs[target - 1]] == parent != 0
                    assert self.vars[-self.refs[index - 1]] == self.owner
                    self.openings += 1
                else:
                    assert op in (0x1052, 0x1002) and self.refs[target - 1] == 20
                    form = self.refs[index - 1]
                    self.inventory[form] = self.inventory.get(form, 0) + (
                        1 if op == 0x1002 else -1
                    )
        assert pc == len(self.lines)


class KeyholeTest(unittest.TestCase):
    def switch(self):
        with patch.object(key, "specialize", return_value=key.Rule("Needs a key.", 1)):
            return Switch(key.build(Path("fixture"), SCRIPT, KEY, "silver"))

    def test_locked_wrong_key_missing_parent_and_duplicate(self):
        s = self.switch()
        self.assertEqual(s.slots, [(1, 1), (2, 1), (3, 1), (4, 0), (5, 0)])
        self.assertEqual(s.refs, [20, KEY, -4, -5])
        s.activate(actor=99)
        self.assertFalse(any(s.vars))
        s.activate()
        s.inventory[KEY + 1] = 1
        s.activate()
        self.assertEqual(s.vars[1:4], [0, 2, 2])
        self.assertEqual(s.messages, ["Needs a key."] * 2)
        s.inventory[KEY] = 2
        s.activate(parent=0)
        self.assertEqual((s.openings, s.inventory[KEY]), (0, 2))
        s.activate()
        s.activate()
        self.assertEqual(s.inventory, {KEY: 1, KEY + 1: 1})
        self.assertEqual((s.openings, s.animations, s.vars[1]), (1, 1, 1))

    def test_material_dispatch(self):
        bindings = [-3, -4, *key.KEY_IDS.values()]
        selector = bytearray(20)
        for i, material in enumerate(("Gold", "Silver", "Iron"), 3):
            suffix = f"\\Keyhole{material}.nif".encode("ascii")
            match = key.expr(0x153B, key.args(key.sized(suffix)), 1)
            selector.extend(
                key.cmd(22 if i == 3 else 24, key.u16(1) + key.sized(match))
            )
            selector.extend(key.set_local(4, key.form(i), True))
        selector.extend(key.cmd(23, key.u16(1)))
        selector.extend(key.set_local(4, key.form(6), True))
        for material, expected in key.KEY_IDS.items():
            self.assertEqual(key.select_key(selector, bindings, material), expected)
        with self.assertRaises(ValueError):
            key.select_key(selector, bindings[::-1], "silver")
        for offset in (24, 58, 75, 171, 183):
            modified = selector.copy()
            modified[offset] ^= 1
            with self.assertRaises(ValueError):
                key.select_key(modified, bindings, "gold")

    def test_supply_once_and_unique_name(self):
        raw = key.supply(SCRIPT, KEY)
        self.assertNotEqual(decode(raw)[1], decode(key.supply(SCRIPT + 1, KEY))[1])
        s = Switch(raw)
        s.activate(actor=8)
        self.assertEqual(s.inventory, {})
        s.activate()
        s.activate()
        self.assertEqual(s.inventory, {KEY: 1})

    def test_invalid_sources_and_ids(self):
        with (
            patch.object(Path, "read_bytes", return_value=b"wrong"),
            self.assertRaisesRegex(ValueError, "5.0.7"),
        ):
            key.build(Path("fixture"), SCRIPT, KEY, "gold")
        with self.assertRaises(ValueError):
            key.build(Path("missing"), SCRIPT, KEY, "wood")
        for value in (0, -1, 0x02000001, 0x100000000):
            with self.assertRaises(ValueError):
                key.supply(SCRIPT, value)


class DispatchTest(unittest.TestCase):
    def setUp(self):
        bindings = [-4, *range(100, 108), -5, 20, 109]
        stock = (
            key.set_local(6, key.lit(1)),
            key.cmd(16, struct.pack("<HI", 0, 4)) + key.cmd(17),
            bindings,
        )
        with (
            patch.object(key, "specialize", return_value=key.Rule("Needs a key.", 1)),
            patch.object(key, "stock_switch", return_value=stock),
        ):
            self.raw = key.dispatch(Path("test.esp"), SCRIPT, KEY, KEY + 1)

    def test_require_pinned_fallback_and_distinct_ids(self):
        for gold, silver in [
            (0, KEY),
            (KEY, -1),
            (KEY, KEY),
            (SCRIPT, KEY),
            (KEY, 0x01000F3B),
        ]:
            with self.assertRaises(ValueError):
                key.dispatch(Path("missing"), SCRIPT, gold, silver)
        with self.assertRaisesRegex(ValueError, "stock wall switch"):
            key.dispatch(Path("missing"), SCRIPT, KEY, KEY + 1, esm=Path(__file__))

    def test_select_independent_keyholes(self):
        for form, expected in [(0x01000F32, KEY), (0x01000F39, KEY + 1)]:
            s = Switch(self.raw, form)
            self.assertEqual(s.slots, [(1, 1), (2, 1), (3, 1), (4, 0), (5, 0), (6, 1)])
            s.activate(actor=99)
            self.assertFalse(any(s.vars))
            wrong = KEY if expected != KEY else KEY + 1
            s.inventory[wrong] = 1
            s.activate()
            self.assertEqual(s.vars[1:4], [0, 1, 1])
            s.inventory[expected] = 1
            s.activate()
            s.activate()
            self.assertEqual(s.inventory, {wrong: 1, expected: 0})
            self.assertEqual(s.vars[1:], [1, 2, 1, 99, form, 0])
            self.assertEqual((s.openings, s.animations), (1, 1))

    def test_supplies_and_fallthrough(self):
        for form, expected in [(0x01000F3A, KEY), (0x01000F3B, KEY + 1)]:
            s = Switch(self.raw, form)
            s.activate(actor=88)
            self.assertFalse(any(s.vars))
            s.activate()
            s.activate()
            self.assertEqual(s.inventory, {expected: 1})
            self.assertEqual(s.vars[1:], [1, 0, 0, 0, 0, 0])
        s = Switch(self.raw, 0x00001000)
        s.inventory = {KEY: 1, KEY + 1: 1}
        s.activate()
        self.assertEqual(s.inventory, {KEY: 1, KEY + 1: 1})
        self.assertEqual(s.vars[1:], [0, 0, 0, 0, 0, 1])
        self.assertEqual(s.openings, 0)
