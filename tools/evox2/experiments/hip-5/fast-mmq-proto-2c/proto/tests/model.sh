#!/bin/bash
set -euxo pipefail
cd "$(dirname "$0")/.."
work=$(mktemp -d)
sed -n '/^__device__ inline int expert/,/^static hipStream_t/{ /^static hipStream_t/!p; }' pp-source/fast_mmq_proto.hip >"$work/extracted.inc"
g++ -std=c++20 -O1 -ffp-contract=off -DPP_A0_FAST_MMQ_PROTO=1 -Ipp-source -I"$work" -fsanitize=address,undefined -fno-sanitize-recover=all -no-pie -pthread tests/kernels.cpp pp-source/fixture.cpp -o "$work/model"
"$work/model"
