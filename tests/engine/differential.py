"""Feed A/B/A quest data through the game routines and fresh C++ processes."""

import argparse
import hashlib
import struct
import subprocess
from pathlib import Path

from native_save import QuestCodec
from roundtrip import COUNT, expected


def exchange(host, pair, cmd, data):
    return subprocess.run(
        [host, pair, cmd], input=data, stdout=subprocess.PIPE, check=True
    ).stdout


def differential(exe, host, pair):
    images = {}
    raw = bytes(COUNT * 8)
    for name in ("a", "b"):
        raw = exchange(host, pair, "edit-" + name, raw)
        values = list(struct.unpack(f"<{COUNT}d", raw))
        record = QuestCodec(exe, values).save()
        if record != expected(values):
            raise ValueError("Unexpected engine save bytes")
        images[name] = record
        print(name, len(record), hashlib.sha256(record).hexdigest())
    if images["a"] == images["b"]:
        raise ValueError("Save images are identical")
    for key in ("a", "b", "a"):
        values = QuestCodec(exe, [0.0] * COUNT, reverse=True).load(images[key])
        payload = struct.pack(f"<{COUNT}d", *values)
        observed = exchange(host, pair, "query", payload)
        expected_result = (
            b"7.5 0 0 1 0 1 1 2\n" if key == "a" else b"0 -2.25 1 0 1 2 0 2\n"
        )
        if observed != expected_result:
            raise ValueError(f"{key} returned {observed!r}")
        print(key, "MOO:", observed.decode().strip())
    damaged = bytearray(images["a"])
    damaged[-2] ^= 1
    values = QuestCodec(exe, [0.0] * COUNT, reverse=True).load(bytes(damaged))
    check = subprocess.run(
        [host, pair, "query"],
        input=struct.pack(f"<{COUNT}d", *values),
        capture_output=True,
        check=False,
    )
    if (
        check.returncode != 1
        or check.stderr != b"incomplete array snapshot\n"
        or check.stdout
    ):
        raise ValueError("Corruption was not rejected by the snapshot check")
    print("A/B/A and corruption checks passed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("game", type=Path)
    parser.add_argument("host", type=Path)
    parser.add_argument("pair", type=Path)
    args = parser.parse_args()
    differential(args.game.read_bytes(), args.host, args.pair)
