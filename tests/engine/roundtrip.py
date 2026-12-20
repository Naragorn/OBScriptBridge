"""Reproduce the numeric quest serialization test against a private local EXE."""

import argparse
import struct
from pathlib import Path

from native_save import QuestCodec

COUNT = 1806


def expected(values):
    rows = [struct.pack("<Id", i, v) for i, v in enumerate(values, 1) if v != 0]
    return struct.pack("<H", len(rows)) + b"".join(rows) + b"\0"


def check(exe, values):
    save = QuestCodec(exe, values)
    serialized = save.save()
    if serialized != expected(values):
        raise ValueError("Unexpected serialized numeric records")
    load = QuestCodec(exe, [0.0] * COUNT, reverse=True)
    if load.load(serialized) != values:
        raise ValueError("Reloaded quest slots differ")
    return serialized


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("game", type=Path)
    args = parser.parse_args()
    exe = args.game.read_bytes()
    for name, values in (
        ("empty", [0.0] * COUNT),
        ("sparse", [7.5] + [0.0] * (COUNT - 2) + [-2.25]),
        ("dense", [n + 0.125 for n in range(COUNT)]),
    ):
        result = check(exe, values)
        print(name, len(result), "bytes OK")


if __name__ == "__main__":
    main()
