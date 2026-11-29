# HIP-2E-4D：全 14 ケース直列検証・HIP-2 完了記録および HIP-3 引き継ぎ（2026-11-29）

- **担当モデル**：Gemini 4 Hydrogen (Medium)（検証実行）、ChatGPT（独立結果確認：**PASS**）
- **run_id**：`hip2e4-full-20261129`
- **総合判定**：**`overall_status=PASS`**, **`gpu_cases_passed=true`**
  - **数値 GPU 検証**：**13/13 PASS**
  - **allocation-only 配置負例（`S-HC-PIN-REJECT`）**：**1/1 PASS**（CPU 演算・数値参照 SHA-256 なし。GPU 数値演算成功の 14 件目ではない）

> [!NOTE]
> 本記録をもって HIP-2 の限定数値検証は完了とするが、**HIP-2 の限定検証完了と製品採用完了は別物であり混同しないこと**。

---

## 1. 固定 SHA と成果物参照

| 項目 | 確定値 |
|---|---|
| 更新前 `main` | `d0bf0911c135594e19038488613f9211a1dd5a3e` |
| 製品 SHA（変更禁止） | `a650d641ee99198543697e1e3913c593059721f7` |
| HIP-2D 検証済み SHA | `a8b8a6ffd4e74f50de9d9d9a1704c47f38c3f959` |
| HIP-2E 初回検証 SHA | `5cc54b8c04f5ec812d5b8a35f452eb8679de948e` |
| HIP-2 最終限定検証済み SHA | `04962bb45a0a933245404ae76311e7e4ee11e67d`（`codex/b12651-rocmfp4-hip2e4-20261129`） |
| 検証済み worktree / BuildDir | `C:\llama-build\automation\w65` / `C:\llama-build\automation\w65\build-h2e4` |
| 固定版監督ツール SHA-256 | `174e37ee58b2a1d30c3246a45cc21349956bf317798fe40baa7db559f6a68a12` |
| 最終検証 ZIP SHA-256 | `cb1fd3fde872bd473b7eb4782402179faf0b2527ecca73dba2dd643e5cccd15e` |

- 原ログ **56 ファイル** を回収し、`SHA256SUMS` 全件一致を確認済み（controller workspace の `review/hip2e4d/` に原ログ 56 ファイルおよびレビュー用 ZIP を保全）。

---

## 2. 最終検証結果の要点

- **数値 13/13 PASS**、**allocation-only 配置負例 1/1 PASS**。
- **`S-HC-PIN-COPY`**：`ROCm_Host` から `ROCm0` への scheduler コピー（`split_copy=1`）で数値一致 PASS。
- **`S-ID-PIN-COPY`**：`4,104 byte` span・`2,048 byte` pitch を保持したままコピー（`id_copy=1, observed_span=4104, observed_pitch=2048`）し数値一致 PASS。
- **`S-HC-PIN-REJECT`**：`hip_buft=0, hip_op=0`（HIP 支持なし）、`cpu_buft=1, cpu_op=1, alloc=1, backend=CPU`（CPU 割当）、`compute=0, ops=0, sgemms=0` で終了し、旧 HIP-2E 初回検証（`hip2e3b-full-20261129`）における `S-HC-PIN` の停止原因（`integrated=false` 条件下で pinned 出力が HIP 側に割り当てられないこと）を配置負例で裏付けた。
- **`integrated=false`、汎用 scheduler、製品演算コードはすべて維持**した。

---

## 3. 全 14 ケース結果・経路診断・数値誤差・資源回復

### A. 数値 GPU 検証 13 件

| # | Case ID | Status | PID | 所要(s) | 参照 SHA-256 | 誤差 / 経路診断 | Post Phys / Commit / Ded |
|---|---|---|---:|---:|---|---|---|
| 1 | `1` | PASS | 9180 | 0.276 | `d29a1e441ed6e8730a2bfeff0d79bdd63b3d438b1ec43a07b794fc4c4baae70a` | bitwise 一致 | 25.164 / 8.957 / 0.42 |
| 2 | `1-NC` | PASS | 9196 | 0.269 | `d29a1e441ed6e8730a2bfeff0d79bdd63b3d438b1ec43a07b794fc4c4baae70a` | bitwise 一致 | 25.166 / 8.949 / 0.42 |
| 3 | `2` | PASS | 5684 | 0.285 | `637b914bafc3774a6aa5d5c01b5b0d33c1ac7f796b021d9f66d88ad8be0e509f` | bitwise 一致 | 25.163 / 8.954 / 0.42 |
| 4 | `2-C` | PASS | 12672 | 0.290 | `637b914bafc3774a6aa5d5c01b5b0d33c1ac7f796b021d9f66d88ad8be0e509f` | bitwise 一致 | 25.155 / 8.960 / 0.42 |
| 5 | `5` | PASS | 4116 | 0.394 | `0978449fc6f46e694dcffa7841034c6a4d85da13766c20b55e37446f32597cbd` | one-hot 一致 | 25.152 / 8.954 / 0.42 |
| 6 | `6` | PASS | 3124 | 0.394 | `f4077833acd24673fb09faba35108abd645aea44cada551ce354484abc18e8c1` | `harness` 許容内一致 | 25.153 / 8.953 / 0.42 |
| 7 | `7` | PASS | 6720 | 0.406 | `d3ab1c4678f9604738fc286adbe9ee181a9e0bd56f6a55e4fa8616f28d933c1e` | `harness` 許容内一致 | 25.168 / 8.936 / 0.42 |
| 8 | `8` | PASS | 2832 | 0.407 | `3a2a7133f050237f341b99e09a71fc42011d60c7d9baacdac9a325c759a86ecb` | `harness` 許容内一致 | 25.167 / 8.936 / 0.42 |
| 9 | `9` | PASS | 3168 | 0.442 | `9203115b655f0305deaad40823cf2920d8e33e3c2d6ef9ad9d45001ff9146414` | `harness` 許容内一致 | 25.175 / 8.933 / 0.42 |
| 10 | `9-Z` | PASS | 3996 | 0.284 | `738c079dff6c9b77a0891ac42db1cabcab933a672b14aed8ecfcf94c0e77bb40` | 全ゼロ bitwise 一致 | 25.266 / 8.891 / 0.42 |
| 11 | `S-HC-CPU` | PASS | 5976 | 0.410 | `f4077833acd24673fb09faba35108abd645aea44cada551ce354484abc18e8c1` | `rel_err=2.1152120219556505e-06`, `cond=566.1413412986778`, `CPU->ROCm0`, `split_copy=1, ops=1, sgemms=1` | 25.269 / 8.888 / 0.42 |
| 12 | `S-HC-PIN-COPY` | PASS | 7820 | 0.428 | `f4077833acd24673fb09faba35108abd645aea44cada551ce354484abc18e8c1` | `rel_err=2.1152120219556505e-06`, `cond=566.1413412986778`, `ROCm_Host->ROCm0`, `split_copy=1, ops=1, sgemms=1` | 25.263 / 8.889 / 0.42 |
| 13 | `S-ID-PIN-COPY` | PASS | 15740 | 0.436 | `3a2a7133f050237f341b99e09a71fc42011d60c7d9baacdac9a325c759a86ecb` | `rel_err=2.1152120219556505e-06`, `cond=566.1413412986778`, `ROCm0->ROCm0`, `id_copy=1, observed_span=4104, observed_pitch=2048, ops=1, sgemms=2` | 25.258 / 8.893 / 0.42 |

### B. allocation-only 配置負例 1 件

| # | Case ID | Status | PID | 所要(s) | 実測支持条件・カウンタ | Post Phys / Commit / Ded |
|---|---|---|---:|---:|---|---|
| 14 | `S-HC-PIN-REJECT` | PASS | 6056 | 0.286 | `backend=CPU, weight=ROCm0, activation=ROCm_Host, dst=ROCm_Host, hip_buft=0, hip_op=0, cpu_buft=1, cpu_op=1, alloc=1, split_copy=0, id_copy=0, observed_span=0, observed_pitch=0, compute=0, ops=0, sgemms=0, stage_h2d=0, stage_d2h=0, host_reads=0, span=0, pitch=0` | 25.277 / 8.880 / 0.42 |

### C. 独立確認サマリー（ChatGPT 監査）

- 実行前最小物理空き：`25.219 GiB`
- 実行後最小物理空き：`25.152 GiB`
- 最大 Commit 増加：`+0.066 GiB`（各ケース直前比）
- Dedicated 増加：`0`
- 新規重大イベント：`0`（`SysId=70267`, `AppId=45065` 維持）
- 残留プロセス：`0`
- 子プロセス実行時間合計：`5.007` 秒
- controller 側の全体実行時間：`158.583` 秒
- **未測定事項**：全 14 ケースの実行中ピーク使用量は未測定（全件 2 秒未満のため `DuringSamples=0`）。
- **時刻注記**：ThinkPad 側と Windows 側の記録時刻には数秒のずれがある。

---

## 4. HIP-3 への引き継ぎ

- **次工程の実装基準候補**：HIP-2 最終限定検証済み SHA **`04962bb45a0a933245404ae76311e7e4ee11e67d`**
- **HIP-3 の対象**：FP3 `GET_ROWS` の HIP 対応
- **維持すべき制約**：HIP-1 設計書・検証計画・独立レビューで定めた FP3 の制約を維持する。
- **未実施事項**：
  - FP3 `GET_ROWS` 実装・数値検証
  - FAST 内部 host staging の直接 API 検証
  - 通常版ビルドとテスト export 不在確認
  - 実モデルのロード・配置・fallback 確認
  - 短文・長文推論、性能計測
  - 製品版の回帰検証・統合
