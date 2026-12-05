# HIP-I3-B1-2E-D：ROCmFP4 FAST PLE16 32k / 64k 初回速度計測レポート

- **実施日**: 2026-12-05 (JST)
- **担当エージェント**: Gemini 4 Hydrogen Medium (Antigravity)
- **ローカル参照リポジトリ (`rules-main`) HEAD**: `9789d94975fea9dc849b97366a1d8f1004d13a95`
- **実行ツール**: `Invoke-BenchmarkMatrix.ps1`（`Measure-LlamaCli.ps1` 経由、新規専用 `LogRoot = C:\llama-build\_logs\codex\b12ed-32k-64k`）
- **対象モデル**: `C:\llama\models\agentionai\Qwen3.8-Flash-Next-ROCmFP4-FAST-v2-ple16.gguf`
  - Size: `93,484,237,760 B`, `mtime_filetime: 134331204908906089`（B2 実測 SHA-256 `552a7a162f6a620c3aa0850d070086bc2b95094e0a4e8b860694c7f212cb59d8` と同一確認済み）
- **使用バイナリ**: `C:\llama-build\automation\w68\build-h3n\bin\Release\llama-cli.exe`
  - `b12705`, commit `ce6ce3646d7da98b028447b8f42697c78f26f897`（`Dirty = False`, Clang `23.0.0`, `llama-cli.exe` SHA-256: `aeb4a42e8f35c8139a3845d6deae5e97fa2e5297819f5a073db632adc902d36d`、製品 `a650d641...` と完全分離）

---

## 1. 総合判定

- **32k (`ctx=32768`) 単発計測**: **PASS（`Status: OK`, `ExitCode: 0`, `PP: 247.89 tok/s`, `TG: 10.74 tok/s`）**
- **64k (`ctx=65536`) 単発計測**: **PASS（`Status: OK`, `ExitCode: 0`, `PP: 235.61 tok/s`, `TG: 10.05 tok/s`）**
- **C3 監督公式判定との区別**: 本計測は標準ベンチマーク経路（`Invoke-BenchmarkMatrix.ps1`）による長文性能計測であり、C3 監督の公式 PASS ではない。B2 の C3 公式 `FAIL / HOLD` 記録は未変更のまま維持している。

---

## 2. 実行前健全性・回復確認および安全ゲートの担保範囲

### 2.1 実行前確認（`b12ed_precheck.json`）

| 項目 | 実測値 | 判定 |
|---|---|---|
| 同一 boot | `boot_record_id = 71535`, `boot_start_filetime = 134409030025000000` | GO |
| GPU 識別 | `LUID = luid_0x00000000_0x0000d862`, `BDF = 0000:c5:00.0` | GO |
| P-MODE | `ProbeSucceeded: true`, `Mode: "Performance"`, `MethodId: 2` | GO |
| RAM / Commit 回復（4サンプル・3秒） | Available `[27.609, 27.611, 27.611, 27.610] GiB`（≥16 GiB）、Commit `[7.513, 7.511, 7.511, 7.510] GiB` | GO |
| ADLX / WDDM GPU | ADLX 4サンプル `rc=0`（VRAM `393 MB`）、WDDM Dedicated `393.2 MiB` / Shared `66.5 MiB` | GO |
| 競合・残留プロセス | `0` 件 | GO |
| 新規イベント差分（C 後） | System `0` 件、App `2` 件（`Security-SPP` 情報のみ） | GO |

### 2.2 安全条件の担保範囲（既存実装に基づく事実）

- **開始・終了ゲート（強制停止あり）**: `Invoke-BenchmarkMatrix.ps1` の `Settings.SafetyGate`（`MinimumAvailableGiB = 16`, `PMode = 'Performance'`, `MaxCommitGrowthGiB = 4`, `MaxGpuGrowthGiB = 4`）により、各 run 前後で空き RAM・Commit 回復・GPU Dedicated 回復・残留プロセス・P-MODE を実測検査した（32k/64k とも `matrix-safety-checks.json` 全項目 `Issue: null`）。
- **タイムアウト**: `RamDetailTimeoutSeconds = 3600` を設定。
- **実行中の 4 GiB RAM / Commit 床**: 既存 `Measure-LlamaCli.ps1` / `Invoke-BenchmarkMatrix.ps1` には実行中 4 GiB 未満で `llama-cli.exe` を自動強制終了する機能は未実装であるため、**250 ms (`RamDetail`) および 2 秒 (`resources.csv`) の連続監視・事後検査で担保**した（実測最小値は 32k で空き RAM `24.914 GiB`・空き Commit `28.306 GiB`、64k で空き RAM `24.785 GiB`・空き Commit `27.256 GiB` であり、4 GiB 床を大幅に上回った）。

---

## 3. 計測条件・互換設定の明記

- **PlanOnly 事前確認**: `Invoke-BenchmarkMatrix.ps1 -Plan ... -LocalConfig ... -PlanOnly` にて `M001 (32k)` / `M002 (64k)` の2件展開を確認（`rc = 0`）。
- **共通パラメータ**: `-ngl 999 -ncmoe 0 -t 4 -tb 4 -b 2048 -ub 1024 -fa auto -ctk f16 -ctv f16 -fit off --cache-ram 0 --temp 0.2 --top-p 0.8 --reasoning off --jinja --single-turn --spec-type none -n 1024 --load-mode none --no-host -s 42 -dev ROCm0`（warmup ON 既定）
- **旧 `qwen38-common005-rocm-longctx.psd1` との互換設定差異**:
  - 旧設定の `'--ctx-checkpoints', '0t'` は、現バイナリ `b12705` の `--help`（`-ctxcp, --ctx-checkpoints N`：整数 `N` 指定、既定 `32`）および過去 `UPSTREAM-B12651-32K-PP-TG-TRIAL-20261124.md` の実コマンドに合わせ、**`--ctx-checkpoints 0`** を指定した（`stderr.log` で `context checkpoints disabled` を確認）。
  - 旧 `--no-mmap` の代わりに現 `--help` の **`--load-mode none`** を使用した。

---

## 4. 32k / 64k 実測結果サマリ（Section 7）

| 項目 | 32k (`M001`) | 64k (`M001` via `-OnlyCase 64k`) |
|---|---|---|
| **RunId** | `20261205-122317-823-cli-rocm-b12705-ctx32768-3d563c61b6e7` | `20261205-124302-984-cli-rocm-b12705-ctx65536-8c9c14f5147d` |
| **Status / ExitCode** | **`OK` / `0`** | **`OK` / `0`** |
| **入力ファイル / SHA-256** | `nlp-survey-ch3-d3-b1.txt` (`145,547 B`)<br>`1709ebfd6f2e005d94af03fe7029e8d4d87f66ba1a22a226d9f63da6a003b601` | `nlp-survey-ch3-d7-b1.txt` (`304,931 B`)<br>`2c06456c13b9b2b60292742bbff116d234805bfe88ce5765a83721c3ce2d4751` |
| **Context (`requested / actual`)** | `32768 / 32768`（切り捨て `truncated = 0`） | `65536 / 65536`（切り捨て `truncated = 0`） |
| **実 Prompt tokens / 生成 tokens** | `29,557` / `614`（EOS 自然停止） | `61,789` / `534`（EOS 自然停止） |
| **PP 速度 / 時間** | **`247.89 tok/s`**（`119,235.21 ms`, `4.03 ms/tok`） | **`235.61 tok/s`**（`262,256.59 ms`, `4.24 ms/tok`） |
| **TG 速度 / 時間** | **`10.74 tok/s`**（`57,059.72 ms`, `93.08 ms/tok`） | **`10.05 tok/s`**（`53,039.53 ms`, `99.51 ms/tok`） |
| **モデルロード時間（`load_tensors`〜`llama_context`）** | 約 `45.36 s`（`0.00.425` → `0.45.783`） | 約 `46.04 s`（`0.00.410` → `0.46.449`） |
| **ラッパー総所要時間 (`DurationMinutes`)** | `4.052 min`（Matrix `5.533 min`） | `6.385 min`（Matrix `7.864 min`） |
| **出力正常性 / NaN / HIP エラー** | 正常な日本語要約・NaN/HIP エラー 0 件 | 正常な日本語要約・NaN/HIP エラー 0 件 |
| **GPU offload** | `49/49 layers`（`ROCm0` `88,645.76 MiB` + `CPU` `497.31 MiB`） | `49/49 layers`（`ROCm0` `88,645.76 MiB` + `CPU` `497.31 MiB`） |
| **KV / RS / Compute バッファ (`stderr.log`)** | KV `768.00 + 192.00 = 960.00 MiB`, RS `112.57 MiB`<br>`ROCm0` compute `436.88 MiB`<br>`ROCm_Host` compute 予定 `56.72` / 解放時 `435.07 MiB`（警告あり） | KV `1,536.00 + 384.00 = 1,920.00 MiB`, RS `112.57 MiB`<br>`ROCm0` compute `453.62 MiB`<br>`ROCm_Host` compute 予定 `73.19` / 解放時 `435.07 MiB`（警告あり） |
| **`ROCm0` breakdown (`free / self / unaccounted`)** | `18,782 / 90,155 / 1,518 MiB`（計 `110,456`） | `17,789 / 91,131 / 1,534 MiB`（計 `110,456`） |
| **ADLX VRAM (`min -> max -> last`)** | `393 → 91,222 → 393 MB`（`WithinTolerance`） | `392 → 92,200 → 392 MB`（`WithinTolerance`） |
| **ADLX クロック / 温度 / 電力（全体最大 / 高負荷平均）** | コア最大 `2,900`（≥70%平均 `2,717.3 MHz`）<br>VRAM 最大 `1,000`（≥70%平均 `976.3 MHz`）<br>温度最大 `71.0 °C` / 電力最大 `111.0 W` | コア最大 `2,900`（≥80%平均 `2,794.3 MHz`）<br>VRAM 最大 `1,000`（≥80%平均 `974.4 MHz`）<br>温度最大 `82.0 °C` / 電力最大 `120.0 W` |
| **WDDM PID GPU (`resources.csv`)** | Dedicated 最大 `88.700 GiB` / Shared 最大 `0.569 GiB` / NonLocal `0`（全行 `Complete`） | Dedicated 最大 `89.656 GiB` / Shared 最大 `0.585 GiB` / NonLocal `0`（134/144 `Complete`, 10 `Partial`） |
| **物理 RAM 最小空き / 最大 Commit (`RamDetail`)** | 空き最小 `24.914 GiB` → 終了 `27.338 GiB` (`WithinTolerance`)<br>Commit 最大 `99.341 GiB`（空き最小 `28.306 GiB`）→ 終了 `7.861 GiB` | 空き最小 `24.785 GiB` → 終了 `26.907 GiB` (`WithinTolerance`)<br>Commit 最大 `100.391 GiB`（空き最小 `27.256 GiB`）→ 終了 `7.891 GiB` |
| **P-MODE (`Start / Finish / Warnings`)** | `Performance / Performance / 0` | `Performance / Performance / 0` |

- **64k 終了後健全性 (`b12ed_postcheck.json`)**: P-MODE `Performance`、空き RAM `27.02 GiB`、Commit `7.80 GiB`、WDDM Dedicated `392.5 MiB` / Shared `68.5 MiB`、残留プロセス `0` 件、System/App 新規イベントはすべて `レベル = 情報`（Hyper-V Default Switch / Wi-Fi / Security-SPP）のみで GPU/WHEA/BugCheck/WER 異常 **0 件**。

---

## 5. 過去 32k / 64k 比較データとの対照（条件差異を明記）

以下は同一入力コーパス（`nlp-survey-ch3-d3-b1.txt` `29,557 tok` / `d7-b1.txt` `61,789 tok`、`b=2048/ub=1024`, `FA=auto`, `KV=f16`, `MTP=OFF`）を用いた過去記録との参考対照である。**モデル量子化・バックエンド・バイナリ版・生成数・`--temp`・`--load-mode` が異なるため、同条件比較ではない。**

| 計測 | モデル / バックエンド / バイナリ | 条件差異 | 32k PP / TG (tok/s) | 64k PP / TG (tok/s) |
|---|---|---|---:|---:|
| **本計測 (B1-2E-D)** | `ROCmFP4-FAST v2 PLE16` / **`ROCm0`** / `w68/build-h3n b12705` | `-n 1024`, `--temp 0.2`, `--load-mode none`, `--ctx-checkpoints 0` | **`247.89` / `10.74`** | **`235.61` / `10.05`** |
| **B12651 32k 試行** (`UPSTREAM-B12651-32K-PP-TG-TRIAL-20261124.md`) | `UnslothOriginal` 旧3シャード (`UD-IQ3_XXS`) / **`ROCm0`** / `b12662` | 別モデル・mmap・`-n 256`, `--temp 0`, `--ctx-checkpoints 0` | `502.35` / `25.42` | — |
| **R5 同一バイナリ比較** (`R5-ROCMFP4-VS-UNSLOTH-SAME-BINARY-20261022.md`) | `ROCmFP4-FAST v2 PLE16` / **`Vulkan0`** / `b11561 / b11588` | **別バックエンド (`Vulkan0`)**・`-n 512`, `--temp 0`, R5 Stage-5 最適化 | `422.08` / `27.18` (2 run 平均) | `277.50` / `26.12` (2 run 平均) |

**所見**:
- `w68/build-h3n`（HIP 移植版）上で `ROCmFP4-FAST v2 PLE16` は 32k / 64k ともに全49層 GPU オフロード・破損なし日本語生成・完全メモリ回復を達成した。
- 一方で、現時点の ROCm0 側速度（PP `247.89` / `235.61 tok/s`、TG `10.74` / `10.05 tok/s`）は Vulkan0 Stage-5 や `UnslothOriginal` ROCm より遅く、今後の独立レビュー後に HIP 側プロファイリング／カーネル最適化（例：ROCmFP4 FAST / PLE16 の PP/TG ボトルネック解析）へ進むための明確なベースラインとなった。
