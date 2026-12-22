"""Audit outer SCDA statements and join them to observed host VM dispatches.

Only the original, pinned MOO record set is accepted. A structurally readable
body is not evidence that its expressions, nested commands or effects work.
"""

import hashlib
import struct
from collections import Counter
from dataclasses import dataclass, field

import chain_fixture as chain
import generator_fixture as generator
import pilot_fixture as pilot
import rooms_fixture as rooms
from keyhole_script import ACTIVATE, GET_KEY, OPEN

TOTAL = 1899
GET_GATE = 0x0151A3B5
MAX_PARAMETERS = 10
MAX_LOCALS = 96
# Opening function only. Forward and a literal flag of one.
PLAY_FORWARD = struct.pack("<HHci", 2, 3, b"n", 1)
# The two VMs dispatch these outer statements. Their operands, variable
# bindings and nested commands have considerably narrower support.
STATEMENTS = {
    0x11,
    0x15,
    0x16,
    0x17,
    0x18,
    0x19,
    0x1E,
    0x1765,
    0x176B,
    0x176C,
    0x1883,
    0x1884,
    0x18A2,
}
FRAGMENTS = {
    chain.INIT: (
        (chain.GUARD, chain.AFTER),
        (7088, 7118),
        (7400, 7421),
        (7328, 7358),
        (7568, 7589),
    ),
    chain.EVENTS: ((188, 233), (17, 308)),
    generator.TILES: ((2928, 6428),),
}
BOUND_TARGETS = (
    {pilot.SIDES, pilot.TILE, chain.ALCOVE, chain.TUNNEL}
    | set(generator.SCRIPTS)
    | set(rooms.SCRIPTS)
) - FRAGMENTS.keys()
# These are standalone calls. Other scripts cannot assume a binding to them.
REF_PROBES = {
    0x014404FF: 16,
    0x014F973C: 5,
    0x01508120: 8,
    0x015EF50E: 3,
    0x015EF510: 3,
    0x015FBB93: 3,
}
# Whole bodies entered, including Open's deliberate stops before effects.
FULL = BOUND_TARGETS | REF_PROBES.keys() | {ACTIVATE, GET_KEY, OPEN, GET_GATE}


@dataclass
class Script:
    name: str = ""
    code: bytes = b""
    ops: dict[int, int] = field(default_factory=dict)
    calls: set[int] = field(default_factory=set)
    blocker: str = ""
    error: str = ""
    local_count: int = 0
    declarations: tuple[tuple[int, int], ...] = ()
    references: tuple[tuple[bytes, int], ...] = ()
    ref_parameters: tuple[int, ...] = ()
    bindable: bool = False
    ref_commands: dict[int, tuple[int, int]] = field(default_factory=dict)


def reason(script, offset, text):
    if not script.blocker:
        script.blocker = f"{text}@{offset}"


def check_parameters(script, parameters):
    # SLSD may be sparse or repeat a slot with an identical type flag.
    flags = {}
    for slot, flag in script.declarations:
        if not 1 <= slot <= script.local_count or flag not in (0, 1):
            raise ValueError("invalid local declaration")
        if flags.setdefault(slot, flag) != flag:
            raise ValueError("conflicting local declarations")
    refs = set()
    for kind, slot in script.references:
        if kind == b"SCRV":
            if flags.get(slot) != 0 or slot in refs:
                raise ValueError("invalid local reference")
            refs.add(slot)
    if len({s for s, _ in parameters}) != len(parameters):
        raise ValueError("duplicate parameter slot")
    for slot, tag in parameters:
        if slot not in flags or (tag == 4) != (slot in refs):
            raise ValueError("inconsistent parameter reference")
        if tag in (0, 1) and flags[slot] != tag:
            raise ValueError("inconsistent numeric parameter type")


def begin(script, offset, line, *, event=False):
    if len(line) < 6:
        raise ValueError("short block")
    kind, length = struct.unpack_from("<HI", line)
    if kind == 2 and event:
        # OnActivate without an object filter. It is never a bindable function.
        # The runtime accepts one block that spans the rest of the script.
        if len(line) != 8 or line[6:] != b"\0\0":
            raise ValueError("unexpected activation filter")
        if offset != 4 or 8 + len(line) + length != len(script.code):
            raise ValueError("activation block does not span the script")
    elif kind != 7:
        reason(script, offset, f"event-{kind}")
    else:
        if len(line) < 9 or line[6] != 1:
            raise ValueError("invalid function header")
        count = line[7]
        end = 8 + count * 3
        if end >= len(line) or len(line) != end + 1 + line[end] * 2:
            raise ValueError("invalid function arguments")
        parameters = list(struct.iter_unpack("<HB", line[8:end]))
        check_parameters(script, parameters)
        script.ref_parameters = tuple(slot for slot, tag in parameters if tag == 4)
        if count > MAX_PARAMETERS:
            reason(script, offset, "argument-limit")
        for _, tag in parameters:
            if tag not in (0, 1, 4):
                reason(script, offset, f"parameter-type-{tag}")
        if line[end]:
            reason(script, offset, "function-local-cleanup")
        if script.local_count > MAX_LOCALS:
            reason(script, offset, "local-limit")
        script.bindable = (
            not script.blocker
            and offset == 4
            and 8 + len(line) + length == len(script.code)
        )
    return offset + 4 + len(line) + length


def call(script, offset, line, refs):
    if len(line) < 7 or line[:4] != b"\x01\x05\x00R":
        raise ValueError("invalid statement call")
    index = int.from_bytes(line[4:6], "little")
    if not 1 <= index <= len(refs):
        raise ValueError("bad call reference")
    kind, target = refs[index - 1]
    if kind == b"SCRO":
        script.calls.add(target)
        if target not in BOUND_TARGETS:
            reason(script, offset, f"unbound-call-{target:08X}")
    else:
        reason(script, offset, "dynamic-call")
    # Only the existing outpost fixture has direct call bindings in this scan.
    # Its outgoing argument buffer is smaller than the general typed binder.
    if line[6] > 7:
        reason(script, offset, "argument-limit")


def leading_command(script, offset, op, line, refs):
    """Recognize only a command on a local Ref at the start of a classic expression."""
    # Set carries a local destination, optionally qualified. If/ElseIf start
    # with a 16-bit jump count. The expression length excludes its own word.
    start = 2
    if op == 0x15:
        start = 6 if line.startswith(b"r") else 3
    expr = line[start + 2 :]
    if len(line) < start + 2 or len(expr) != struct.unpack_from("<H", line, start)[0]:
        raise ValueError("invalid classic expression size")
    if not expr.startswith(b" r") or expr[4:5] != b"X":
        return
    if len(expr) < 9:
        raise ValueError("truncated command on reference")
    index, command, size = struct.unpack_from("<HxHH", expr, 2)
    if not 1 <= index <= len(refs) or size > len(expr) - 9:
        raise ValueError("invalid command on reference")
    kind, slot = refs[index - 1]
    if kind == b"SCRV":
        script.ref_commands[offset] = slot, command


def message_shape(line, refs):
    if len(line) < 7:
        return False
    count, size = struct.unpack_from("<HH", line)
    if count != 2 or not 1 <= size <= 255 or len(line) != size + 7:
        return False
    text = line[4:-3]
    token, slot = struct.unpack_from("<cH", line, len(line) - 3)
    return (
        token == b"f"
        and (b"SCRV", slot) in refs
        and not text.startswith(b"$")
        and text.count(b"%") == 1
        and b"%n" in text.lower()
        and all(32 <= c <= 126 and c not in b"{}|" for c in text)
    )


def removal_shape(command, receiver, refs):
    if len(command) != 14 or refs[receiver - 1][0] != b"SCRV":
        return False
    opcode, size, count, ref, index, number, amount = struct.unpack("<HHHcHci", command)
    return (
        (opcode, size, count, ref, number) == (0x1052, 10, 2, b"r", b"n")
        and 1 <= index <= len(refs)
        and refs[index - 1][0] == b"SCRV"
        and amount > 0
    )


def prefixed_effect(opcode, command, receiver, refs):
    if opcode == 0x1052:
        return removal_shape(command, receiver, refs)
    # The opener resolves the parent gate into local slot 5.
    return (
        opcode == 0x1013
        and refs[receiver - 1] == (b"SCRV", 5)
        and command[4:] == PLAY_FORWARD
    )


def scan(script, refs, *, effects=False, search=False, event=False):
    code = script.code
    if not code.startswith(line_header := b"\x1d\0\0\0"):
        raise ValueError("missing script header")
    script.ops[0] = 0x1D
    cursor = len(line_header)
    end = None
    while cursor < len(code):
        offset = cursor
        if cursor + 4 > len(code):
            raise ValueError("truncated statement header")
        op, size = struct.unpack_from("<HH", code, cursor)
        script.ops[offset] = op
        cursor += 4
        if end is None and op != 0x10:
            raise ValueError("expected block")
        if op == 0x1C:
            # The second word is a reference index, not a byte count.
            if not 1 <= size <= len(refs) or cursor + 4 > len(code):
                raise ValueError("invalid reference prefix")
            opcode, payload = struct.unpack_from("<HH", code, cursor)
            if opcode in (0x10, 0x11, 0x1C, 0x1D):
                raise ValueError("missing reference command")
            after = cursor + 4 + payload
            if after > len(code):
                raise ValueError("truncated reference command")
            if effects and prefixed_effect(opcode, code[cursor:after], size, refs):
                # The trace counts the pair at its prefix. Keep both records
                # in the static scan for the outer statement inventory.
                script.ops[cursor] = opcode
                cursor = after
                continue
            reason(script, offset, "reference-prefix")
            continue
        if cursor + size > len(code):
            raise ValueError("truncated statement")
        line = code[cursor : cursor + size]
        cursor += size
        if op == 0x10:
            if end is not None:
                raise ValueError("nested block")
            end = begin(script, offset, line, event=event)
        elif op == 0x11:
            if size or cursor != end:
                raise ValueError("wrong block boundary")
            end = None
        elif op in (0x15, 0x16, 0x18):
            leading_command(script, offset, op, line, refs)
        elif op == 0x1883:
            call(script, offset, line, refs)
        elif effects and (
            (op == 0x160E and message_shape(line, refs))
            or (op == 0x1013 and line == PLAY_FORWARD)
        ):
            continue
        elif search and op == 0x176E and offset in (260, 348) and not line:
            # Empty Break at the two loop exits in the bound search only.
            continue
        elif op not in STATEMENTS:
            reason(script, offset, f"opcode-{op:04X}")
    if end is not None:
        raise ValueError("unterminated block")
    if not script.blocker:
        script.blocker = (
            "missing-invocation-context" if len(script.ops) > 1 else "no-block"
        )


def parse(body):
    parts = list(pilot.fields(body))
    code = pilot.single(parts, b"SCDA")
    name = pilot.single(parts, b"EDID").rstrip(b"\0").decode("ascii")
    _, count, size, slots, _ = struct.unpack("<5I", pilot.single(parts, b"SCHR"))
    refs = tuple(
        (k, struct.unpack("<I", v)[0]) for k, v in parts if k in (b"SCRO", b"SCRV")
    )
    declarations = tuple(struct.unpack("<I12xB7x", v) for k, v in parts if k == b"SLSD")
    if len(refs) != count or len(code) != size:
        raise ValueError("script metadata mismatch")
    script = Script(
        name, code, local_count=slots, declarations=declarations, references=refs
    )
    scan(script, refs)
    return script


def collect(records, expected=TOTAL):
    items = {}
    for kind, form, body in records:
        if kind != "SCPT":
            continue
        if form in items:
            raise ValueError(f"duplicate FormID {form:08X}")
        try:
            script = parse(body)
            # Only the opener receives a player, switch and linked gate.
            if form == OPEN and script.blocker.startswith("opcode-160E@"):
                script.blocker = ""
                scan(script, script.references, effects=True)
            elif form == GET_GATE and script.blocker.startswith("opcode-176E@"):
                script.blocker = ""
                scan(script, script.references, search=True)
            elif form == ACTIVATE and script.blocker == "event-2@4":
                script.blocker = ""
                scan(script, script.references, event=True)
            items[form] = script
        except (ValueError, struct.error) as error:
            items[form] = Script(error=str(error))
    if len(items) != expected:
        raise ValueError(f"expected {expected} scripts, got {len(items)}")
    return dict(sorted(items.items()))


@dataclass
class Visits:
    entries: int = 0
    counts: Counter = field(default_factory=Counter)


def body_ranges(form, script):
    if form in FULL:
        return [(0, len(script.code))]
    return FRAGMENTS.get(form, ())


def hits(lines, scripts):
    """Match the exact interpreted slice to the offsets of the full record."""
    seen, visited = set(), {}
    for line in lines:
        raw, digest, entries, *pairs = line.split()
        form = int(raw)
        if form not in scripts or (form, digest) in seen or int(entries) <= 0:
            raise ValueError("unknown or duplicate trace")
        seen.add((form, digest))
        script = scripts[form]
        (span,) = [
            (start, end)
            for start, end in body_ranges(form, script)
            if hashlib.sha256(script.code[start:end]).hexdigest() == digest
        ]
        start, end = span
        counts = {}
        for pair in pairs:
            local, count = map(int, pair.split(":"))
            pos = start + local
            if (
                not start <= pos < end
                or pos in counts
                or pos not in script.ops
                or script.ops[pos] in (0x1D, 0x10)
                or count <= 0
            ):
                raise ValueError("invalid statement hit")
            counts[pos] = count
        first = next(
            (
                p
                for p, op in script.ops.items()
                if start <= p < end and op not in (0x1D, 0x10)
            ),
            None,
        )
        if first is None or counts.get(first, 0) < int(entries):
            raise ValueError("missing frame entry")
        stats = visited.setdefault(form, Visits())
        stats.entries += int(entries)
        stats.counts.update(counts)
    if len(seen) != sum(len(body_ranges(form, scripts[form])) for form in visited):
        raise ValueError("missing body fragment")
    return visited
