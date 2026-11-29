# HIP-3D/E：FP3 GET_ROWS 限定 9 ケース実機直列検証完了記録（2026-11-29）

- **総合判定**：**`overall_status=PASS`**, **`gpu_cases_passed=true`**
  - **数値 GPU 検証**：**6/6 PASS**（`3`, `3-X`, `4`, `4-V`, `S-FP3-ID-CPU`, `S-FP3-ID-PIN`）
  - **非数値検証**：**3/3 PASS**（`N-FP3-META`, `N-FP3-BUF`, `S-FP3-PIN-REJECT`。allocation-only 検証であり、GPU 数値正例には含めない）
- **最終限定検証済み SHA**：`ce6ce3646d7da98b028447b8f42697c78f26f897`（`codex/b12651-rocmfp4-hip3a-20261129`、演算実装は `dfc49b218c97d978256507f23acf8c9f8032a5b2`）
- **実機 worktree / テスト版パス**：`C:\llama-build\automation\w68` / `C:\llama-build\automation\w68\build-h3t\bin\Release`
- **実行時 `main` SHA**：`bed600b820ab6b14ba074a3e876985b8993fc3ae`
- **製品 SHA（変更禁止）**：`a650d641ee99198543697e1e3913c593059721f7`

> [!NOTE]
> 本記録をもって HIP-3（FP3 `GET_ROWS`）の限定検証は完了とするが、**HIP-3 の限定検証完了と製品採用・実モデル検証完了は別物**である。また、HIP-2 限定検証（`04962bb45a0a933245404ae76311e7e4ee11e67d`）と HIP-3 限定検証（`ce6ce3646d7da98b028447b8f42697c78f26f897`）は別 SHA で実施しており、同一 SHA で全 HIP-2/3 限定ケースを再検証したわけではない。

---

## 1. 監督ツールの開発・修正履歴と固定照合

1. **HIP-3D-1**：HIP-2E-4 未固定監督ツールをベースに `run_hip3d_suite.py` および mock 11 グループを作成（`11/11 PASS`）。
2. **HIP-3D-1A**：ChatGPT の独立確認指摘（24 成果物 hash の実機側先行照合、引き継ぎ JSON の hash/内容照合、GPU 環境変数・単一デバイス列挙確認、`C:\Python314\python.exe` 固定、製品 SHA 照合、`RuntimeDetails` 記録）を反映し、mock を **15 グループ**へ拡張（`15/15 PASS`）。
3. **HIP-3D-1B**：生成 PowerShell の二重引用符内コロン変数参照 3 箇所（`$k:`, `$i:`, `$caseId:`）を `${k}:`, `${i}:`, `${caseId}:` へ修正し、検出 mock を追加して **16/16 PASS**。
4. **HIP-3D-2（実機 pre-audit）**：`--pre-audit-only` を実行し、**`overall_status=PRE_AUDIT_PASS`**（終了コード `0`、GPU ケース 9 件すべて `NOT RUN`、数値/非数値成功各 `0`）を確認。総合 `PASS` とは厳密に分離した。

- **固定監督ツール**（`tools/evox2/experiments/hip3d/run_hip3d_suite.py`）：SHA-256 `7c30403e85d921c41e833f2236c5bd937de4cb3e129e441ffffe776350b44cc6`
- **mock テスト**（`tools/evox2/experiments/hip3d/test_run_hip3d_suite.py`）：SHA-256 `6e9d10b8186049ee6ea9484fd515573906a07102f31aff9d63ca52ece32c1bca`
- **実機環境固定値**：
  - テスト版 24 成果物 SHA-256 全件一致（通常版 `ggml-hip.dll` への取り違えなし）
  - Python：`C:\Python314\python.exe`（`Python 3.14.9`、SHA-256 `e67f33a86fc64a07798a136af126f38a8e0d3c0a25787c635fb1678c2b66b12a`）
  - GPU / SDK：TheRock `10.0.0`、`gfx1151`、`ROCm0: AMD Radeon(TM) 8060S Graphics` 単一列挙、統一メモリ無効、pinned memory 有効、ROCm 7.2 混入なし
  - `rocblas` データツリー（`gfx1151`, 150 ファイル）：`3a6de928ed5ec7c2c7eac5cd98d1fa5e872c20643a81488bdfc755f9a94e11b3`
  - `hipblaslt` データツリー（`gfx1151`, 100 ファイル）：`0a9dd8a70063551cbc7e358599165fd8c007af8e458e4554ea858ae8ff5a759d`

---

## 2. HIP-3E 全 9 ケース結果・経路診断・所要時間

- **実行コマンド**：`python3 review/hip3d/run_hip3d_suite.py --output-dir review/hip3d/results --run-id hip3d-full-20261129`
- **手動承認**：**1 回**（内部 SSH 10 回＋SCP 1 回を単一起動操作に集約）
- **controller 全体実行時間**：**`108.06` 秒**（`2026-11-29T07:55:49.060988+00:00` 〜 `07:57:37.123719+00:00`）
- **子プロセス所要時間**：各ケース **`0.127` 〜 `0.303` 秒**、合計 **約 `2.44` 秒**（各ケース表示値の合算 `2.441` 秒、元報告合算 `2.440` 秒の丸め差を含む）

### A. 数値 GPU 検証（6/6 PASS）

全件 `PASS <ID> reference SHA256 <digest>` および `FP3_ROUTE`（`backend=ROCm0, weight=ROCm0, dst=ROCm0, compute=1, ops=1, kernels=1`、CPU fallback 0 件）が一致した。

| # | Case ID | PID | 所要 (s) | 参照 SHA-256 | 経路診断 (`index`, `split_copy`, `w_off`, `i_off`, `i_span`) | Post Phys / Commit / Ded (GiB) |
|---|---|---:|---:|---|---|---|
| 1 | `3` | 14656 | 0.296 | `0693cf78b3b6fa966ecad22937900dbd21e390c00acba198f35d80cb9ebdc24a` | `ROCm0->ROCm0`, `0`, `0`, `0`, `12` | 24.983 / 9.000 / 0.421 |
| 2 | `3-X` | 13184 | 0.286 | `07fcc077e308a91928559cd1d834a26ec0d4de4053d0cb4db85cb2c1a8d86f26` | `ROCm0->ROCm0`, `0`, `0`, `0`, `512` | 24.976 / 9.006 / 0.421 |
| 3 | `4` | 3572 | 0.285 | `6e5a0a0fae91e6bcfe5744e327ecd6149b30aacb64a59132541e29a1b1f307df` | `ROCm0->ROCm0`, `0`, `73`, `0`, `12` | 24.970 / 9.011 / 0.421 |
| 4 | `4-V` | 15052 | 0.289 | `6e5a0a0fae91e6bcfe5744e327ecd6149b30aacb64a59132541e29a1b1f307df` | `ROCm0->ROCm0`, `0`, `73`, `12`, `12` | 24.978 / 9.004 / 0.421 |
| 5 | `S-FP3-ID-CPU` | 10960 | 0.282 | `6e5a0a0fae91e6bcfe5744e327ecd6149b30aacb64a59132541e29a1b1f307df` | `CPU->ROCm0`, `1`, `73`, `12`, `12` | 24.974 / 9.005 / 0.421 |
| 6 | `S-FP3-ID-PIN` | 11468 | 0.303 | `6e5a0a0fae91e6bcfe5744e327ecd6149b30aacb64a59132541e29a1b1f307df` | `ROCm_Host->ROCm0`, `1`, `73`, `12`, `12` | 24.975 / 9.004 / 0.421 |

### B. 非数値検証（3/3 PASS）

全件 `PASS <ID> allocation-only` および `FP3_REJECT`（`compute=0, ops=0, kernels=0`）が一致した。

| # | Case ID | PID | 所要 (s) | 拒否・配置診断 | Post Phys / Commit / Ded (GiB) |
|---|---|---:|---:|---|---|
| 7 | `N-FP3-META` | 11192 | 0.127 | `kind=metadata, probe=ROCm0, hip_op=0` | 24.987 / 8.991 / 0.421 |
| 8 | `N-FP3-BUF` | 4644 | 0.277 | `kind=buffers, probe=ROCm0, hip_op=0` | 24.980 / 8.998 / 0.421 |
| 9 | `S-FP3-PIN-REJECT` | 5236 | 0.296 | `kind=scheduler, backend=CPU, dst=ROCm_Host, hip_buft=0, hip_op=0, cpu_buft=1, cpu_op=1, alloc=1` | 24.976 / 9.000 / 0.421 |

---

## 3. 原ログ照合・安全監査・独立確認

- **36 原ログ回収・照合**：`stdout.log`, `stderr.log`, `report.json`, `state.json` × 9 ケース＝36 ファイルすべてを回収し、遠隔側 `RemoteLogHashes` と回収側生バイト SHA-256 の全件一致、`SHA256SUMS`（`069c39185c4c66d18fff8a3e772eb288a118f2708f084fc1c44f96e46857b868`）一致、および回収 `report.json` の再判定 **9/9 PASS** を確認した。
- **実機健全性**：OS 起動時刻（`2026-11-28T02:39:40.0575102Z`）不変、`PMode=Performance` 維持、`SysId=70284` / `AppId=45143` 全区間不変（新規重大イベント 0 件）、残留プロセス 0 件。物理空きメモリ `24.944`（pre）→ `24.970〜24.987 GiB`（post）、Commit `9.037 → 9.000 GiB`、WDDM Dedicated `0.421 GiB` 不変。
- **未計測事項**：全 9 ケースが 2 秒未満で終了したため、2 秒間隔監視の実行中サンプルは `0 件`（`during_samples_count=0`）であり、**実行中のピークメモリは未計測**（上記は各ケース前後の資源状態・回復確認である）。
- **独立確認**：ChatGPT 側でも回収 ZIP 内の原ログ 36 件を独立検査し、遠隔 hash、`SHA256SUMS`、`report`/`state` の対応、`stdout`/`stderr`、数値参照 hash、および経路診断がすべて一致することを確認した。

---

## 4. 次工程への引き継ぎ（未実施事項）

HIP-3 限定検証は完了したが、以下は未実施であり次工程の実モデル統合検証等で順次確認する：
- ROCmFP4 FAST PLE16 実モデルロード
- 16 head すべての FP3 重み GPU 配置確認
- FAST 内部 host staging の直接 API 検証
- HIP-2/3 累積状態の実モデル推論
- 長文脈・性能検証
- ROCM-002 等の製品回帰
- 製品統合
- HIP-4 高速化
