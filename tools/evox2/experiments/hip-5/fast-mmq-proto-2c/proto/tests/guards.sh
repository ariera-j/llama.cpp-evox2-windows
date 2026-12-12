#!/bin/bash
set -euxo pipefail
cd "$(dirname "$0")/.."
work=$(mktemp -d)
# Only check conditional inclusion, no claim about Windows symbols.
touch "$work"/{windows.h,bcrypt.h,psapi.h,ggml-alloc.h,ggml-backend.h}
for v in default 0 1; do
    flags=()
    if [[ $v != default ]]; then flags+=("-DPP_A0_FAST_MMQ_PROTO=$v"); fi
    g++ -I"$work" -std=c++17 -E -P -D_WIN32 -DPP_A0_WINDOWS_GPU "${flags[@]}" pp-source/gpu.cpp >"$work/$v"
done
cmp "$work/default" "$work/0"
grep 'ggml_backend_graph_compute(' "$work/0"
if grep fast_mmq "$work/0"; then exit 1; fi
if grep 'ggml_backend_graph_compute(' "$work/1"; then exit 1; fi
grep 'fast_mmq_run(ws' "$work/1"
