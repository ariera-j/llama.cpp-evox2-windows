# HIP-5C-2C-A 独立レビュー完了 → HIP-5C-2C-B 引き継ぎ文書（HANDOVER）

本書は、`HIP-5C-2C-A` 設計に対する独立レビュー結果を統合し、次工程（`HIP-5C-2C-B`：Codex による FAST MMQ 限定試作実装・検証）へ最小手戻りで着手するための確定条件・修正事項・ゲート手順をまとめる。

---

## 1. 判定と固定基準

- **レビュー判定**: **条件付き GO**（`REQUIRED-CHANGES.md` の BLOCKER 3 件・REQUIRED 6 件を反映して `HIP-5C-2C-B` に着手可）
- **固定 `main` SHA**: `1918224594fa7478199f06d6bbf11ab48f117905`（Tree: `ed18ba32768c62c119537a7c6f70d50dc15ef5bd`）
- **製品 / 実験 SHA の区別（維持）**:
  - 製品ブランチ: `a650d641ee99198543697e1e3913c593059721f7`（無変更）
  - 実験ブランチ（`h3n` DLL ビルド元）: `ce6ce3646d7da98b028447b8f42697c78f26f897`（無変更）
- **確定ベースライン（`HIP-5C-2B` PASS）**:
  - `balanced512-fixed` (`seed=1`, `T=1024, E=512, K=640, M=2560, slots=10`, `cold=1, warmup=5, steady=20, replay=1`, 独立 3 プロセス steady 60 点)
  - 代表値: **`46.4916 ms`**（`721.73 GFLOP/s`, `220,255 routed slots/s`, CV `1.081%`, FP64 `1,546/1,546`, output hash `1cf617311d189595`）
  - 既存 EXE: `C:\llama-build\automation\d53r11c\runtime\evox2-pp-a0.exe`（無変更維持）
- **既存監督**: **無変更**（`candidate-source/live/` + `candidate-source/r1/` をそのまま使用し、sidecar 監査のみ限定オフライン検証スクリプト `verify_mmq_sidecar.py` で補完）

---

## 2. 元設計（`HIP-5C-2C-A-REVIEW-20261212.zip`）からの必須変更点

元設計の `IMPLEMENTATION-PLAN.md`・`VALIDATION-PLAN.md` をベースとし、以下 9 点を必ず反映する（詳細コード条件は `REQUIRED-CHANGES.md` 参照）：

1. **`BLK-01`（Grid 縮小＋fail-closed）**: `ntx = max(1, (max_expert_slots + 31) / 32)`（`balanced512-fixed` は `grid(40, 1, 512) = 20,480` ブロック）。`fast_mmq_group_ids` で `counts[e] > ntx * 32` なら `atomicOr(invalid_flag, 2)`。`fast_mmq_gemm_wmma` で `if (jt * 32 >= col_diff) return;` を `ids_dst_shared` 初期化前に配置。
2. **`BLK-02`（`roundf` タイ対策）**: `fast_mmq_quantize_q8_1` で `__fdiv_rn(127.0f, amax)` / `__fdiv_rn(1.0f, d_inv)` を使用し、`-ffp-contract=off -fhip-fp32-correctly-rounded-divide-sqrt` でコンパイル（`balanced512-fixed` の ~26,000+ 件の厳密 0.5 タイで CPU/GPU 一致を保証）。
3. **`BLK-03`（マクロガード）**: `#ifdef PP_A0_FAST_MMQ_PROTO` を禁止し、全箇所 `#if PP_A0_FAST_MMQ_PROTO` に統一。
4. **`REQ-01`（sticky `invalid_flag`）**: `fast_mmq_init()` で 1 回のみゼロ化し、`fast_mmq_group_ids` 内でリセットせず `atomicOr` で全 op 通算保持。
5. **`REQ-02`（`mmq-numeric.json` 紐付け＋ゼロ参照安全化＋事後検証）**: `run_id`, `process_index`, `pid`, `creation_filetime`, `exe_sha256`, `fixture`, `weights_hash`, `activation_hash`, `output_hash`, `numeric_contract`, `quality_gate_status`, `stage1_q8_1`, `stage2_f32_ref` を原子書込。`small-sentinel` の `cosine_similarity` / `p99_rel_nonzero_ref` は `null`（`NaN` 禁止）。`verify_mmq_sidecar.py` で欠落・不一致時は試作 FAIL。
6. **`REQ-03`（境界・整列・初期化）**: `load_tiles_rocmfp4_fast` の `x_qs` / `x_df` 両ループで `< 20` ガード、`kvalues_rocmfp4` に `alignas(4)`、プール内全サブバッファ 128 B 整列、`ids_dst`/`src1_q8_1` の初期ゼロ化。
7. **`REQ-04`（sentinel 条件起動・HIP shuffle）**: `route.valid < R` 時のみ `fast_mmq_zero_sentinels` 起動。warp reduction は `__shfl_xor(amax, offset, 32)`。
8. **`REQ-05`（RAII・staging・pins）**: `fast_mmq_workspace` を `buffer` の直後に宣言（`teardown_qpc` 後・`backend` 解放前に解放）。`d53c2cb\runtime\` は厳密 262 ファイルのみ（中間物は `d53c2cb\build\`）。`amdhip64.lib` は `capsule["build_pins"]` ではなく `PP-A0-BUILD-MANIFEST.json` に記録。
9. **`REQ-06`（形状検査）**: `fast_mmq_init()` で `E<=512, K==640, M==2560, S==10, R>0` を fail-closed 検査。

---

## 3. 次工程（`HIP-5C-2C-B`）の実行ゲートと承認事項

### 着手前に運用者承認が必要な事項
1. **試作版数値契約の適用承認**: `-DPP_A0_FAST_MMQ_PROTO=1` EXE に限り、`result.json["numeric"]` へ Stage 1（`dot_q8_1_ref`）結果を出力し、元 F32 参照統計を `mmq-numeric.json` へ分離保全＋`verify_mmq_sidecar.py` で必須監査すること（既存 F32 baseline の許容誤差は無変更、Stage 1 PASS と実モデル品質 PASS は分離）。

### 段階的実行順序
1. **Gate 0（オフライン CPU 検証）**: `fixture.cpp` に `dot_q8_1_ref` / `compare_q8_1` を追加し、`-DPP_A0_FAST_MMQ_PROTO=0` ビルド維持と CPU での Stage 1/Stage 2 事前分布を確認。
2. **Gate 1（実機ビルド・静的監査、GPU 未起動）**:
   - TheRock 10.0.0 内の `amdhip64.lib` パスと `clang++ -x hip --offload-arch=gfx1151 -ffp-contract=off -fhip-fp32-correctly-rounded-divide-sqrt` での `__builtin_amdgcn_wmma_i32_16x16x16_iu8_w32` / `__builtin_amdgcn_perm` / `__fdiv_rn` / `__shfl_xor` ビルドを確認（`VAL-01`）。
   - `dumpbin /dependents` で新規 DLL 依存が `amdhip64_7.dll` のみであること、`d53c2cb\runtime\` が厳密 262 ファイルであることを確認（`VAL-02`）。
3. **Gate 2（現 boot `75002` 安全適格化）**: 2026-12-12 11:20 JST 手動点検は正式 clearance ではないため、現 boot `75002` の B3-2 再適格化・正式 `EventAudit`（前回正式カーソル System `74533` / Application `48988` からの全差分）・更新関連プロセス確認を完了する。
4. **Gate 3（小規模 GPU 検証）**: `small-valid` → `small-edges` → `small-sentinel` を 1 件ずつ実行し、Stage 1 全点一致・`nonfinite == 0`・`sentinel_mismatch == 0`・`H3N_ALL` 11/11 census PASS・`verify_mmq_sidecar.py` PASS を確認（`VAL-02`, `VAL-03`）。
5. **Gate 4（`balanced512-fixed` A/B 計測）**: 同一 boot `75002`・同一監督版・同一 P-MODE (`Performance`) で `d53r11c`（baseline）と `d53c2cb`（FAST MMQ）を交互（B-P-B-P-B-P 各 3 プロセス、steady 各 60 点）で計測し、決定的 `output_hash`・Stage 2 誤差統計・`46.4916 ms` 対比の実測改善率を記録する（`VAL-04`, `VAL-05`）。

---

## 4. 継続禁止事項

- `d53r11c`（確定ベースライン）、`w68/build-h3n`、`ggml/` 製品ソース、既存安全監督コード、P-MODE 保護タスク/ACL の変更禁止。
- `test-backend-ops.exe` 自動実行、自動再試行、TDR/権限/sandbox 変更の禁止。
- Stage 1 PASS を実モデル実用品質 PASS として扱うことの禁止。
