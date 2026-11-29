# HIP-3A FP3 GET_ROWS validation fixtures

Source base: `04962bb45a0a933245404ae76311e7e4ee11e67d`. The experiment tests Windows HIP/gfx1151 on a single ROCm0 device. The harness uses `evox2_hip3a_case` from the existing `GGML_HIP_ROCMFP4_TEST` build option. It has its own catalog and export. The HIP-2 case drivers and exports are unchanged.

## Case catalog

| Case | Route | Expected evidence |
|---|---|---|
| `3` | Direct ROCm0 | K32, R4, all codes, index [3,0,3], one FP3 GET_ROWS launch |
| `3-X` | Direct ROCm0 | K32, R128, all 256 scale bytes x 8 codes and signed zero in one launch. Invalid scales are synthetic decoder inputs. The GGUF validator rejects 127 through 255. |
| `4` | Direct ROCm0 | K160, R3, 73-byte pitch, weight view offset 73, index [0,2,2], one launch |
| `4-V` | Direct ROCm0 | Case 4 with an I32 view at byte 12 of a 9-element parent, one launch |
| `S-FP3-ID-CPU` | Scheduler | Case 4-V, CPU index view copied to ROCm0, one launch |
| `S-FP3-ID-PIN` | Scheduler | Case 4-V, ROCm_Host index view copied to ROCm0, one launch |
| `N-FP3-META` | Metadata probes | Reject malformed widths, dimensions, types, strides, offsets and overflow in both predicate modes. Zero compute and launches. |
| `N-FP3-BUF` | Allocation and placement probes | Reject CPU/pinned weights and their views, mock foreign/split buffer types, wrong device ordinal, misaligned/overrun allocations. Same-device dummy succeeds as a candidate and fails for execution. Zero compute and launches. |
| `S-FP3-PIN-REJECT` | Scheduler allocation | Pinned output rejected by the HIP op and HIP buft predicates. CPU allocation only. Zero compute and launches. |

The six numerical cases share a verifier that compares all bytes to the existing CPU codec. It checks the sign bit of zero and rejects non-finite data. The C++ harness checks the payload and front/back canaries of the weight root and the original index storage, plus output canaries. The padding and ignored heads contain poison values. The scheduler cases check the actual ROCm0 copy's shape, strides and bytes before and after dispatch. Its allocation is owned by the scheduler. The explicit canaries for those cases surround the original index storage. Only the expected `GET_ROWS` and zero to two metadata views are present in the graph. Real peer and split allocation cannot be exercised on the ROCm0-only fixture. The foreign buffer probes use synthetic buffer identities.

K32 and K160 use one grid block in y. Thread `t` starts at `2*t` and writes columns `2*t` and `2*t+1` under QR=1. The next loop iteration adds 256, exceeding both supported widths. For K288, thread 0 on iteration 2 and thread 128 on iteration 1 would both write 256 and 257. The FP3 width allowlist rejects K288 at selection and at launch.

Byte decoding follows the fork's `rocmfpx_dequantize_row_fp3`. The FP3 decoder and bounded reader in [ROCmFPX donor 120141f1](https://github.com/ROCmFPX/ROCmFPX/tree/120141f1f9da0a82bb109135c82cd173107fac25) were consulted. The GPU implementation takes the 24-bit group layout from the fork's CPU codec. Existing license and attribution files and source notices are preserved. The donor credits The ggml authors and Carlo Pasquale (Charlie12345) and contributors under MIT.

## Reference and logs

`python fixtures.py enumerate` emits the nine case records without loading a DLL. `python fixtures.py reference --codec PATH` uses the specified CPU codec library and emits six `REFERENCE <ID> SHA256 <digest>` lines. The controller can link just the existing C codec in a temporary directory.

```sh
cc -shared -fPIC -fno-fast-math -O2 -Iggml/include ggml/rocmfpx/rocmfpx.c -lm -o /tmp/libhip3a-cpu-codec.so
python3 tools/evox2/hip3a/fixtures.py reference --codec /tmp/libhip3a-cpu-codec.so
```

| Case | CPU reference SHA-256 of little-endian F32 output bytes |
|---|---|
| `3` | `0693cf78b3b6fa966ecad22937900dbd21e390c00acba198f35d80cb9ebdc24a` |
| `3-X` | `07fcc077e308a91928559cd1d834a26ec0d4de4053d0cb4db85cb2c1a8d86f26` |
| `4`, `4-V`, `S-FP3-ID-CPU`, `S-FP3-ID-PIN` | `6e5a0a0fae91e6bcfe5744e327ecd6149b30aacb64a59132541e29a1b1f307df` |

The future Windows child invocation is `fixtures.py gpu --case <exact-ID> --dll <absolute-test-ggml-hip.dll>`. The numerical path loads the sibling `ggml-base.dll` for the CPU reference. A scheduler case also loads the sibling `ggml.dll` and `ggml-cpu.dll`. The case emits a single success line on stdout following its checks.

- Numerical stdout: `PASS <ID> reference SHA256 <digest>`
- Numerical stderr: `FP3_ROUTE <ID> backend=ROCm0 weight=ROCm0 index=<origin>->ROCm0 dst=ROCm0 split_copy=<0|1> weight_offset=<bytes> index_offset=<bytes> index_span=<bytes> compute=1 ops=1 kernels=1`. For direct cases origin is ROCm0 and split_copy=0. The scheduler routes use CPU or ROCm_Host and split_copy=1.
- Negative stdout: `PASS <ID> allocation-only`
- Negative stderr: `FP3_REJECT <ID> kind=<metadata|buffers> probe=ROCm0 hip_op=0 compute=0 ops=0 kernels=0` or `FP3_REJECT S-FP3-PIN-REJECT kind=scheduler backend=CPU dst=ROCm_Host hip_buft=0 hip_op=0 cpu_buft=1 cpu_op=1 alloc=1 compute=0 ops=0 kernels=0`. The counters report FP3 dispatch and launch calls. Buffer allocation, initialization and copies can use HIP APIs.

## HIP-3D supervisor handoff

Derive a new tool and mock tests from the HIP-2E-4 **unpinned** runner on the documented main SHA. Pin the new experiment commit, worktree and build output. Pin the manifests, fixture files, test DLL, CPU codec DLL, other runtime binaries and environment checks before enabling transport. Use the controller's existing strict SSH authentication and host key settings. Replace the machine-specific identity-file setting in the derivative without moving credentials. Bind the three log schemas and per-case numeric hashes above to the exact ordered catalog. Nine cases require 36 original per-case logs. Treat negative placement hits as allocation-only evidence. Add mocks for malformed/duplicate route markers, route/offset/span mismatch, negative compute/launch activity, wrong hashes, missing logs and mid-suite stop.

Keep one worker and one process per exact case on ROCm0, with a 60-second case deadline. Retain pre-audit and case-between recovery checks, PID/StartTime identity, original log SHA-256 verification and incremental summaries. Require at least 16 GiB of physical memory available before and after cases, recovery within 4 GiB for Commit and WDDM Dedicated, and zero new critical events or remaining child processes. Stop immediately on anomalies and keep automatic retries and reconnect disabled.

HIP-3A has controller-only reference checks. Windows HIP compilation, GPU cases, ordinary DLL export absence, real PLE placement and regression testing remain separate verification gates.
