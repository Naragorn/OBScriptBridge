#!/usr/bin/env bash
# Build the test-only observer in a private directory. No installed game is changed.
set -euo pipefail
root=$(cd "$(dirname "$0")" && pwd)
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
(
  cd "$root"
  flags=(-std=c++20 -Wall -Wextra -Werror -DOBSB_AUDIT -Isrc -Itests)
  if [[ ${SANITIZE:-0} == 1 ]]; then
    flags+=(-fsanitize=address,undefined -fno-sanitize-recover=all -fno-omit-frame-pointer)
  fi
  "${CXX:-clang++}" "${flags[@]}" \
    tests/audit.cpp src/{chain_vm,chain,generator,rooms,vm,suite}.cpp -lcrypto -o "$work/audit"
)
python3 "$root/tools/audit_moo.py" --host "$work/audit" "$@"
