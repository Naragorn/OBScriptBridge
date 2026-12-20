"""Cross-check quest bindings, mutations and restoration against an expanded run.

The plugin trace records native readbacks. Keep independent process and loader
evidence too. Host mode can check the same mutations on simulated quest slots.
"""

import argparse
import re
from pathlib import Path

import refute


def read_totals(root):
    """Count ar_Size and both array reads from every previously verified visit."""
    cases = refute.read_cases((root / "cases.bin").read_bytes())
    lines = (root / "result.txt").read_text(encoding="ascii").splitlines()
    visits = inside = 0
    for case, line in zip(cases, lines[1:-1], strict=True):
        x, y, direction, side, *_ = case
        _, _, calls, x1, y1, x2, y2 = map(int, line.split(" "))
        cells = [(x1, y1), (x2, y2)][:calls] if direction else [(x, y)]
        visits += len(cells)
        inside += sum(0 <= i < side and 0 <= j < side for i, j in cells)
    return lines[0].split(" ")[2], visits + inside, inside


def transitions(a, b, c, small):
    # Only nonzero cells are stored. Selecting a root changes its bounds too.
    sides = {a: 30, b: 30, c: 30, small: 1}
    cells = {handle: {} for handle in sides}

    def probe(label, terrain, event, x, y, direction=0):
        points = {
            0: [(x, y)],
            1: [(x - 1, y), (x + 1, y)],
            2: [(x, y - 1), (x, y + 1)],
        }[direction]
        visits = inside = 0
        result = 1
        for i, j in points:
            visits += 1
            if 0 <= i < sides[terrain] and 0 <= j < sides[terrain]:
                inside += 1
                if any(cells[root].get((i, j), 0) != 0 for root in (terrain, event)):
                    result = 0
                    break
        calls = visits if direction else 0
        return (
            f"{label} {terrain} {event} {x} {y} {direction} "
            f"{result} {calls} {visits + inside} {inside}"
        )

    yield probe("clear", a, b, 28, 29)
    cells[a][28, 29] = 7.5
    yield probe("terrain", a, b, 28, 29)
    yield probe("replace", c, b, 28, 29)
    cells[b][29, 29] = -2.25
    yield probe("event", a, b, 29, 29)
    yield probe("replaceEvent", a, c, 29, 29)
    yield probe("smaller", small, b, 29, 29)
    yield probe("first", a, b, 29, 29, 1)
    yield probe("both", c, b, 29, 29, 1)
    yield probe("second", a, b, 29, 28, 2)
    yield probe("both2", a, c, 29, 28, 2)
    cells[a].clear()
    cells[b].clear()
    yield probe("cleared", a, b, 29, 28, 2)
    yield probe("recheck", a, b, 28, 29)


def word(field):
    if not re.fullmatch(r"[1-9][0-9]{0,9}", field) or int(field) >= 0xFFFFFFFF:
        raise ValueError("Invalid quest ID or array handle")
    return int(field)


def check_quest(text, nonce, pid, counts):
    lines = text.split("\n")
    if len(lines) < 4:
        raise ValueError("Incomplete quest trace")
    _, _, _, form, _, _ = lines[0].split(" ")
    quest = word(form)
    if quest & 0xFFFFFF != 0xED3 or not 1 <= quest >> 24 <= 254:
        raise ValueError("Unexpected quest local ID or load index")
    _, *fields = lines[3].split(" ")
    handles = list(map(word, fields))
    if len(handles) != 4 or len(set(handles)) != 4:
        raise ValueError("Expected four distinct array handles")
    a, b, _, _ = handles
    probes = list(transitions(*handles))
    count, map_reads, event_reads = counts
    expected = [
        f"QUEST2 {nonce} {pid} {quest} 1465 1694",
        "original 0 0",
        f"expanded {count} {map_reads} {event_reads}",
        "arrays " + " ".join(fields),
        *probes,
        f"reject 0 {b}",
        f"reject {a} 4294967295",
        "restored 0 0",
        f"PASS {len(probes)}",
        "",
    ]
    for i, (line, reference) in enumerate(zip(lines, expected, strict=True), 1):
        if line != reference:
            raise ValueError(f"Quest line {i} differs, expected {reference!r}")
    return quest


def verify(root, nonce, *, host=False):
    count = refute.verify(
        root,
        host=host,
        require_expanded=True,
        expected_nonce=nonce,
        plugin_log=not host,
    )
    pid, map_reads, event_reads = read_totals(root)
    text = (root / "quest.txt").read_bytes().decode("ascii")
    quest = check_quest(text, nonce, pid, (count, map_reads, event_reads))
    if not host:
        expected = f"NATIVE {quest} {quest + 1} OBScriptBridge.esp OBScriptBridgeQuest 1465 1694\n"
        if (root / "native.txt").read_bytes() != expected.encode("ascii"):
            raise ValueError("Missing or inconsistent native quest identity")
    return count


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--nonce", required=True, help="Independent launch nonce")
    parser.add_argument("--host", action="store_true", help="Require a host trace")
    args = parser.parse_args()
    try:
        count = verify(args.directory, args.nonce, host=args.host)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    mode = "Host" if args.host else "DataLoaded"
    print(f"{mode} matches {count} cases, 12 probes, two refusals and slot restoration")


if __name__ == "__main__":
    main()
