# ROCmFP4 FAST PLE16 HIP 性能調査引き継ぎ（2026-12-05）

> **【履歴スナップショット：2026-12-05】** 本書は TG 直接 dot 実装前の引き継ぎ記録です。最新の累積検証結果・数値・公式判定および次工程引き継ぎは [ROCMFP4-FAST-PLE16-HIP-TG-DIRECT-DOT-VALIDATION-20261206.md](ROCMFP4-FAST-PLE16-HIP-TG-DIRECT-DOT-VALIDATION-20261206.md) および [ROCMFP4-FAST-PLE16-HIP-PERFORMANCE-NEXT-20261206.md](ROCMFP4-FAST-PLE16-HIP-PERFORMANCE-NEXT-20261206.md) を参照してください（本書の数値・条件は当時の記録として保持）。

本資料は、B1-2E-D（ROCmFP4 FAST PLE16 32k/64k 実測）および B1-2E-E（旧 IQ3 32k 対照実測）の結果に基づき、今後の HIP 側高速化調査へ引き継ぐべき優先候補と実測制約を整理したものである。**本チェックポイント時点では、実装変更・プロファイリングは開始していない。**

---

## 1. 実測ベースラインと当面の目標

| 計測対象 | 32k PP (tok/s) | 32k TG (tok/s) | 64k PP (tok/s) | 64k TG (tok/s) |
|---|---:|---:|---:|---:|
| **FAST PLE16 / ROCm / `w68`** (B1-2E-D) | `247.89` | `10.74` | `235.61` | `10.05` |
| **旧 IQ3 / ROCm / `w68`** (B1-2E-E) | `495.25` | `24.88` | — | — |
| **FAST PLE16 / Vulkan / R5** (参考) | `422.08` | `27.18` | `277.50` | `26.12` |

- **当面の目標**: 同一比較条件で、従来の FAST PLE16 Vulkan 版と同等以上の PP/TG 速度を達成すること（**TG 高速化を重視しつつ PP も改善**）。
- この速度目標を達成してから、エージェント失敗解析や共通ツール整備を本格化する。

---

## 2. 確認済みの実測・固定ソース事実 vs 未計測の仮説

### 2.1 実測・固定ソースで確認された事実

1. **同一 `w68/build-h3n` 上の 32k 直接比較**:
   - **旧 IQ3 (`B1-2E-E`)**: `PP 495.25 / TG 24.88 tok/s`（B12651 基準比 `98.59% / 97.88%`）、`graphs reused = 575`, `graph reallocs = 0 / 0`, `ROCm_Host compute buffer` 不一致警告 **なし**（`66.72 MiB` 予定に対し終了時 `66 MiB`）。
   - **FAST PLE16 (`B1-2E-D` 32k)**: `PP 247.89 / TG 10.74 tok/s`、`graphs reused = 609`, `graph reallocs = 31 / 0 (same size / changed size)`, `ROCm_Host compute buffer` 不一致警告 **あり**（`435.0703 MiB` vs 予定 `56.7239 MiB`）。64k でも `graph reallocs = 63 / 0` および同警告（`435.0703 MiB` vs `73.1927 MiB`）を再発。
2. **用語の明確な区別**:
   - 上記 `llama.cpp` ログの `graphs reused` / `graph reallocs` は **ggml 計算グラフ・バッファの再利用/再割当** であり、HIP の **GPU Graph capture (`hipGraphExecLaunch` 等)** とは異なる概念として区別して扱う。

### 2.2 優先調査候補（性能低下への寄与度は未計測）

固定ソース調査から挙がっている以下 7 項目について、次回フェーズで RGP / HIP トレース / 単体ベンチにより寄与度を切り分ける：

1. **FAST 型 `MUL_MAT` / `MUL_MAT_ID` の F32 展開と SGEMM**（専用量子化カーネルではなく F32 展開 + SGEMM に落ちている可能性・寄与率を計測）。
2. **FAST 型専用 MMVQ / MMQ 経路の未実装・迂回**（特に TG 帯域律速への影響）。
3. **`MUL_MAT_ID` における expert ID のホスト転送と stream 同期**。
4. **FAST 演算および FP3 `GET_ROWS` の GPU Graph capture 除外**。
5. **graph 再割当 (`graph reallocs = 31/0, 63/0`)** の発生箇所と同期・オーバーヘッド。
6. **`ROCm_Host compute buffer` サイズ不一致警告 (`435.07 MiB`)** の原因（ホスト側一時退避やフォールバックの有無）。
7. **Vulkan FAST PLE16 高速化経路の再利用可能性**（データレイアウト・量子化ブロック展開・fusion 構造の HIP 側への適用可否）。
