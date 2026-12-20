"""Reconstruct the 13 interactive trial poses from the independent room model."""

import math

import verify_rooms


def expected(seed, quest):
    if seed not in (1871, 66468):
        raise ValueError("Unexpected walk seed")
    model = verify_rooms.Probe((15, 23), 1, seed=seed)
    while model.active:
        model.step()
    ax = model.plate[0]
    ay = model.bounds[1] + 1

    def point(events):
        ((x, y),) = [xy for xy, event in model.events.items() if event in events]
        return 1024 + (x - ax) * 512, 1024 + (y - ay) * 512

    gx, gy = point([37])
    sx, sy = point([43, 44])
    px, py = point([39])
    gold = 44 in model.events.values()
    switch = (sx, sy + 88, 2152, 1)
    yield 0x1E7A5, gx, gy, 2122, 2
    yield 0x228B7, *(switch if gold else (1024, -8192, -8192, 0))
    yield 0x4BC6E, px, py, 2025, 0
    yield 0x1E7A5, px, py - 256, 2122, 1
    yield 0x52022, px, py + 256, 2122, 1
    yield 0x34, px, sy, 2096, 2
    yield 0x34, sx, sy, 2096, 0
    yield 0x34, sx, sy, 2096, 3
    yield 0x228B7, *((8192, -8192, -8192, 0) if gold else switch)
    for i in range(2):
        yield 0x228B7, 1024 + i * 512, 512, 2160, 3
    for i in range(2):
        yield 0x34, 1024 + i * 512, 610, 2096, 2


def check(text, nonce, pid, tid, quest, seed):
    quest = int(quest)
    lines = [f"GATE9 {nonce} {pid} {tid} {quest}"]
    for i, (base, x, y, z, turns) in enumerate(
        expected(seed, quest), quest - 0xED3 + 0xF31
    ):
        yaw = verify_rooms.float32(turns * math.pi / 2)
        lines.append(f"object {i} {base} {x} {y} {z} {yaw:.9g}")
    rows = text.split("\n")
    if rows[:14] != lines or len(rows) != 29 or rows[27:] != ["checked 13 8", ""]:
        raise ValueError("Different gate placement or missing pairing")
    for wanted, live in zip(lines[1:], rows[14:27], strict=True):
        target = wanted.split()
        fields = live.split()
        if len(fields) != 7 or fields[:3] != ["live", *target[1:3]]:
            raise ValueError("Wrong live gate binding")
        delta = [
            float(a) - float(b) for a, b in zip(fields[3:], target[3:], strict=True)
        ]
        if (
            not all(map(math.isfinite, delta))
            or max(map(abs, delta[:3])) > 0.01
            or abs(math.remainder(delta[3], math.tau)) > 1e-5
        ):
            raise ValueError("Different live gate pose")
