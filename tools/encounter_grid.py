"""Extend the inn's private path grid with a separate component for the room."""

import hashlib
import struct
import zlib
from pathlib import Path

import pilot_fixture as pilot
from quest_fixture import field, record
from verify_rooms import Probe, rectangle
from world_fixture import ORIGIN, PITCH

SOURCE = (
    0x171C320,
    700,
    "0dd133ff0f7ba3bd089611794a347b17d6b5c9ac6791c4cd6695b3d8f3424b36",
)
FORM = 0x30377
ROOMS = {1871: (4, 21, 5, 6), 66468: (1, 22, 6, 5)}
STEP = PITCH // 4
POINT = struct.Struct("<fffB3x")


def inn(esm):
    offset, size, digest = SOURCE
    with esm.open("rb") as file:
        file.seek(offset)
        chunk = file.read(size)
    if hashlib.sha256(chunk).hexdigest() != digest:
        raise ValueError("Missing or modified Olav path grid in Oblivion.esm")
    tag, length, flags, form, _ = pilot.RECORD.unpack_from(chunk)
    if (tag, length, flags, form) != (b"PGRD", size - 20, 0x40000, FORM):
        raise ValueError("Unexpected path grid header")
    body = zlib.decompress(chunk[24:])
    parts = list(pilot.fields(body))
    if [tag for tag, _ in parts] != [b"DATA", b"PGRP", b"PGAG", b"PGRR"]:
        raise ValueError("Unexpected path grid fields")
    data, points, bits, edges = (value for _, value in parts)
    count = struct.unpack("<H", data)[0]
    if len(points) != count * POINT.size or bits != bytes((count + 7) // 8):
        raise ValueError("Expected a manually placed inn grid")
    return count, bytearray(points), bytearray(edges)


def room(seed):
    if seed not in ROOMS:
        raise ValueError("Unsupported encounter seed")
    model = Probe((15, 23), 1, seed=seed)
    while model.active:
        model.step()
    if model.bounds != ROOMS[seed]:
        raise ValueError("Unexpected encounter room bounds")
    left, bottom, width, height = model.bounds
    ax, plate_y = model.plate
    ay = bottom + 1
    masks = dict(rectangle(*model.bounds))
    masks[ax, plate_y - 1] = 196
    if any(
        model.tiles.get(point) != 2048 + mask or model.height.get(point, 0)
        for point, mask in masks.items()
    ):
        raise ValueError("Incomplete or uneven room")
    if any(event == 40 and point not in masks for point, event in model.events.items()):
        raise ValueError("Creature outside room")
    # Keep the outermost points on the tile centers, inside all four walls.
    # Stock ARRmFloor01 placements put navigation 24 units above the origin.
    x0 = ORIGIN[0] + (left - ax) * PITCH
    y0 = ORIGIN[1] + (bottom - ay) * PITCH
    return [
        (x0 + dx, y0 + dy)
        for dx in range(0, (width - 1) * PITCH + 1, STEP)
        for dy in range(0, (height - 1) * PITCH + 1, STEP)
    ]


def generate(esm: Path, seed: int) -> bytes:
    count, points, edges = inn(esm)
    # Index the new points independently. No link can lead to the floor below.
    nodes = {point: i for i, point in enumerate(room(seed), count)}
    for x, y in nodes:
        neighbors = ((x + STEP, y), (x - STEP, y), (x, y + STEP), (x, y - STEP))
        links = [nodes[point] for point in neighbors if point in nodes]
        points.extend(POINT.pack(x, y, ORIGIN[2] + 24, len(links)))
        edges.extend(struct.pack(f"<{len(links)}H", *links))
    count += len(nodes)
    body = b"".join(
        [
            field(b"DATA", struct.pack("<H", count)),
            field(b"PGRP", points),
            field(b"PGAG", bytes((count + 7) // 8)),
            field(b"PGRR", edges),
        ]
    )
    return record(b"PGRD", FORM, body)
