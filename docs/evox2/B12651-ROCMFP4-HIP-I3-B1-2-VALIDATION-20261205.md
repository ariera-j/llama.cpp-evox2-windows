# HIP-I3-B1-2〜B1-2E-E 累積検証記録：ROCmFP4 FAST PLE16 HIP 診断・実モデルロード・初回性能計測（2026-12-05）

本記録は、EVO-X2（Windows 11 / 96 GiB UMA / AMD Radeon 8060S `gfx1151` / TheRock 10.0.0）上で実施した **HIP-I3-B1-2A-R1 〜 B1-2E-E** の累積検証成果を整理した中間チェックポイントである。  
**実モデルロード・全テンソル GPU 配置・初回推論・32k/64k 計測・旧 IQ3 対照計測は成立したが、性能最適化および製品統合は未完了であり、製品採用済み・C3 監督公式 PASS・全安全条件検証済みとはみなさない。**

- **基準ソース**:
  - HIP-2/3 移植済み累積 base: `ce6ce3646d7da98b028447b8f42697c78f26f897`（`C:\llama-build\automation\w68`）
  - 固定製品ブランチ: `a650d641ee99198543697e1e3913c593059721f7`（本検証では未変更・未統合、FAST PLE16 対応を仮定しない）
  - 文書・ツール正本起点: `9789d94975fea9dc849b97366a1d8f1004d13a95`（C3-E 保存済み `main`）
- **関連文書**:
  - [HIP-I3-C3 累積検証記録](B12651-ROCMFP4-HIP-I3-C3-VALIDATION-20261204.md)
  - [ROCmFP4 FAST PLE16 HIP 性能調査引き継ぎ](ROCMFP4-FAST-PLE16-HIP-PERFORMANCE-HANDOFF-20261205.md)
  - [AI エージェント評価記録（第33節追記）](AI-AGENT-EVALUATION-20261127.md#33-hip-i3-c3-eb1-2e-e-のエージェント評価失敗記録2026-12-042026-12-05)
  - [実験ツール・成果物一覧](../../tools/evox2/experiments/hip-i3/README.md)

---

## 1. 工程別判定一覧（PASS / FAIL / HOLD / 未検証の区別）

| 工程 | 対象 | 公式 / 独立判定 | 備考・限定事項 |
|---|---|---|---|
| **B1-2A-R1** | 既存 B1-1 診断ビルド試行 | **HOLD** | ROCm device library (`HIP_DEVICE_LIB_PATH`) 等ビルド環境不足で失敗 |
| **B1-2 / B1-2A-R2** | TheRock GPU 識別 API 互換修正 + 分離診断ビルド | **PASS**（ビルド完了まで） | `ce6ce3646` + `hip-i3b1-2.patch`、B1-2 オフラインテスト通過、`evox2-model-load-diag.exe` 生成 |
| **B1-2B** | 実行前適格化・B1-2 監督接続候補 | **PASS / HOLD** | DXGI 識別・D3D12 node=1・6バイナリ pin 成立。HIP DLL ロードと probe ガード未成立で限定 GPU 試験保留 |
| **B1-2C** | HIP runtime API 実測・64 MiB 限定 GPU probe 単発 | **PASS** | `amdhip64_7.dll` 等解決、64 MiB GPU 割当・解放・イベント差分正常 |
| **B1-2D-A** | 195 pin・メモリ契約・B-5 監督候補実装 (overlay) | **PASS**（レビュー採用） | `B5-to-B1-2D-A.patch` による差分 overlay、オフラインテスト全通過 |
| **B1-2D-B** | B-5 監督下 64 MiB 限定 GPU + PID GPU 監視 | **PASS** | `LIMITED_GPU_PASS`、WDDM PID Dedicated/Shared 監視・回復成立 |
| **B1-2E-A** | 実モデル load-only 用 driver/監督差分 (overlay) | **CONDITIONAL GO** | `model` 既定 `exit 3 / HOLD` 維持、別承認用 `model-experiment` 導入 |
| **B1-2E-B1** | 実モデル用隔離ビルド・現 boot (`71535`) 再適格化・195 pin | **CONDITIONAL GO** | `evox2-model-load-diag.exe` (`54978090...`)、rocBLAS 150 個別 pin 含む全 195 pin 成立 |
| **B1-2E-B2** | ROCmFP4 FAST PLE16 実モデル load-only (1回) | **公式 `FAIL / HOLD`**（配置 `PLACEMENT_PASS`） | モデルロード・配置・解放・全8プロセス `code=0` 完了。postflight 111.5s 後の ADLX 行82 (+35 ms、許容 34 ms を 1 ms 超過) および独立レビュー RAM 回復未達 (`+589.0 MiB`) により公式リプレイ `FAIL / HOLD` 維持 |
| **B1-2E-C** | 短時間推論 (1回, `ctx=2048`, `w68/build-h3n`) | **PASS**（標準経路） | `Status: OK`, PP `21.20` / TG `11.69 tok/s`（C3 監督公式 PASS とは別。補助スクリプト後処理ハングあり・回収済み） |
| **B1-2E-D** | 32k / 64k 長文速度計測 (`Invoke-BenchmarkMatrix.ps1`) | **PASS**（標準経路） | 32k PP `247.89` / TG `10.74 tok/s`、64k PP `235.61` / TG `10.05 tok/s`、前後回復正常 |
| **B1-2E-E** | 旧 IQ3 (`UnslothOriginal`) 32k 対照計測 | **速度 PASS / 安全床逸脱** | PP `495.25` (対旧比 `98.59%`) / TG `24.88 tok/s` (対旧比 `97.88%`)。ただし `CPU 27,963 MiB` ロード中に空き RAM `< 4 GiB` が 79 サンプル発生（下記第4節） |
| **未検証** | — | **未検証** | 1) 厳密 `model` コマンド (`exit 3 / HOLD` 解除)、2) 物理/runtime 増分上界の確定、3) 推論時の C3 監督統合、4) HIP 最適化と製品 `a650d641...` 統合、5) 実行中 4 GiB 床による自動強制停止 |

---

## 2. 技術要素ごとの検証結果

### 2.1 HIP-2/3 移植・B1-2 互換修正・ビルド条件

- **HIP-2/3 移植との関係**: `ce6ce3646` (`w68`) に移植された ROCmFP4 FAST (`q4_0_rocmfp4_fast`) および PLE16 (`q3_0_rocmfpx`) 実装を前提とし、B1-1 診断ドライバを TheRock 10.0.0 (`hipDeviceGetUuid` / `hipGetDeviceProperties` 互換修正) 向けに限定修正したものが `hip-i3b1-2.patch` である（`diagnostics/hip-i3b1-2/`）。
- **成功済みビルド条件（B1-2A-R2 / B1-2E-B1）**:
  - `HIP_DEVICE_LIB_PATH` 等の TheRock 10.0.0 device library 環境変数・VS2022 x64 + AMD Clang 23.0.0 (`gfx1151`) 構成を再利用し、C++ リビルドやり直し 0 回で隔離ビルドを完了。
- **HIP runtime API・DLL 適格化・64 MiB 限定 GPU 試験（B1-2B〜B1-2D-B）**:
  - `amdhip64_7.dll` / `ggml-hip.dll` / `rocBLAS` (`150` 個別 pin を含む全 `195` pin) のハッシュ・依存解決を確認。
  - DXGI (`luid_0x00000000_0x0000d862`, `BDF=0000:c5:00.0`, `D3D12 node_count=1`) と `ro_gpu_qual_probe_r2`・`evox2_limited_gpu_probe_r2` で 64 MiB 限定 GPU 割当・解放を実証。
  - B-5 監督に `B5-to-B1-2D-A.patch` を適用した B1-2D-B で PID WDDM GPU (`Dedicated/Shared`) 監視付き `LIMITED_GPU_PASS` を達成。

### 2.2 実モデル `load-only`（B1-2E-B2）と配置証明

- **モデル**: `C:\llama\models\agentionai\Qwen3.8-Flash-Next-ROCmFP4-FAST-v2-ple16.gguf`（`93,484,237,760 B`, SHA-256 `552a7a162f6a620c3aa0850d070086bc2b95094e0a4e8b860694c7f212cb59d8`）
- **限定契約**: `evox2-uma96-load-only-v1`（`profile: model-experiment`, `scope: model-load-experiment`）。厳密 `model` プロファイルは `exit 3 / HOLD` を維持し、物理増分上界・runtime 内部増分上界は未確定のまま `UINT64_MAX` / `null` 境界としている。
- **実測・配置監査（`RunId: 19a0a5b28bab254285d29d2879621e2a`）**:
  - `audit_model_driver` 個別再評価: **`PLACEMENT_PASS`**（`errors: []`）。
  - 全 **1,239 テンソル** 一致: `ROCm0` **1,238 テンソル**（固定アリーナ `92,951,820,544 B`, `hip.device_memory=true`, `managed=false`, `FAST 50件`, `FP3 16件`）、`CPU` **1 テンソル**（`token_embd.weight`, `521,472,000 B`）、`CPU_Mapped` **0 件**。
  - 時間・リソース: arena 確保 `1.906 s`、テンソル読込 `43.359 s`、driver 起動〜終了 `46.328 s`、ADLX 最大 VRAM `89,422 MB`（終了 `365 MB` 復帰）、最小空き物理 RAM `23.437 GiB`、最小空き Commit `31.053 GiB`、全8プロセス `exit 0`、named event 解放。
- **公式リプレイ `FAIL / HOLD` 維持理由**:
  1. 子プロセス終了 111.5 秒後の postflight 待機中、ADLX 行82（`adlx_timestamp_ms=5794410`, `received_ms=5794375`, `+35 ms`）で片側許容 `34 ms` を `1 ms` 超過（`future monitor capture`）。
  2. ChatGPT 独立レビューによる `monitor-evidence.jsonl` 個別 `recovery_status()` 適用で、最終 RAM サンプルが pre baseline 比使用 RAM `+589.0 MiB`・Commit `+88.43 MiB`（許容 `128 MiB` 超過、`final_recovery=false`, `sustained_recovery=false`）を確認（後続の B1-2E-C 開始前には `-475 MiB` へ回復済み）。

---

## 3. 性能計測サマリ（B1-2E-C / B1-2E-D / B1-2E-E）

使用バイナリはすべて **`C:\llama-build\automation\w68\build-h3n\bin\Release\llama-cli.exe`**（`b12705`, `ce6ce3646`, SHA-256 `aeb4a42e...`）、条件は `ROCm0`, `UMA96GB`, `P-MODE Performance`, `ngl=999`, `ncmoe=0`, `t=4`, `tb=4`, `b=2048`, `ub=1024`, `fa=auto`, `KV f16`, `MTP OFF`, `--load-mode none`, `--ctx-checkpoints 0`（C のみ既定）, `--no-host`, `-s 42`, `--temp 0.2`, `warmup ON`。

| 計測 (RunId 末尾) | モデル | Context / 実 Prompt / 生成 | PP (tok/s) | TG (tok/s) | VRAM 最大 (MB) | 空き RAM 最小 (GiB) | 終了回復 / イベント |
|---|---|---|---:|---:|---:|---:|---|
| **B1-2E-C** (`6f85b6143a35`) | `ROCmFP4-FAST v2 PLE16` | `2048` / `27` / `32` | `21.20` *(※)* | `11.69` | `90,152` | `23.629` | 回復 OK / 異常 0 |
| **B1-2E-D 32k** (`3d563c61b6e7`) | `ROCmFP4-FAST v2 PLE16` | `32768` / `29,557` / `614` | **`247.89`** | **`10.74`** | `91,222` | `24.914` | 回復 OK / 異常 0 |
| **B1-2E-D 64k** (`8c9c14f5147d`) | `ROCmFP4-FAST v2 PLE16` | `65536` / `61,789` / `534` | **`235.61`** | **`10.05`** | `92,200` | `24.785` | 回復 OK / 異常 0 |
| **B1-2E-E 32k** (`560001919e54`) | `UnslothOriginal` (旧3シャード) | `32768` / `29,557` / `580` | **`495.25`** | **`24.88`** | `52,628` | **`0.004`** *(※第4節)* | 回復 OK / 異常 0 |
| *(参考)* **B12651 32k ROCm** (`b12662`) | `UnslothOriginal` | `32768` / `29,557` / `256` | `502.35` | `25.42` | `52,778` | `25.247` (`UMA64GB`) | mmap / temp 0 |
| *(参考)* **R5 32k Vulkan** (`b11588`) | `ROCmFP4-FAST v2 PLE16` | `32768` / `29,557` / `512` | `422.08` | `27.18` | — | — | Vulkan0 / temp 0 |
| *(参考)* **R5 64k Vulkan** (`b11561`) | `ROCmFP4-FAST v2 PLE16` | `65536` / `61,789` / `512` | `277.50` | `26.12` | — | — | Vulkan0 / temp 0 |

*(※) 短時間推論 (27 tokens) の PP 値は長文 PP の性能評価には用いない。*

- **3者比較（32k）**:
  - 今回の旧 IQ3 / `w68` は過去基準 (`502.35 / 25.42 tok/s`) 比で **PP `98.59%` / TG `97.88%`**（暫定 `95%` 基準達成）。既存 HIP 基盤全体の大幅な回帰を示す結果ではない（ただし UMA・ビルド・`load-mode`・`temp`・生成上限が異なる単発比較であり、全条件での回帰なしを証明するものではない）。
  - 同一 `w68/build-h3n` 上の `ROCmFP4 FAST PLE16` は、旧 IQ3 対比で **PP `50.05%` / TG `43.17%`** に留まり、ボトルネックが FAST PLE16 経路側に存在することが確認された。

---

## 4. 旧 IQ3 計測（B1-2E-E）の重要な安全条件逸脱

B1-2E-E は `Status: OK` / `ExitCode: 0` で正常終了し、終了後は物理 RAM `28.404 GiB`（postcheck `28.087 GiB`）・ADLX VRAM `392 MB`・残留/重大イベント 0 へ回復した。  
しかし、**`UMA96GB`（OS 物理 RAM `31.647 GiB`）・`--load-mode none` 条件では `UnslothOriginal` の `CPU model buffer` が `27,963.27 MiB` を占有したため、ロード中に物理 RAM が著しく逼迫した。**

- ChatGPT による原 `ram-detail.csv`（599行）確認結果：
  - 最小 `AvailableRAMBytes` = **`4,575,232 B`**（**`4.36328125 MiB`**）
  - 空き RAM `4 GiB` 未満のサンプル: **79 件**
  - 該当時刻範囲: `04:17:55.7890707Z` 〜 `04:18:17.1144745Z`（範囲約 `21.325 s`。全区間連続して `4 GiB` 未満だったとは断定しない）
  - 最小空き Commit: `38.523 GiB`
- 標準計測経路（`Invoke-BenchmarkMatrix.ps1` / `Measure-LlamaCli.ps1`）には **実行中の 4 GiB 床による自動強制停止が未実装** である。速度計測 PASS と安全床逸脱を区別して記録し、`UMA96GB / --load-mode none` での旧 IQ3 無人再計測は当面行わない（将来の再試験は `UMA64GB` や `mmap` 使用の成功済み条件を候補とする）。

---

## 5. 参照入力アーカイブ一覧（全 12 ZIP・外部/内部 SHA-256 照合済み）

| 工程 | アーカイブ名 | 外部 ZIP SHA-256 |
|---|---|---|
| B1-2A-R1 | `HIP-I3-B1-2A-R1-BUILD-20261204.zip` | `520d8e4f01679ed3cf23f32a4822879bf62e6dc421f7504ed2414766d5fb8226` |
| B1-2 / A-R2 | `HIP-I3-B1-2-AND-B1-2A-R2-BUILD-20261204.zip` | `93c646cacb265cd433a09fa405de9a3b04ee4a482e1adb711003b0f06a2b960c` |
| B1-2B | `HIP-I3-B1-2B-QUALIFICATION-20261204.zip` | `2176d14a0ef225ad26477dd9a942bc1ebace92e5b56a311e66470c182fac7899` |
| B1-2C | `HIP-I3-B1-2C-LIMITED-GPU-VALIDATION-20261204.zip` | `068706ca4b14b8e7bcfd36e1afd434e7a1473699084c89dd883b8dcf194b0bce` |
| B1-2D-A | `HIP-I3-B1-2D-A-MEMORY-AND-SUPERVISOR-REVIEW-20261204.zip` | `c520ff07bdcd12ffe16f3e2621e9882587b665630f0ff5feba3874dc7602cbb0a` |
| B1-2D-B | `HIP-I3-B1-2D-B-LIVE-LIMITED-GPU-VALIDATION-20261204.zip` | `204395333aabe0ea87e1066162a865be80ef50cbd76131ccb493ec71eec3a91e` |
| B1-2E-A | `HIP-I3-B1-2E-A-MODEL-LOAD-REVIEW-20261205.zip` | `eb666a94f9bf7f7aaf731615fd1400fa3e768ebe9f2639cd82c074360db9389b` |
| B1-2E-B1 | `HIP-I3-B1-2E-B1-MODEL-LOAD-PREPARATION-20261205.zip` | `4754515d36b2a310c1cd981dec194c15cc84bdee48c6cca1be39b31a80cebf4f` |
| B1-2E-B2 | `HIP-I3-B1-2E-B2-MODEL-LOAD-VALIDATION-20261205.zip` | `2807f6249ebd6ae36c7c6c4b85b48bc115277f9675fe7f9ef58019d55a23e241` |
| B1-2E-C | `HIP-I3-B1-2E-C-SHORT-INFERENCE-20261205.zip` | `b4f1288b5480050ad5b91084322dc62472a98b08b1a4a552d52dc749135e05bc` |
| B1-2E-D | `HIP-I3-B1-2E-D-32K-64K-BENCHMARK-20261205.zip` | `8ea5266ec2ae6154a0bcd936266b53252af2c5e72bbd364f71f25f87c3500789` |
| B1-2E-E | `HIP-I3-B1-2E-E-OLD-IQ3-32K-CONTROL-20261205.zip` | `c8e693690f49566f521b572950a92c7888ea72bb12ea64141d5d5ec9eac75504` |
