"""Check the Win64 DLL exports and import ownership without executing it."""

import re
import subprocess
import sys

listing = subprocess.check_output(["objdump", "-p", sys.argv[1]], text=True)
for export in ("OBSEPlugin_Load", "OBSEPlugin_Version"):
    if not re.search(r"\b" + export + r"\s*$", listing, re.MULTILINE):
        raise SystemExit(f"missing export: {export}")
for dll in re.findall(r"DLL Name: (\S+)", listing):
    if dll.lower() not in ("kernel32.dll", "bcrypt.dll", "advapi32.dll", "user32.dll"):
        raise SystemExit(f"unexpected dependency: {dll}")

for timer in ("SetTimer", "KillTimer"):
    if not re.search(r"\b" + timer + r"\s*$", listing, re.MULTILINE):
        raise SystemExit(f"missing game-thread timer import: {timer}")
print("Win64 plugin exports and imports OK")
