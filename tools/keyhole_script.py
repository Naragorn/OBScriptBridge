"""Specialize the private MOO 5.0.7 keyhole chain into native TES4 statements.

The chosen ACTI model and key, player action and parent link are known in the
private overlay. Bind them in place of model lookup, dynamic calls and cell
enumeration. The optional XP integration is absent in this fixture.
"""

import hashlib
import struct
from pathlib import Path
from typing import NamedTuple

import pilot_fixture as pilot
from quest_fixture import field, record

OPENED, ATTEMPTS, DENIED, PARENT, SELF = range(1, 6)
KEY_IDS = {
    "gold": 0x0151517C,
    "silver": 0x0151517D,
    "iron": 0x0151517E,
    "bronze": 0x0151517B,
}
ACTIVATE, GET_KEY, OPEN = 0x0151AA8C, 0x01517A98, 0x01521173
# Full SCPT bodies include SCHR, SCDA, locals and ordered SCRV/SCRO bindings.
DIGESTS = {
    ACTIVATE: "e0371d94e7718da986ec232ed4643e74f6ce1125942d36895dffff6303854817",
    GET_KEY: "67b0d78c3e7e2fdae527e268aec44c0e81e6275cfff44f14f8d97af58d167944",
    OPEN: "172e88b400df3a7f6d94a8bef2dd65b6a5756a6668196205c6cf68407d0669d0",
}


def u16(n):
    return struct.pack("<H", n)


def sized(data):
    return u16(len(data)) + data


def ref(index):
    return b"r" + u16(index)


def number(n):
    return b"n" + struct.pack("<i", n)


def args(*params):
    return u16(len(params)) + b"".join(params)


def cmd(op, args=b"", target=0):
    # A remote statement's reference prefix counts as part of the one statement.
    prefix = u16(0x1C) + u16(target) if target else b""
    return prefix + u16(op) + sized(args)


def expr(op, args=b"", target=0):
    return b" " + (ref(target) if target else b"") + b"X" + cmd(op, args)


def lit(n):
    return b" " + str(n).encode("ascii")


def var(slot, is_ref=False):
    return (b" f" if is_ref else b" s") + u16(slot)


def form(index):
    return b" Z" + u16(index)


def set_local(slot, value, is_ref=False):
    return cmd(0x15, var(slot, is_ref)[1:] + sized(value))


def when(condition, yes, no=()):
    lines = [cmd(0x16, u16(len(yes)) + sized(condition)), *yes]
    if no:
        lines.extend([cmd(0x17, u16(len(no))), *no])
    return [*lines, cmd(0x19)]


def message(text):
    return cmd(0x1059, args(sized(text.encode("cp1252"))) + bytes(6))


def encode(script_id, name, statements, variables, refs, block=2):
    """Emit one native object script. Negative reference entries name local slots."""
    if block not in (0, 2, 24):
        raise ValueError("Unsupported script block")
    body = b"".join(statements) + cmd(0x11)
    header = struct.pack("<HI", block, len(body)) + (u16(0) if block else b"")
    code = cmd(0x1D) + cmd(0x10, header) + body
    return script_record(script_id, name, code, variables, refs)


def script_record(script_id, name, code, variables, refs):
    if not 0x01000000 < script_id < 0x02000000:
        raise ValueError("Expected a private script ID")
    if any(not (0 < x < 0x02000000 or -len(variables) <= x < 0) for x in refs):
        raise ValueError("Invalid script reference")
    data = [
        field(b"EDID", f"{name}{script_id:08X}".encode("ascii") + b"\0"),
        field(b"SCHR", struct.pack("<5I", 0, len(refs), len(code), len(variables), 0)),
        field(b"SCDA", code),
    ]
    for i, label in enumerate(variables, 1):
        data.append(field(b"SLSD", struct.pack("<I12xB7x", i, -i not in refs)))
        data.append(field(b"SCVR", label.encode("ascii") + b"\0"))
    for value in refs:
        data.append(
            field(b"SCRV" if value < 0 else b"SCRO", struct.pack("<I", abs(value)))
        )
    return record(b"SCPT", script_id, b"".join(data))


def scripts(raw):
    if hashlib.sha256(raw).hexdigest() != pilot.ESP_SHA256:
        raise ValueError("Expected MOO 5.0.7")
    result = {}
    for kind, form_id, body in pilot.records(raw):
        if form_id not in DIGESTS:
            continue
        if (
            kind != "SCPT"
            or form_id in result
            or hashlib.sha256(body).hexdigest() != DIGESTS[form_id]
        ):
            raise ValueError("Unexpected MOO keyhole script")
        parts = list(pilot.fields(body))
        code = pilot.single(parts, b"SCDA")
        refs = [
            int.from_bytes(v, "little") * (-1 if k == b"SCRV" else 1)
            for k, v in parts
            if k in (b"SCRO", b"SCRV")
        ]
        result[form_id] = code, refs
    if result.keys() != DIGESTS.keys():
        raise ValueError("Incomplete keyhole chain")
    return result


def select_key(code, refs, material):
    """Fold CompareModelPath branches and the bronze fallback at overlay build time."""
    if refs != [-3, -4, *KEY_IDS.values()]:
        raise ValueError("Wrong GetKey bindings")
    target = f"\\Keyhole{material.title()}.nif".encode("ascii")
    selected = 6
    for index, (start, end) in enumerate(((20, 57), (70, 109), (122, 159)), 3):
        suffix = code[start + 21 : end]
        comparison = expr(0x153B, args(sized(suffix)), 1)
        branch = cmd(0x16 if index == 3 else 0x18, u16(1) + sized(comparison))
        if code[start:end] != branch or code[end : end + 13] != set_local(
            4, form(index), True
        ):
            raise ValueError("Invalid GetKey branch")
        if target.lower() == suffix.lower():
            selected = index
    if code[172:191] != cmd(0x17, u16(1)) + set_local(4, form(6), True):
        raise ValueError("Invalid default key")
    if refs[selected - 1] != KEY_IDS[material]:
        raise ValueError("Key material mismatch")
    return refs[selected - 1]


class Rule(NamedTuple):
    missing: str
    amount: int


def specialize(esp: Path, material: str) -> Rule:
    if material not in KEY_IDS:
        raise ValueError("Unsupported key material")
    original = scripts(esp.read_bytes())
    action, bindings = original[ACTIVATE]
    if bindings != [-2, GET_KEY, OPEN] or action[49:66] != cmd(
        0x16, u16(1) + sized(var(5) + lit(0) + b" ==")
    ):
        raise ValueError("Invalid OnActivate guard")
    selected = select_key(*original[GET_KEY], material)
    code, refs = original[OPEN]
    if refs[:6] != [-2, -5, -3, -4, 0x14, KEY_IDS["iron"]]:
        raise ValueError("Invalid open bindings")
    count = expr(0x102F, args(ref(4)), 1)
    if code[26:53] != cmd(0x16, u16(7) + sized(count + lit(0) + b" ==")):
        raise ValueError("Invalid key check")
    # Resolve MessageEx's name substitution to a native Message literal.
    offset = 91 if selected == refs[5] else 141
    length = struct.unpack_from("<H", code, offset + 6)[0]
    text = code[offset + 8 : offset + 8 + length].decode("cp1252")
    if text.count("%n") != 1:
        raise ValueError("Invalid key message")
    amount = struct.unpack_from("<i", code, 212)[0]
    if amount != 1 or code[198:216] != cmd(0x1052, args(ref(4), number(amount)), 1):
        raise ValueError("Invalid key consumption")
    return Rule(text.replace("%n", material.title() + " Key"), amount)


def increment(slot):
    return set_local(slot, var(slot) + lit(1) + b" +")


def player_only(lines, player=1):
    return when(expr(0x10CD) + form(player) + b" ==", lines)


def lock_lines(rule, player, key, parent, caller):
    success = [
        cmd(0x1052, args(ref(key), number(rule.amount)), player),
        set_local(OPENED, lit(1)),
        cmd(0x1013, args(u16(3), number(1))),
        cmd(0x100D, args(ref(caller), number(1)), parent),
    ]
    linked = [
        set_local(PARENT, expr(0x1113), True),
        set_local(SELF, expr(0x10CE), True),
        *when(var(PARENT, True), when(var(SELF, True), success)),
    ]
    locked = [
        increment(ATTEMPTS),
        *when(
            expr(0x102F, args(ref(key)), player) + lit(0) + b" ==",
            [increment(DENIED), message(rule.missing)],
            linked,
        ),
    ]
    return player_only(when(var(OPENED) + lit(0) + b" ==", locked), player)


def build(esp: Path, script_id: int, key_id: int, material: str) -> bytes:
    if key_id <= 0 or key_id == script_id:
        raise ValueError("Invalid key ID")
    rule = specialize(esp, material)
    # Native parent activation follows Oblivion.esm 0003B552. References 3 and
    # 4 are the gate and the calling switch, never the player.
    lines = lock_lines(rule, 1, 2, 3, 4)
    return encode(
        script_id,
        "OBScriptBridgeKeyhole",
        lines,
        ["opened", "attempts", "denied", "myParent", "mySelf"],
        [0x14, key_id, -PARENT, -SELF],
    )


def grant_lines(player, key):
    grant = [set_local(1, lit(1)), cmd(0x1002, args(ref(key), number(1)), player)]
    return player_only(when(var(1) + lit(0) + b" ==", grant), player)


def supply(script_id: int, key_id: int) -> bytes:
    """One-use test supply to stand in for the gauntlet boss's loot."""
    if key_id <= 0 or key_id == script_id:
        raise ValueError("Invalid key ID")
    lines = grant_lines(1, 2)
    return encode(script_id, "OBScriptBridgeSupply", lines, ["used"], [0x14, key_id])


def stock_switch(esm):
    """Keep the original ARSwitch01 activation and GameMode for unrelated refs."""
    with esm.open("rb") as source:
        source.seek(0x2AFDF3)
        head = source.read(20)
        body = source.read(1201)
    if (
        len(head) != 20
        or pilot.RECORD.unpack(head)[:4] != (b"SCPT", 1201, 0, 0x4CAEF)
        or hashlib.sha256(body).hexdigest()
        != "7ad7df8f9d83fde6847cf62581c6d9e7da94cd4bffca9d37d5c8474f0647d769"
    ):
        raise ValueError("Unexpected stock wall switch script")
    parts = list(pilot.fields(body))
    code = bytearray(pilot.single(parts, b"SCDA"))
    # Rebind the original target, self and busy locals. Keep command reference
    # indices intact, including the stock player check and prison door behavior.
    mapping = {1: PARENT, 3: SELF, 4: 6}
    for offset, old in ((26, 4), (38, 1), (53, 3), (99, 4), (255, 4), (270, 4)):
        if code[offset : offset + 2] != u16(old):
            raise ValueError("Unexpected stock wall switch local")
        code[offset : offset + 2] = u16(mapping[old])
    refs = []
    for tag, raw in parts:
        if tag in (b"SCRV", b"SCRO"):
            index = int.from_bytes(raw, "little")
            refs.append(-mapping[index] if tag == b"SCRV" else index)
    return bytes(code[16:220]), bytes(code[224:]), refs


def dispatch(
    esp: Path,
    script_id: int,
    gold: int,
    silver: int,
    *,
    esm=None,
    supplies=True,
    materials=("gold", "silver"),
) -> bytes:
    """Bind four persistent REFRs to an override of the stock wall switch ACTI.

    Other materials give the first and second lock another key and message.
    """
    owners = (0x01000F32, 0x01000F39, 0x01000F3A, 0x01000F3B)
    if min(gold, silver) <= 0 or len({script_id, gold, silver, *owners}) != 7:
        raise ValueError("Invalid dispatch IDs")
    original, game_mode, refs = stock_switch(esm or esp.with_name("Oblivion.esm"))
    if len(refs) != 12 or refs[0] != -PARENT or refs[9:11] != [-SELF, 0x14]:
        raise ValueError("Unexpected stock wall switch bindings")
    refs = [*refs, gold, silver, *owners]
    actions = [
        lock_lines(specialize(esp, materials[0]), 11, 13, 1, 10),
        lock_lines(specialize(esp, materials[1]), 11, 14, 1, 10),
        grant_lines(11, 13) if supplies else [],
        grant_lines(11, 14) if supplies else [],
    ]
    lines = []
    for index, action in enumerate(actions, 15):
        # Return even for a non-player actor or a repeated activation. A private
        # switch must never bypass the key check via stock parent activation.
        lines.extend(when(expr(0x10CE) + form(index) + b" ==", [*action, cmd(0x1E)]))
    body = b"".join(lines) + original + cmd(0x11)
    code = (
        cmd(0x1D) + cmd(0x10, struct.pack("<HIH", 2, len(body), 0)) + body + game_mode
    )
    return script_record(
        script_id,
        "OBScriptBridgeWallSwitch",
        code,
        ["opened", "attempts", "denied", "myParent", "mySelf", "busy"],
        refs,
    )
