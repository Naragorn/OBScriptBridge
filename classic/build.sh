#!/usr/bin/env bash
# Build the one-shot private x86 reference probe outside the repository.
set -euo pipefail
umask 077
here=$(cd -- "$(dirname -- "$0")" && pwd)
bridge=${BRIDGE:-$(dirname -- "$here")}
game=${CLASSIC_GAME:?"Set CLASSIC_GAME to the classic Oblivion game directory"}
sdk=${XWIN_X86:-"$HOME/tools/xwin"}
out=${CLASSIC_WORK:?"Set CLASSIC_WORK to an empty private output directory"}
esp=${MOO_ESP:-"$game/Data/Maskar's Oblivion Overhaul.esp"}
bridge=$(realpath "$bridge")
game=$(realpath "$game")
esp=$(realpath "$esp")
sdk=$(realpath "$sdk")
out=$(realpath -m "$out")
case "$out/" in
    "$bridge/"*|"$here/"*|"$game/"*)
        echo "Pick a private directory outside the repository and game" >&2
        exit 1
        ;;
esac
mkdir -p "$out"
if [[ -n $(ls -A "$out") ]]; then
    echo "Use a fresh private output directory" >&2
    exit 1
fi
cd "$out"
python3 -B "$here/prepare.py" "$game/Oblivion.exe"
python3 -B "$bridge/tools/pilot_fixture.py" --esp "$esp" --out input
cp input/pair.bin .
python3 -B "$bridge/tools/refute.py" expanded --emit-expanded
cp expanded/cases.bin expanded.bin
sha256sum --check "$here/pin.sha256"
clang++ -std=c++20 -Wall -Wextra -Werror -fsanitize=undefined "$here/test.cpp" -o test
./test
clang++ -std=c++20 -Wall -Wextra -Werror -fsanitize=undefined "$here/test_live.cpp" -o test-live
./test-live
clang-cl --target=i686-pc-windows-msvc /winsysroot "$sdk" -fms-compatibility-version=19.44 \
    /std:c++20 /EHsc /MT /O2 /W4 /WX /DNOMINMAX /I"$PWD" /c "$here/classic.cpp"
lld-link "/winsysroot:$sdk" /machine:x86 /dll /out:MooClassic.dll classic.obj kernel32.lib
objdump -p MooClassic.dll | grep -E 'OBSEPlugin_|DLL Name:'
sha256sum MooClassic.dll
