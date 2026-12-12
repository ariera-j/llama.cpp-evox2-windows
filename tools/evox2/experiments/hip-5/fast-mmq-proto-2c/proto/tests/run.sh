#!/bin/bash
set -euxo pipefail
cd "$(dirname "$0")/.."
repo=$(realpath "$1")
work=$(mktemp -d)
export PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$PWD:$repo/candidate-source/r1/pp-a0"
g++ --version
flags=(-std=c++17 -ffp-contract=off -O2 -Ipp-source)
for mode in original default 0 1; do
    src=pp-source
    defs=()
    case $mode in
      original) src=$repo/pp-source ;;
      0|1) defs=(-DPP_A0_FAST_MMQ_PROTO=$mode) ;;
    esac
    g++ "${flags[@]}" "${defs[@]}" "$src"/{fixture,report,main}.cpp -o "$work/$mode"
    "$work/$mode" codec >"$work/$mode.codec"
    cmp "$work/original.codec" "$work/$mode.codec"
    for op in plan fingerprints reference; do
      "$work/$mode" "$op" verify small-valid 2 32 2048 0 1 0 0 0 2147483648 2147483648 >"$work/$mode.$op"
      cmp "$work/original.$op" "$work/$mode.$op"
    done
    "$work/$mode" plan timing balanced-fixed 1024 512 2048 0 1 5 20 0 2147483648 2147483648 >"$work/$mode.plan2"
    cmp "$work/original.plan2" "$work/$mode.plan2"
    g++ -I"$src" "${flags[@]}" "${defs[@]}" "$src"/{fixture,report}.cpp tests/test_cpp_census.cpp -o "$work/census"
    (cd "$work"; ./census)
done
flags+=(-DPP_A0_FAST_MMQ_PROTO=1 -O1 -fsanitize=address,undefined -fno-sanitize-recover=all -fno-omit-frame-pointer -no-pie)
g++ "${flags[@]}" tests/offline.cpp pp-source/{fixture,report}.cpp -o "$work/cpu"
"$work/cpu" "$work/data"
python3 tests/audit.py "$work/data"
