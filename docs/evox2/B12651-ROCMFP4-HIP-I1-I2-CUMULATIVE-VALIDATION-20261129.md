# HIP-I1 / HIP-I2：HIP-2/3 累積 23 ケース GPU 回帰検証完了記録（2026-11-29）

- **総合判定**：**`overall_status=PASS`**（終了コード `0`）
  - **HIP-2**：**14/14 PASS**（数値 13/13、非数値・配置負例 1/1）
  - **HIP-3**：**9/9 PASS**（数値 6/6、非数値・配置負例 3/3）
  - **GPU 数値合計**：**19/19 PASS**
  - **非数値・配置負例合計**：**4/4 PASS**（`S-HC-PIN-REJECT`, `N-FP3-META`, `N-FP3-BUF`, `S-FP3-PIN-REJECT`）
- **累積検証済み SHA**：`ce6ce3646d7da98b028447b8f42697c78f26f897`（`codex/b12651-rocmfp4-hip3a-20261129`、HIP-2 最終 SHA `04962bb45a0a933245404ae76311e7e4ee11e67d` を祖先として確認）
- **製品 SHA（変更禁止）**：`a650d641ee99198543697e1e3913c593059721f7`（`codex/vulkan-manifest-cpu-variants-20261124`）
- **実行時 `main` SHA**：`bfa34ee6d1a46a1ac193a09b68ea445d96132ccb`
- **実機 worktree / ビルド**：`C:\llama-build\automation\w68` / 通常版 `build-h3n\bin\Release` / テスト版 `build-h3t\bin\Release`
- **GPU / SDK / UMA**：TheRock `10.0.0` / `gfx1151` / `ROCm0`（`AMD Radeon(TM) 8060S Graphics` 単一列挙）/ BIOS UMA `96 GB`（運用者確認済み）

> [!NOTE]
> 本記録をもって、同一 SHA（`ce6ce3646d7da98b028447b8f42697c78f26f897`）・同一テストビルド（`build-h3t`）における HIP-2/3 累積 23 ケースの限定 GPU 回帰検証は完了とする。ただし、**累積限定検証の完了と、FAST 内部 host staging の直接 API 検証・実モデルロード・推論・製品統合は別物であり、後者は未実施**である。

---

## 1. HIP-I1-A/B〜C-1：監督ツール準備と独立レビュー指摘対応

1. **HIP-I1-A/B（Codex Sol Medium）**：
   - `bfa34ee6d1a46a1ac193a09b68ea445d96132ccb` の `run_hip2e4_suite.py` および `run_hip3d_suite.py` を統合し、HIP-2 14 ケース + HIP-3 9 ケース＝計 23 ケースを直列実行する監督ツール `run_hip_i_suite.py` と mock 16 グループを作成（`16/16 PASS`）。
   - 初版配布物 ZIP `HIP-I1-REVIEW-20261129.zip`（SHA-256: `594ec42abf19464948801db6f5e3c06883f3191f7e1899fc23f8cb988a76d4ae`）は Codex 側領域に保存されており、Antigravity 側の既存権限からは参照できないため未保存項目として記録する。
2. **HIP-I1-C（ChatGPT 独立レビュー）**：`CONDITIONAL GO` とし、以下の 5 件の指摘を提示した。
   - **High 1（実行中の資源枯渇）**：約 2 秒間隔の実行中サンプルに `CommitLimitGiB` を追加し、物理空き RAM **1 GiB 以下** または コミット余裕 **1 GiB 以下** で子プロセスを停止する安全条件の追加。
   - **Medium 1（GPU エラー）**：`stdout` と `stderr` の両方に GPU バックエンドエラー判定を適用。
   - **Medium 2（実行環境）**：`HIP_LAUNCH_BLOCKING`, `GGML_CUDA_CUBLAS_COMPUTE_TYPE`, `GGML_CUDA_REGISTER_HOST`, `GGML_CUDA_DISABLE_FUSION`, `GGML_CUDA_DEVICES`, `AMD_SERIALIZE_COPY`, `GGML_BACKEND_PATH` を監査対象へ追加し、起動前とケース間で完全照合。
   - **Low 1（個別 PASS 確定境界）**：SSH 応答時は `live_status` に保持し、4 原ログ回収・SHA-256・内容照合・再判定・PID/時刻重複検査後に最終 `PASS` を確定。
   - **Low 2（日時照合）**：`StartUtc <= ProcessStartUtc <= EndUtc` を同一 Windows ホストの ISO 8601 UTC（100 ns 単位）で照合。
3. **HIP-I1-C-1（Codex Sol Medium）**：
   - 上記 5 件を反映し、オフライン mock を 24 グループへ拡張（Codex 側 `pwsh 7.4.11` 環境で `24/24 PASS`）。
   - Antigravity 側（`pwsh` 未導入環境）では `HIP-I1-C1-REVIEW-20261129.zip`（SHA-256: `1cf286eb0389c77694f881a77f72495f9a1ae39aea16fad956f37a1687187cd1`）を受領・照合し、24 グループ中 **22 PASS / 2 SKIP**（`pwsh` 未設定の 2 グループを `SKIP` 記録、`PASS` に含めず）を確認した。
   - 修正版成果物（[tools/evox2/experiments/hip-i/](../../tools/evox2/experiments/hip-i/README.md)）：
     - `run_hip_i_suite.py`: `324d0300b2eab84fb55bae899da478f6b1b67ab8d48bf5bd11e674b3bb1814e8`
     - `test_run_hip_i_suite.py`: `f52ae64dcae1363186fdd337108a6a10b50426dc3acf78bd6836e95a070cbe69`
     - `hip-i-handoff-20261129.json`: `e8480a1fd4022cf07ec8ce85ed20a698a4633e453ba59e7ba55318b9d9f406bb`
     - `HIP-I1-C1-REVIEW-RESPONSE-20261129.md`: `d68b1bd457a3ff50fd926c8b91b0cfdbee3e4f94f264fc996c6b72f2b82cb21d`
     - `SHA256SUMS`: `ef31e1e073afe2802bab600458d431cc726f9be7bf93fdc98edeeb711bf89e1a`

---

## 2. HIP-I1-D：実機 `pre-audit-only` 結果

- **run_id**：`hip-i1-d47b941bc34a4059b343557b8e9ab698`
- **実行コマンド**：`python3 review/hip-i1-c1/run_hip_i_suite.py --pre-audit-only --uma-confirmed-gb 96 --out-root review/hip-i1-runs`
- **判定 / 終了コード**：`overall_status=PRE_AUDIT_PASS` / `0`（GPU ケース実行 `0` 件、HIP-2/3 成功数各 `0`、原ログ回収 `0` 件）
- **監査内容**：
  - GitHub ref（`main`, `codex/b12651-rocmfp4-hip3a-20261129`, `codex/vulkan-manifest-cpu-variants-20261124`）、`w68` HEAD/clean/祖先関係
  - 通常版主要 5 ファイルとテスト版 24 ファイル・ソース 10 ファイル・`libomp`・`Python 3.14.9` の SHA-256
  - `NormalExports: []`、`TestExports: ["evox2_hip2a_case", "evox2_hip2e_sched_case", "evox2_hip3a_case"]`
  - `TheRockUnified`（10.0.0 / `gfx1151` / `rocblas` 150 ファイル / `hipblaslt` 100 ファイル）、`ROCm0` 単一列挙、GPU 環境変数 15 項目すべて `null`
  - HIP-2 catalog 14 件・CPU 参照 13 件、HIP-3 catalog 9 件・CPU 参照 6 件の生成確認
  - 前後 RAM `24.963 → 24.958 GiB`、Commit `9.003 → 9.011 GiB`（上限 `127.647 GiB`）、WDDM Dedicated `0.421 GiB` 不変、`PMode=Performance`、残留プロセス `0`
- **保存成果物**：[results/hip-i1-d-preaudit-20261129/](../../tools/evox2/experiments/hip-i/results/hip-i1-d-preaudit-20261129/SHA256SUMS)（`SHA256SUMS`: `804d169a33ea723ad0b9a9af3e62458fd2643913767fe0d5d04036998abe11b1`、ZIP: `HIP-I1-D-PREAUDIT-20261129.zip` SHA-256 `f8fee7929ee3f9b37bcbd24f1c737c5e4a13eba65d00061e371200060b1a4cff`）。ChatGPT 独立確認により `PRE_AUDIT_PASS / GO`。

---

## 3. HIP-I2：全 23 ケース実機直列 GPU 検証結果

- **run_id**：`hip-i1-c45b58c8249149d2bf7a59961d8ca3c4`
- **実行コマンド**：`python3 review/hip-i1-c1/run_hip_i_suite.py --execute --uma-confirmed-gb 96 --out-root review/hip-i1-runs`
- **総合判定 / 終了コード**：`overall_status=PASS` / `0`
- **実行時間・回数**：controller 全体 `267.715769` 秒（`2026-11-29T10:30:28.215713+00:00` 〜 `10:34:55.931482+00:00`）、子プロセス合計 `7.3790672` 秒（最短 `0.1327576` 秒、最長 `0.4344186` 秒）、SSH `24` 回、SCP `23` 回、失敗 `0` 回

### A. HIP-2 全 14 ケース（数値 13/13・非数値 1/1 PASS）

| # | Case ID | Kind | PID | 所要 (s) | 参照 SHA-256 / 経路診断 | Post Phys / Commit / Ded (GiB) |
|---|---|---|---:|---:|---|---|
| 1 | `1` | numerical | 7720 | 0.2700 | `d29a1e441ed6e8730a2bfeff0d79bdd63b3d438b1ec43a07b794fc4c4baae70a` | 24.973 / 8.990 / 0.421 |
| 2 | `1-NC` | numerical | 15020 | 0.2674 | `d29a1e441ed6e8730a2bfeff0d79bdd63b3d438b1ec43a07b794fc4c4baae70a` | 24.972 / 8.992 / 0.421 |
| 3 | `2` | numerical | 8060 | 0.2915 | `637b914bafc3774a6aa5d5c01b5b0d33c1ac7f796b021d9f66d88ad8be0e509f` | 24.967 / 8.996 / 0.421 |
| 4 | `2-C` | numerical | 15064 | 0.2815 | `637b914bafc3774a6aa5d5c01b5b0d33c1ac7f796b021d9f66d88ad8be0e509f` | 24.979 / 8.981 / 0.421 |
| 5 | `5` | numerical | 16292 | 0.3954 | `0978449fc6f46e694dcffa7841034c6a4d85da13766c20b55e37446f32597cbd` | 24.969 / 8.990 / 0.421 |
| 6 | `6` | numerical | 1908 | 0.3998 | `f4077833acd24673fb09faba35108abd645aea44cada551ce354484abc18e8c1` | 24.970 / 8.983 / 0.421 |
| 7 | `7` | numerical | 16072 | 0.3981 | `d3ab1c4678f9604738fc286adbe9ee181a9e0bd56f6a55e4fa8616f28d933c1e` | 24.980 / 8.975 / 0.421 |
| 8 | `8` | numerical | 14404 | 0.4143 | `3a2a7133f050237f341b99e09a71fc42011d60c7d9baacdac9a325c759a86ecb` | 24.974 / 8.979 / 0.421 |
| 9 | `9` | numerical | 3020 | 0.4186 | `9203115b655f0305deaad40823cf2920d8e33e3c2d6ef9ad9d45001ff9146414` | 24.970 / 8.987 / 0.421 |
| 10 | `9-Z` | numerical | 14908 | 0.2768 | `738c079dff6c9b77a0891ac42db1cabcab933a672b14aed8ecfcf94c0e77bb40` | 24.975 / 8.981 / 0.421 |
| 11 | `S-HC-CPU` | numerical | 15580 | 0.4189 | `f4077833...` / `activation=CPU->ROCm0, split_copy=1, ops=1, sgemms=1, max_rel_err=2.115e-06` | 24.965 / 8.986 / 0.421 |
| 12 | `S-HC-PIN-COPY` | numerical | 5836 | 0.4256 | `f4077833...` / `activation=ROCm_Host->ROCm0, split_copy=1, ops=1, sgemms=1, max_rel_err=2.115e-06` | 24.963 / 8.989 / 0.421 |
| 13 | `S-ID-PIN-COPY` | numerical | 13520 | 0.4344 | `3a2a7133...` / `ids=ROCm0, id_copy=1, observed_span=4104, observed_pitch=2048, ops=1, sgemms=2` | 24.966 / 8.983 / 0.421 |
| 14 | `S-HC-PIN-REJECT` | non_numerical | 4848 | 0.2820 | `backend=CPU, dst=ROCm_Host, hip_buft=0, hip_op=0, cpu_buft=1, cpu_op=1, alloc=1, compute=0` | 24.971 / 8.988 / 0.421 |

### B. HIP-3 全 9 ケース（数値 6/6・非数値 3/3 PASS）

| # | Case ID | Kind | PID | 所要 (s) | 参照 SHA-256 / 経路診断 | Post Phys / Commit / Ded (GiB) |
|---|---|---|---:|---:|---|---|
| 15 | `3` | numerical | 1220 | 0.2794 | `0693cf78b3b6fa966ecad22937900dbd21e390c00acba198f35d80cb9ebdc24a` / `index=ROCm0->ROCm0, split_copy=0, i_span=12, kernels=1` | 24.970 / 8.990 / 0.421 |
| 16 | `3-X` | numerical | 6716 | 0.2856 | `07fcc077e308a91928559cd1d834a26ec0d4de4053d0cb4db85cb2c1a8d86f26` / `index=ROCm0->ROCm0, split_copy=0, i_span=512, kernels=1` | 24.968 / 8.991 / 0.421 |
| 17 | `4` | numerical | 12172 | 0.2818 | `6e5a0a0fae91e6bcfe5744e327ecd6149b30aacb64a59132541e29a1b1f307df` / `index=ROCm0->ROCm0, w_off=73, i_off=0, i_span=12, kernels=1` | 24.963 / 8.993 / 0.421 |
| 18 | `4-V` | numerical | 10176 | 0.2843 | `6e5a0a0fae91e6bcfe5744e327ecd6149b30aacb64a59132541e29a1b1f307df` / `index=ROCm0->ROCm0, w_off=73, i_off=12, i_span=12, kernels=1` | 24.962 / 8.996 / 0.421 |
| 19 | `S-FP3-ID-CPU` | numerical | 2992 | 0.2860 | `6e5a0a0fae91e6bcfe5744e327ecd6149b30aacb64a59132541e29a1b1f307df` / `index=CPU->ROCm0, split_copy=1, w_off=73, i_off=12, kernels=1` | 24.971 / 8.985 / 0.421 |
| 20 | `S-FP3-ID-PIN` | numerical | 8756 | 0.2979 | `6e5a0a0fae91e6bcfe5744e327ecd6149b30aacb64a59132541e29a1b1f307df` / `index=ROCm_Host->ROCm0, split_copy=1, w_off=73, i_off=12, kernels=1` | 24.970 / 8.991 / 0.421 |
| 21 | `N-FP3-META` | non_numerical | 7616 | 0.1328 | `kind=metadata, probe=ROCm0, hip_op=0, compute=0, ops=0, kernels=0` | 24.951 / 9.002 / 0.421 |
| 22 | `N-FP3-BUF` | non_numerical | 11132 | 0.2707 | `kind=buffers, probe=ROCm0, hip_op=0, compute=0, ops=0, kernels=0` | 24.962 / 8.996 / 0.421 |
| 23 | `S-FP3-PIN-REJECT` | non_numerical | 16144 | 0.2864 | `kind=scheduler, backend=CPU, dst=ROCm_Host, hip_buft=0, hip_op=0, cpu_buft=1, cpu_op=1, alloc=1, compute=0` | 24.959 / 8.998 / 0.421 |

---

## 4. 安全監査・原ログ照合・ChatGPT 独立確認

- **実機資源・健全性（確定値）**：
  - 開始前物理空き RAM：`24.965850830078125 GiB`
  - ケース終了後物理空き RAM 範囲：`24.951499938964844` 〜 `24.97970962524414 GiB`（全ケース 16 GiB 以上）
  - ケース終了後 Commit 範囲：`8.974662780761719` 〜 `9.001655578613281 GiB`（上限 `127.64728164672852 GiB`）
  - WDDM Dedicated：`0.4213447570800781 GiB`（全ケース不変）
  - OS 起動時刻：`2026-11-28T02:39:40.0575102Z`（不変）、`SysId=70284`, `AppId=45182`、`PMode=Performance` 維持、新規重大イベント・残留プロセス全件 `0`
  - **実行中サンプル**：全 23 ケースが 0.13〜0.43 秒で終了したため 2 秒間隔サンプルは合計 `0` 件であり、**実行中ピークメモリは未計測**。1 GiB 安全停止閾値はオフライン mock で検証済みだが、今回の GPU 実行では発動していない。
- **原ログ回収・照合**：
  - 92 原ログ（23 ケース × `stdout.log`, `stderr.log`, `report.json`, `state.json`）を生バイトのまま回収し、遠隔 hash および `SHA256SUMS`（`6773d638b3fe70ee6fd5a0d9502246b5849eb1fd85ba44fc9d599a4f8d330b21`、全 121 ファイル）と一致。回収 `report.json` 再判定 `23/23 PASS`。
  - 独立レビュー用 ZIP：`HIP-I2-CUMULATIVE-VALIDATION-20261129.zip`（SHA-256: `7a160c169006e7244ddf44e5835743d6080eb30b371900bcc348cf53012efc12`）。
- **ChatGPT による独立結果確認（オフラインリプレイ検証）**：
  - HIP-I1-A/B・I1-C-1・I1-D・I2 の 4 ZIP の SHA-256、収録ファイル一覧（重複・欠落なし）、`SHA256SUMS` 全件（HIP-I2 の 121 ファイルすべて含む）一致を確認。
  - `audit-ssh.json` の `AUDIT_JSON` と `pre-audit.json`、固定情報（監督ツール・handoff・`conditions.json`）の一致を確認。
  - 修正版監督ツールの SSH/SCP 関数のみを記録済み SSH 応答・回収済み原ログ返却へ差し替えて `run_suite` をオフラインリプレイ実行し、pre-audit 再判定 `PASS`、HIP-2 `14/14`、HIP-3 `9/9`、numerical `19/19`、non_numerical `4/4`、原ログ `92/92` 一致、`report` `23/23` 再判定 `PASS`、PID/`ProcessStartUtc` 識別、再生成 `summary-final.json` / `conditions.json` / `summary-progress.json` の完全一致を確認。**独立判定：PASS**（記録済み成果物を対象としたオフライン検証であり、実機 SSH/SCP・GPU 演算は非実施）。

---

## 5. 未実施事項と次工程

以下は未実施であり、製品統合も行われていません。

- FAST 内部 host staging の直接 API 検証
- ROCmFP4 FAST PLE16 実モデルロード
- FP3 全 16 head の GPU 実配置
- FAST 重み全 50 個の実配置
- 4k 短文脈推論・長文脈検証
- ROCM-002 等の既存モデル回帰
- HIP-4 高速化・製品統合

次工程は **HIP-I3-A（実モデルロード・配置確認・メモリ予算の設計）** とする。
