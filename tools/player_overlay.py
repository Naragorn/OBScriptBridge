"""Generate the private player inventory probe for an isolated gate test.

The original keyhole opener compares the supplied key to an iron key SCRO.
Keep the existing gate scripts, stock activators and gold/silver keys intact.
"""

import argparse
import hashlib
from pathlib import Path

import gate_fixture as gates
import model_overlay
import pilot_fixture as pilot
import quest_fixture
from quest_fixture import field, record


def keyhole(buttons, path):
    """Give the stock wall switch the model name of an original MOO keyhole.

    The base FormID keeps its registered Unreal actor. Only the TES4 string
    read by CompareModelPath changes.
    """
    head = pilot.RECORD.unpack_from(buttons[1])
    fields = list(pilot.fields(buttons[1][pilot.RECORD.size :]))
    if head[0] != b"ACTI" or head[3] != gates.MODELS[1][2]:
        raise ValueError("Expected the stock wall switch")
    pilot.single(fields, b"MODL")
    body = b"".join(
        field(tag, path + b"\0" if tag == b"MODL" else value) for tag, value in fields
    )
    return [buttons[0], record(b"ACTI", head[3], body)]


def generate(altar, esp, material=None):
    data = esp.read_bytes()
    if hashlib.sha256(data).hexdigest() != pilot.ESP_SHA256:
        raise ValueError("Expected the pinned MOO 5.0.7 ESP")
    esm = altar.with_name("Oblivion.esm")
    paths, keys = model_overlay.source_records(data, gates.template(esm, 2))
    iron = keys[model_overlay.COLORS.index("iron")]
    buttons = gates.activators(esm, altar)
    if material:
        buttons = keyhole(buttons, paths[model_overlay.COLORS.index(material)])
    return gates.assemble(
        altar,
        gates.scripts(esp, gates.read_moo(esp), esm),
        buttons,
        [*gates.keys(esm, esp), iron],
    )


def ordered(payload, order):
    # Keep every placed reference and ID intact. Exercise a nonmatching
    # activator before the keyed gate in either loader insertion order.
    records = [gates.parked(i, base) for i, base in enumerate(gates.BASES[:4])]
    block = b"".join(records)
    if payload.count(block) != 1:
        raise ValueError("Unexpected parked reference layout")
    indices = (1, 0, 2, 3) if order == "forward" else (3, 2, 0, 1)
    return payload.replace(block, b"".join(records[i] for i in indices))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("altar", "esp", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--order", choices=("forward", "reverse"))
    parser.add_argument("--keyhole", choices=("gold",))
    args = parser.parse_args()
    try:
        payload = generate(args.altar, args.esp, args.keyhole)
        if args.order:
            payload = ordered(payload, args.order)
        path = quest_fixture.write_private(args.out, payload)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(path.name, len(payload), hashlib.sha256(payload).hexdigest())


if __name__ == "__main__":
    main()
