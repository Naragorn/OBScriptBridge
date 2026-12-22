#!/usr/bin/env bash
# Local-only integration tests. All derived bytecode stays in a temporary directory.
set -euo pipefail
: "${1:?Pass the full path of a local MOO 5.0.7 ESP}"
if (( $# > 2 )); then
    echo "Usage: $0 MOO.esp [AltarESPMain.esp]" >&2
    exit 2
fi
esp=$(realpath -- "$1")
gate_inputs=("$esp")
if (( $# == 2 )); then
    altar=$(realpath -- "$2")
    gate_inputs+=("$altar")
fi
cd "$(dirname "$0")"
python3 -m unittest discover -s tools
PYTHONPATH=tools python3 tests/gate_fixture_test.py "${gate_inputs[@]}"
if (( $# == 2 )); then
    PYTHONPATH=tools python3 tests/encounter_fixture_test.py "$esp" "$altar"
fi
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
base=$work/base
expanded=$work/expanded
python3 tools/pilot_fixture.py --esp "$esp" --out "$base"
python3 tools/refute.py "$expanded" --emit-expanded
cp "$base/pair.bin" "$expanded/"
flags=(-std=c++20 -Wall -Wextra -Werror -Isrc -UNDEBUG)
if [[ ${SANITIZE:-0} == 1 ]]; then
    flags+=(-fsanitize=address,undefined -fno-sanitize-recover=all -fno-omit-frame-pointer)
fi
"${CXX:-clang++}" "${flags[@]}" tests/quest_native_test.cpp src/quest_native.cpp -o "$work/native"
"$work/native"
"${CXX:-clang++}" "${flags[@]}" tests/test_position.cpp -o "$work/position"
"$work/position"
for unit in activation_block search_native native_play native_remove key_name model_native world_plan world_native world_request gate_plan gate_place gate_native gate_state \
            encounter_place encounter_native encounter_trial; do
    "${CXX:-clang++}" "${flags[@]}" "tests/${unit}_test.cpp" -o "$work/$unit"
    "$work/$unit"
done
"${CXX:-clang++}" "${flags[@]}" tests/storage_test.cpp src/storage.cpp -o "$work/storage"
"$work/storage"
"${CXX:-clang++}" "${flags[@]}" tests/persistence_test.cpp -o "$work/persist"
"$work/persist"
"${CXX:-clang++}" "${flags[@]}" tests/state_test.cpp src/vm.cpp -o "$work/state"
"$work/state" "$base/pair.bin"
"${CXX:-clang++}" "${flags[@]}" tests/packed_test.cpp -o "$work/packed"
"$work/packed"
"${CXX:-clang++}" "${flags[@]}" tests/map_test.cpp -o "$work/map"
"$work/map"
python3 tools/chain_fixture.py --esp "$esp" --out "$expanded"
python3 tools/generator_fixture.py --esp "$esp" --out "$expanded"
python3 tools/rooms_fixture.py --esp "$esp" --out "$expanded"
"${CXX:-clang++}" "${flags[@]}" tests/numeric_test.cpp -o "$work/numeric"
"$work/numeric"
objects=()
for file in chain_vm chain generator rooms vm; do
    "${CXX:-clang++}" "${flags[@]}" -c "src/$file.cpp" -o "$work/$file.o"
    objects+=("$work/$file.o")
done
"${CXX:-clang++}" "${flags[@]}" tests/ref_test.cpp "${objects[@]}" -o "$work/ref"
"$work/ref"
"${CXX:-clang++}" "${flags[@]}" tests/object_test.cpp "${objects[@]}" -o "$work/object"
"$work/object"
"${CXX:-clang++}" "${flags[@]}" tests/rooms_test.cpp "${objects[@]}" -o "$work/rooms"
"$work/rooms" "$expanded"
"${CXX:-clang++}" "${flags[@]}" tests/world_generation_test.cpp "${objects[@]}" -o "$work/world-generation"
"$work/world-generation" "$expanded"
"${CXX:-clang++}" "${flags[@]}" tests/generator_test.cpp "${objects[@]}" -o "$work/generator"
"$work/generator" "$expanded"
"${CXX:-clang++}" "${flags[@]}" tests/chain_test.cpp "${objects[@]}" -o "$work/chain"
"$work/chain" "$expanded"
"${CXX:-clang++}" "${flags[@]}" tests/chain_walks.cpp "${objects[@]}" -o "$work/walks"
python3 tests/chain_walks.py "$work/walks" "$expanded"
"${CXX:-clang++}" "${flags[@]}" tests/arrays_test.cpp -o "$work/arrays"
"$work/arrays"
"${CXX:-clang++}" "${flags[@]}" tests/vm_test.cpp src/vm.cpp -o "$work/unit"
"$work/unit" "$base/pair.bin"
"${CXX:-clang++}" "${flags[@]}" tests/host.cpp src/suite.cpp "${objects[@]}" -lcrypto -o "$work/host"
python3 tools/ref_fixture.py --esp "$esp" --out "$expanded"
python3 tools/model_fixture.py --esp "$esp" --out "$expanded"
python3 tools/inventory_fixture.py --esp "$esp" --out "$expanded"
python3 tools/verify_search.py "$expanded" --esp "$esp"
python3 tools/verify_activate.py "$expanded" --esp "$esp"
for unit in search_vm search_probe; do
    "${CXX:-clang++}" "${flags[@]}" "tests/${unit}_test.cpp" "${objects[@]}" -o "$work/$unit"
    "$work/$unit" "$expanded/search.bin"
done
"${CXX:-clang++}" "${flags[@]}" tests/inventory_test.cpp "${objects[@]}" -o "$work/inventory"
"$work/inventory" "$expanded/inventory.bin"
"${CXX:-clang++}" "${flags[@]}" tests/event_test.cpp "${objects[@]}" -o "$work/event"
"$work/event" "$expanded/activate.bin"
"${CXX:-clang++}" "${flags[@]}" tests/activate_probe_test.cpp "${objects[@]}" -o "$work/activate_probe"
"$work/activate_probe" "$expanded/activate.bin" "$expanded/inventory.bin"
for unit in effects effect_probe play_probe; do
    "${CXX:-clang++}" "${flags[@]}" "tests/${unit}_test.cpp" "${objects[@]}" -o "$work/$unit"
    "$work/$unit" "$expanded/inventory.bin"
done
if (( $# == 2 )); then
    python3 tools/player_overlay.py --esp "$esp" --altar "$altar" --out "$work/player-overlay"
    echo "0da4370685291483122c4a1fe3806a6f2e051f3f110e81373e01656d61c61819  $work/player-overlay/OBScriptBridge.esp" | sha256sum --check
    python3 tools/player_overlay.py --esp "$esp" --altar "$altar" --out "$work/search-overlay" --order forward
    echo "743f40778219e055c87866bdc11b67c1f60638aafbd4776e05f31f8f8dbf3817  $work/search-overlay/OBScriptBridge.esp" | sha256sum --check
    python3 tools/player_overlay.py --esp "$esp" --altar "$altar" --out "$work/reverse-overlay" --order reverse
    echo "225e405a17e75e6436fa84b5d5f8369ae210bb6fd568700b5063b157b03df359  $work/reverse-overlay/OBScriptBridge.esp" | sha256sum --check
    python3 tools/player_overlay.py --esp "$esp" --altar "$altar" --out "$work/activate-overlay" --order reverse --keyhole gold
    echo "ea48ed59e76679ad684427ec34e8c79edcbf2645dc840eeae901e4fc8389ea5b  $work/activate-overlay/OBScriptBridge.esp" | sha256sum --check
    while read -r kind digest; do
        python3 tools/player_overlay.py --esp "$esp" --altar "$altar" --out "$work/lock-$kind" --lock "$kind"
        echo "$digest  $work/lock-$kind/OBScriptBridge.esp" | sha256sum --check
    done <<'LOCKS'
gold 44ddbeb142539810dd59846c54eca7249d2319f405dca7cd740eaf400ef5a08a
silver 840782ecbfb744063bf3bf5d356ece37569a33f6dbcc4165af4d65971d4d8efc
iron 6d7ca1c7b98c2db83db75768b9e7b1cd361fd942a8c95b512a77492665e4845c
bronze 09a4d2f841e8e507eb706fdc59573fe69282291f4c0ce53d4e5f928c8206e31b
LOCKS
    # The plugin derives the kind from the position in this list.
    known=$(sed -n '/^Lock overlayLock/,/^}/p' src/game_trial.cpp | grep -oE '[0-9a-f]{64}' | paste -sd' ')
    built=$(cd "$work" && sha256sum lock-{gold,silver,iron,bronze}/OBScriptBridge.esp | cut -d' ' -f1 | paste -sd' ')
    [[ $known == "$built" ]]
    python3 tools/inventory_overlay.py --esp "$esp" --altar "$altar" --out "$work/inventory-overlay"
    echo "61b64a6f3b198f2cc173199f29e40587e5af66fbe592df40219e625b6792a26a  $work/inventory-overlay/OBScriptBridge.esp" | sha256sum --check
    python3 tools/model_overlay.py --esp "$esp" --altar "$altar" --out "$work/model-overlay"
    echo "923f8dea8c5ef4723645b2dc1929ed5b5aa4f789131a64948bfa45ee38edc606  $work/model-overlay/OBScriptBridge.esp" | sha256sum --check
fi
for variant in base expanded; do
    root=$work/$variant
    nonce=$(openssl rand -hex 16)
    printf '%s\n' "$nonce" > "$root/nonce.txt"
    "$work/host" "$root"
    python3 tools/refute.py "$root" --host "--$variant" --nonce "$nonce"
    grep -Fxq 'restored 0 0' "$root/quest.txt"
    grep -Fxq 'PASS 12' "$root/quest.txt"
    if [[ $variant == expanded ]]; then
        python3 tools/verify_activate.py "$root" --nonce "$nonce" --host
        grep -Fxq 'expanded 4935 11395 3840' "$root/quest.txt"
        python3 tools/verify_rooms.py "$root" --nonce "$nonce" --host
        grep -Fxq 'PASS 20' "$root/generator.txt"
    else
        test ! -e "$root/chain.txt"
    fi
    if "$work/host" "$root" 2>/dev/null; then
        echo 'Accepted stale output' >&2
        exit 1
    fi
done
for name in ref-corrupt ref-stale model-corrupt model-stale model-missing-refs \
            inventory-corrupt inventory-stale inventory-missing-model effects-stale play-stale \
            activate-stale activate-corrupt activate-missing; do
    root="$work/$name"
    mkdir "$root"
    cp "$expanded/"{pair.bin,cases.bin,nonce.txt} "$root/"
    probe=refs
    if [[ $name == effects-stale || $name == play-stale ]]; then
        probe=${name%-stale}
        cp "$expanded/"{inventory,model}.bin "$root/"
    elif [[ $name == activate-* ]]; then
        probe=activate
        cp "$expanded/"{inventory,model,search}.bin "$root/"
        if [[ $name != activate-missing ]]; then
            cp "$expanded/activate.bin" "$root/"
        fi
    elif [[ $name == inventory-* ]]; then
        probe=inventory
        cp "$expanded/inventory.bin" "$root/"
        if [[ $name != inventory-missing-model ]]; then
            cp "$expanded/model.bin" "$root/"
        fi
    elif [[ $name == model-* ]]; then
        probe=model
        cp "$expanded/model.bin" "$root/"
    fi
    if [[ $name != model-missing-refs ]]; then
        cp "$expanded/refs.bin" "$root/"
    fi
    if [[ $name == *-stale ]]; then
        echo old > "$root/$probe.txt"
    elif [[ $name == *-corrupt ]]; then
        printf '?' | dd of="$root/$probe.bin" conv=notrunc status=none
    fi
    if "$work/host" "$root" 2>/dev/null; then
        echo "Accepted $name probe"
        exit 1
    fi
    if [[ $name == *-stale ]]; then
        grep -Fxq old "$root/$probe.txt"
    else
        test ! -f "$root/$probe.txt"
    fi
done
mkdir "$work/invalid"
cp "$base/"{pair.bin,cases.bin,nonce.txt} "$work/invalid/"
printf '?' | dd of="$work/invalid/pair.bin" conv=notrunc status=none
if "$work/host" "$work/invalid" 2>/dev/null; then
    echo 'Accepted modified bytecode' >&2
    exit 1
fi
for name in chain tunnel events; do
    root="$work/bad-$name"
    mkdir "$root"
    cp "$expanded/"{pair.bin,cases.bin,nonce.txt,chain.bin,tunnel.bin,events.bin} "$root/"
    printf '?' | dd of="$root/$name.bin" conv=notrunc status=none
    if "$work/host" "$root" 2>/dev/null || test -e "$root/chain.txt"; then
        echo "Accepted modified $name" >&2
        exit 1
    fi
done
for name in corrupt incomplete stale; do
    root="$work/generator-$name"
    mkdir "$root"
    cp "$expanded/"{pair.bin,cases.bin,nonce.txt,generator.bin} "$root/"
    if [[ $name != incomplete ]]; then
        cp "$expanded/"{chain.bin,tunnel.bin,events.bin} "$root/"
    fi
    if [[ $name == corrupt ]]; then
        printf '?' | dd of="$root/generator.bin" conv=notrunc status=none
    elif [[ $name == stale ]]; then
        echo 'old' > "$root/generator.txt"
    fi
    if "$work/host" "$root" 2>/dev/null; then
        echo "Accepted $name generator probe" >&2
        exit 1
    fi
    if [[ $name == stale ]]; then
        grep -Fxq 'old' "$root/generator.txt"
    else
        test ! -f "$root/generator.txt"
    fi
done
for name in corrupt incomplete stale previous; do
    root="$work/rooms-$name"
    mkdir "$root"
    cp "$expanded/"{pair.bin,cases.bin,nonce.txt,chain.bin,tunnel.bin,events.bin} "$root/"
    if [[ $name != incomplete ]]; then
        cp "$expanded/generator.bin" "$root/"
    fi
    if [[ $name == previous ]]; then
        "$work/host" "$root"
        python3 tools/verify_generator.py "$root" --host --nonce "$(cat "$root/nonce.txt")"
        test ! -f "$root/rooms.txt"
        continue
    fi
    cp "$expanded/rooms.bin" "$root/"
    if [[ $name == corrupt ]]; then
        printf '?' | dd of="$root/rooms.bin" conv=notrunc status=none
    elif [[ $name == stale ]]; then
        echo 'old' > "$root/rooms.txt"
    fi
    if "$work/host" "$root" 2>/dev/null; then
        echo "Accepted $name room probe" >&2
        exit 1
    fi
    if [[ $name == stale ]]; then
        grep -Fxq 'old' "$root/rooms.txt"
    else
        test ! -f "$root/rooms.txt"
    fi
done
./audit-moo.sh --esp "$esp" --out "$work/audit"
python3 - "$work/audit/compatibility.json" <<'PYTHON'
import json
import sys

# A host-only audit never credits the game.
with open(sys.argv[1], encoding="ascii") as source:
    summary = json.load(source)["summary"]
live = {k: v for k, v in summary.items() if k.startswith(("remastered_", "classic_"))}
nonces = {k: v for k, v in summary.items() if k.endswith(("_nonce", "_nonces"))}
if len(live) < 8 or len(nonces) != 8 or any(live.values()) or any(nonces.values()):
    raise SystemExit("Host audit claims game evidence")
PYTHON
echo 'Host checks passed'
