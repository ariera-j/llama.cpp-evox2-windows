#!/bin/bash
set -eu
cd "$(dirname "$0")"
temp=$(mktemp -d)
for version in before after; do
    sed -n '/^__global__ void fast_mmq_quantize_q8_1(buffers b,/,/^}/p' "$version.cu" >"$temp/$version.inc"
done
p=../proto/pp-source
g++ -std=c++20 -O2 -fno-fast-math -ffp-contract=off -fsanitize=undefined,float-cast-overflow,address -fno-sanitize-recover=all -no-pie -DPP_A0_FAST_MMQ_PROTO=1 -I"$p" -I"$temp" tiny.cpp "$p/fixture.cpp" -o "$temp/check"
"$temp/check"
