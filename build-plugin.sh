#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
: "${OBSE64:?Set OBSE64 to the root of the official obse64 source tree}"
: "${XWIN:?Set XWIN to the x64 Windows SDK and MSVC sysroot}"
mkdir -p build
clang-cl --target=x86_64-pc-windows-msvc /winsysroot "$XWIN" -fms-compatibility-version=19.44 \
  /std:c++20 /EHsc /MT /O2 /W4 /WX /D_CRT_SECURE_NO_WARNINGS /DNOMINMAX \
  /I"$OBSE64/obse64" /c src/plugin.cpp src/quest_native.cpp src/storage.cpp src/game_trial.cpp src/vm.cpp src/chain_vm.cpp src/chain.cpp src/generator.cpp src/rooms.cpp src/suite.cpp /Fobuild/
lld-link "/winsysroot:$XWIN" /dll /out:build/OBScriptBridge.dll build/plugin.obj build/quest_native.obj build/storage.obj build/game_trial.obj build/vm.obj build/chain_vm.obj build/chain.obj build/generator.obj build/rooms.obj build/suite.obj bcrypt.lib kernel32.lib user32.lib
python3 tests/check_plugin.py build/OBScriptBridge.dll
