# D5A RESUME (Finalized at CP6)

- **Task**: HIP-5C-2C-D5A independent review of FAST MMQ (ROCmFP4 FAST PLE16, Q8_1 activations) numeric accuracy and implementation quality.
- **Constraints obeyed**: Static review + local CPU numeric verification only. NO SSH, NO GPU, NO Windows build, NO source changes, NO GitHub push. Fixed refs (`main`, `exp`, `cand`, `prod`) unmodified. Formal adoption `HOLD` maintained; `MH reproducible regressions = 0` gate untouched.
- **Workdir**: `/home/antigravity/workspaces/evox2-controller/hip-5c-2c-d5a-20261215`
- **Agent handover record**:
  - Opus 5.5 (Medium): 19:19–19:33 JST (CP0 partial, fetched fixed 3 commits to `scratch/fetch.git`, extracted `src/{exp,cand,prod}`, drafted `notes/review-a-facts.md`, hit 5h quota).
  - Gemini 4 Neon (Medium): 19:34–19:48 JST (independently re-verified all Opus artifacts/trees/hashes, completed CP0–CP6, wrote all final deliverables & ZIP).
- **Last completed checkpoint**: **CP6 DONE** (review complete; no pending items).

## Audited Files & Key Line Numbers
- `src/exp/ggml/src/ggml-cuda/rocmfp4-fast-mmq.cu` (L1–336, blob `dc0c9479`, identical in `cand`):
  - `layout::init` (L39–47), `reject` (L60–86), `fast_mmq_group_ids_tiled` (L92–130), `fast_mmq_zero_sentinels` (L134–139), `fast_mmq_quantize_q8_1` (L142–169, **F-A01 at L163–164**), `lookup4`/`load_tiles_rocmfp4_fast` (L195–219), `fast_mmq_gemm_wmma` (L230–274), `ggml_hip_rocmfp4_fast_pp_try_mmq` (L282–335).
- `src/exp/ggml/src/ggml-cuda/ggml-cuda.cu` (L701 pool align, L1921–2075 cublas impl, L2561–2696 rocmfp4_fast_supported, L2818–3029 mul_mat_id, L3200–3208 compute_forward).
- `src/exp/ggml/src/ggml-cuda/mma.cuh` (L91–96, L204–211, L1476–1482 RDNA3 wave32 WMMA).
- `src/exp/ggml/src/ggml-cuda/dequantize.cuh` (L16–30), `src/exp/ggml/src/ggml-hip/CMakeLists.txt` (L152–156).
- `rules-main/tools/evox2/experiments/hip-5/fast-mmq-proto-2c/proto/pp-source/fixture.cpp` (L255–396, L476–588).
- `evidence/c2/tests/model.cpp` (L165–245), `evidence/c2/offline.log` (L50), `evidence/d2f/raw-run/f1-d2f-20261213-01/worker.stdout` (L8).

## Executed Local Verification Commands & Outputs
1. `g++ -O2 -fno-fast-math -ffp-contract=off -std=c++20 scratch/verify_review_a.cpp -o scratch/verify_review_a && ./scratch/verify_review_a`
   - UE4M3 bit mismatches: `0/256`; `lookup4` perm mismatches: `0/1024`; 2^23 mantissas `roundf>127`: `0`; `d=1/(127/a)` max ULP diff vs `a/127`: `1` (29.04%); `__trap()` max trapping `a`: `3.732194564e-37` (`0x02fe0000`, `31.75 * FLT_MIN`); error decomposition across 5 distributions (Q8_1 > 99.997% of error).
2. `python3 scratch/analyze_review_d_detail.py`, `scratch/analyze_review_d_hops.py`, `scratch/analyze_review_d_src.py`
   - Confirmed 9/9 MH-Hard flips (4 regressions, 5 improvements) are symmetric distractor-SRC confusions with 0 format/hallucination defects.
3. Inline Python on `_work/d4-collected/ppl-D4A02/{3,4,5,6}/stdout.log`
   - Confirmed 48-chunk `delta_NLL` (ON-OFF): mean `+0.001162`, std `0.005734`, 29 worse / 19 better, exact repeat match.

## Unresolved Hypotheses (for future GPU phase, NOT executed in D5A)
- Layer-wise and token-position-wise logit margins for the 9 flipped MH-Hard questions (see `NEXT-VALIDATION.md` Priority 1).

## Deliverables Created
`REPORT.md`, `NUMERICAL-REVIEW.md`, `QUALITY-ANALYSIS.md`, `NEXT-VALIDATION.md`, `FINDINGS.tsv`, `SOURCE-MANIFEST.tsv`, `PROGRESS.md`, `RESUME.md`, `MANIFEST.json`, `SHA256SUMS`, and `/srv/evox2-handover/HIP-5C-2C-D5A-INDEPENDENT-REVIEW-20261215.zip`.
