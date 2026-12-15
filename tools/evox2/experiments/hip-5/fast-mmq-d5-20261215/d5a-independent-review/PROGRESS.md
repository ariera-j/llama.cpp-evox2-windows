# D5A PROGRESS

- Updated: 2026-12-15T19:46+09:00
- Model: Gemini 4 Neon (Medium reasoning), Antigravity (handover from Claude Opus 5.5 Medium at 19:34 JST)
- Workdir: /home/antigravity/workspaces/evox2-controller/hip-5c-2c-d5a-20261215
- Fixed refs:
  - origin/main (checked 19:22 JST): c45b12794df858952f1a9aa2427ce265782b76b1 (no operator additions; matches rules-main)
  - exp: c161aacf586d6c122795d955f48e7211e15bff12 (tree 971522d7522d5081dec6ebbcffef4599229b95a6)
  - candidate: 119aeaaab1ad07490f0c1d499a34c42d2ef0bbed (tree 00559ec70549ddef2bd6e30b839a05f5fc676dee)
  - product: a650d641ee99198543697e1e3913c593059721f7 (tree f4128aceb1c21881f8cb2ad1db07de11fad789c1)
- Current checkpoint: CP6 DONE

| Item | Status | Owner / Note |
|---|---|---|
| CP0 fixed refs / docs / handover verify | DONE | Opus fetched commits & extracted src; Neon independently verified trees/hashes, read cumulative/D2/D3/D4/C1/ISA docs, imported D2F & C2 archives |
| CP1 Review A (Math & Quantization) | DONE | Opus drafted notes/review-a-facts.md; Neon independently verified LUT/UE4M3/perm/2^23 mantissas/error decomposition via C++; found F-A01 (tiny finite amax trap) |
| CP2 Review B (GPU Implementation) | DONE | Neon audited all 336 lines of rocmfp4-fast-mmq.cu, mma.cuh WMMA layout, ggml-cuda.cu dispatch/pool, CMakeLists.txt; no logic/race/layout bugs found besides F-A01/F-B01 |
| CP3 Review C (F1 Verification Sufficiency) | DONE | Neon audited fixture.cpp, model.cpp, D2F stdout; discovered bit-exact 26.2M output hash match (d5ce68deba999aa0) between real GPU and independent CPU scalar model; logged F-C01..F-C03 |
| CP4 Review D (MH-Hard & PPL Quality) | DONE | Neon analyzed all 4 regressions + 5 improvements symmetrically: 9/9 are real distractor-SRC confusions (0 format/hallucination); D4A02 48-chunk delta-NLL mean +0.001162, std 0.005734 (29 worse / 19 better) |
| CP5 Review E (Improvement Candidates) | DONE | Neon evaluated 5 candidates vs gfx1151 VGPR 256/LDS 24KB constraints; recommended F-A01 fix only, no kernel redesign |
| CP6 Final Verdicts & Deliverables | DONE | REPORT.md, NUMERICAL-REVIEW.md, QUALITY-ANALYSIS.md, NEXT-VALIDATION.md, FINDINGS.tsv, SOURCE-MANIFEST.tsv, MANIFEST.json, SHA256SUMS, ZIP generated |

## Final verdicts (summary)
- A (Math): PASS (with minor fix F-A01)
- B (GPU impl): PASS (with minor fix F-A01)
- C (F1 sufficiency): HOLD / PARTIAL
- D (MH-Hard explainability): PASS (with residual uncertainty; logit-margin check recommended)
- E (Additional accuracy work): HOLD (fix F-A01 only; no kernel redesign)
- F (Proceed to MTP ON): PASS
- G (Proceed to default-OFF opt-in candidate build/regression): PASS (keep formal adoption HOLD)

## Findings
- F-A01 (MEDIUM): 0 < amax <= 3.732194564e-37 triggers inv=+Inf -> __trap() in fast_mmq_quantize_q8_1
- F-A02 (INFO): d=1/(127/a) vs a/127 max 1 ULP (~3.5e-8 rel RMS, negligible)
- F-B01 (LOW): quantize __trap() does not poison output y prior to trap
- F-C01 (LOW): Stage 1 quant32 shares formula with GPU kernel
- F-C02 (INFO): F1 direct check is 1066/26.2M (0.0041%), corroborated by bit-exact full-tensor CPU/GPU hash d5ce68deba999aa0
- F-C03 (MEDIUM): F1 uses uniform activations & single case (sentinel=0, pitch=2048B, T=1024)
- F-D01 (INFO): All 9 MH-Hard flips are symmetric distractor-SRC confusions consistent with D4A02 per-chunk delta-NLL

## Next
- Stop after publishing final review ZIP to /srv/evox2-handover/HIP-5C-2C-D5A-INDEPENDENT-REVIEW-20261215.zip (0640, evox2-handover). No additional implementation or GPU runs.
