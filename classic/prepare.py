"""Generate a private lookup guard for one locally verified classic executable."""

import argparse
import hashlib
from pathlib import Path

EXE_SHA256 = "cc1cf6238ce86d255a9e9830a62e0fccd1030f5212b44fa05db27a4de19b8b11"
# PE .text virtual address 0x401000, raw offset 0x400. LookupFormByID 0x46B250.
OFFSET = 0x400 + 0x46B250 - 0x401000
LENGTH = 15


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("executable", type=Path)
    args = parser.parse_args()
    try:
        data = args.executable.read_bytes()
        if hashlib.sha256(data).hexdigest() != EXE_SHA256:
            parser.error("Expected the tested classic Oblivion.exe build")
        with Path("lookup.inc").open("x", encoding="ascii") as output:
            output.write(",".join(map(str, data[OFFSET : OFFSET + LENGTH])))
    except OSError as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
