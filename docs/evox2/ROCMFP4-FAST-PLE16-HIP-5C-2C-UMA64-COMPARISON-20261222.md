# HIP-5C UMA64GB 有人計測（B08 Original・B04/B05）および実機調査安全性記録（2026-12-22）

- **記録日**: `2026-12-22` JST（計測実施日: `2026-12-21` JST）
- **対象リポジトリ / ブランチ**: `llama.cpp-evox2-windows` `main`
- **実行バイナリ**: `C:\llama-build\automation\w74\build-rm\bin\Release\llama-cli.exe`（Build `12700`, Commit `4a71c0f10`, `ROCm0`）
- **集計 TSV**: [uma64-runs-summary.tsv](../../tools/evox2/experiments/hip-5/uma64-save-20261222/uma64-runs-summary.tsv) · [uma64-vs-uma96-comparison.tsv](../../tools/evox2/experiments/hip-5/uma64-save-20261222/uma64-vs-uma96-comparison.tsv)
- **比較基準（UMA96）**: [E2C2 確定記録](ROCMFP4-FAST-PLE16-HIP-5C-2C-E2C2-FINAL-20261220.md)
- **注記**: 本計測は各条件 1 回のローカル有人計測であり、正式自動計測 PASS とは区別する。Qwen4 の計測結果は別リポジトリの実験であり、本記録には混在させない。

---

## 1. エグゼクティブサマリー

1. **B08 Original UMA64（`load_mode = mmap`）**:
   - 初回（`20261221-220458-282`）は異常メモリ消費中の残留 PowerShell（PID `7448`）と競合した参考計測（開始前空き RAM `28.490 GiB`、最小 `0.1882 GiB`、PP `49.91` / TG `27.33 tok/s`、`SystemRecovery=AboveTolerance`）。
   - 再計測（`20261221-222130-293`）は PID `7448` 終了後に同一条件で実施し、開始前空き RAM `57.691 GiB`、最小 `7.7872 GiB`、最大 commit `61.739 GiB`、所要 `47.808` 秒、PP `61.39` / TG `28.21 tok/s`、ExitCode `0`、`SystemRecovery=WithinTolerance`、GPU 回復 `WithinTolerance` を確認。
   - **配置非干渉と安全性の分離**: `w74` 候補バイナリ（MMQ 変更を含む、`GGML_HIP_FAST_PP_MMQ=0`）でも実効 `mmap`・GPU `49/49` 層・Original PLE CPU 配置（`CPU_Mapped model buffer size = 27465.95 MiB`）・推論正常終了が維持された。ただし再計測でも最小空き RAM が `16 GiB` を下回ったため **正式自動計測 PASS とは扱わない**。また `UMA96GB` 環境での Original 計測は推奨しない。
2. **B04 / B05 UMA64 vs E2C2 UMA96（`load_mode = none`, `ctx=65536`）**:
   - **MMQ 高速化効果は UMA64 でも維持**: B04 PP `165.47 -> 280.81 tok/s`（`+69.70%`, `1.6970x`）、B05 PP `96.72 -> 132.32 tok/s`（`+36.81%`, `1.3681x`）。TG への悪影響なし（`+0.23%` / `+0.45%`）。
   - **UMA64 での絶対性能低下**: UMA96 比で PP `-18.97%`〜`-32.88%`、TG `-42.59%`〜`-58.05%`。UMA64 では専用 GPU メモリ（約 `63.8 GiB`）を超えた約 `27.2`〜`30.2 GiB` が `Shared GPU Memory`（Adapter Shared）へ溢れており有力な低下要因仮説だが、実効帯域・ページ移動等は未計測。また UMA64 の 4 run すべてで高負荷 ADLX 平均電力が `89.1`〜`93.3 W`（`Balanced-like` 分類・`PMODE_ADLX_POWER_MISMATCH` 警告、UMA96 は `107.0`〜`118.0 W`）となっており、電力分類差も交絡要因候補として残る。
3. **残留 PowerShell 異常メモリ消費事例と実機調査安全性改善（`M-19`）**:
   - 2026-12-21 の B08 過去ログ調査中に `powershell.exe`（PID `7448`, 親 PID `8580` `cmd.exe`）が WS `28.418449 GiB` / Private `43.244728 GiB` / CPU 時間 `2420.265625` 秒まで膨張。`resources.csv` は `7,615 bytes` であり単純な大容量 CSV 展開とは断定できないが、詳細原因は未特定（再現実験は未実施）。
   - 再発防止策として実機調査コマンド安全性改善を優先度 A のバックログ項目 **`M-19`** として登録し、次工程順序を **`M-19` -> `M-01` -> `M-02` -> `M-03`** とした。

---

## 2. B08 Original UMA64 生ログ照合結果

対象モデル: `Qwen3.8-Flash-Next-UD-IQ3_XXS`（3 シャード、`--ctx-size 4096`、`--load-mode mmap`、`GGML_HIP_FAST_PP_MMQ=0`、`GGML_HIP_FAST_TG_DIRECT_DOT=0`）。

| 項目 | 初回 (`20261221-220458-282`) | 再計測 (`20261221-222130-293`) | 抽出根拠 |
|---|---|---|---|
| Run ID | `20261221-220458-282-cli-rocm-b12700-ctx4096-35a32d943eeb` | `20261221-222130-293-cli-rocm-b12700-ctx4096-35a32d943eeb` | ディレクトリ名 / `result.json` |
| 条件区分 | 競合プロセスあり参考計測（PID `7448` 残留中） | 競合プロセス終了後・同一条件再計測 | 運用者確認 |
| 開始前空き RAM (`GiB`) | `28.490`（Pre 最終） / `28.528`（Pre 初回） | `57.691`（Pre 最終） / `57.698`（Pre 初回） | `ram-detail.csv` |
| 最小空き RAM (`GiB`) | `0.1882`（`resources.csv`: `0.1860`） | `7.7872`（`resources.csv`: `7.7870`） | `ram-detail.csv` / `resources.csv` |
| 最大 commit (`GiB`) | `94.848`（`resources.csv`: `94.844`） | `61.739`（`resources.csv`: `61.736`） | `ram-detail.csv` / `resources.csv` |
| 全所要時間 (`秒`) | `149.892` | `47.808` | `result.json` (`DurationSeconds`) |
| PP (`tok/s`) | `49.91`（`27` tokens） | `61.39`（`27` tokens） | `result.json` (`PromptTokensPerSecond`) |
| TG (`tok/s`) | `27.33`（`32` tokens） | `28.21`（`32` tokens） | `result.json` (`GenerationTokensPerSecond`) |
| ExitCode / Status | `0` / `OK` | `0` / `OK` | `result.json` |
| SystemRecovery | `AboveTolerance` | `WithinTolerance` | `result.json` (`RamDetail.SystemRecovery`) |
| GPU 回復 (ADLX VRAM MB) | `WithinTolerance` (`663 -> 51914 -> 663`) | `WithinTolerance` (`695 -> 51865 -> 695`) | `gpu-metrics.csv` |
| 実効ロード方式 / GPU 層 | `load_mode = mmap` / `49/49` 層 | `load_mode = mmap` / `49/49` 層 | `stderr.log` |
| PLE CPU 配置 (`CpuMappedMiB`) | `27465.95 MiB`（`token_embd.weight` 等も CPU） | `27465.95 MiB`（`token_embd.weight` 等も CPU） | `stderr.log` / `result.json` |
| `ROCm_Host` compute buffer | `52.3138 MiB`（期待値一致、警告なし） | `52.3138 MiB`（期待値一致、警告なし） | `stderr.log` |
| 監視完全性 (Resource / ADLX) | `Complete` (`66`) / `Complete` (`74`) | `Complete` (`18`) / `Complete` (`23`) | `result.json` (`MonitoringQuality`) |

- **参考値との照合**: 提示参考値（開始前空き RAM `28.49 / 57.69`, 最小 `0.188 / 7.79`, 最大 commit `94.85 / 61.74`, 全所要 `149.89 / 47.81`, PP `49.91 / 61.39`, TG `27.33 / 28.21`, ExitCode `0`, SystemRecovery `AboveTolerance / WithinTolerance`, GPU 回復 `WithinTolerance`）はすべて生ログ実測と一致した。
- **過去 `none` ロード計測との区別**: 過去の `B1-2E-E`（`w68/build-h3n`, `UMA96GB`, `--load-mode none`, 空き物理 RAM 最小 `4.36 MiB`）等とはビルド・UMA 容量・ロード方式が異なるため、直接同条件比較には使わず参考比較に限定する。

---

## 3. B04 / B05 UMA64 vs E2C2 UMA96 比較

### 3.1 性能・MTP・MMQ 比較（生ログ照合済み・各条件 1 回計測）

対象モデル: `Qwen3.8-Flash-Next-ROCmFP4-FAST-v2-ple16.gguf`（`--load-mode none`, `--ctx-size 65536`, `prompt=61,789` tok, `gen=512` tok）。B05 は派生 QSA4 MTP (`--spec-type draft-mtp`, `draft_max=2`) を併用。

| Case | PP64 | PP96 | PP 差 (64 vs 96) | TG64 | TG96 | TG 差 (64 vs 96) |
|---|---:|---:|---:|---:|---:|---:|
| **B04-off** | `165.47` | `238.26` | `-30.55%` (`0.6945x`) | `4.38` | `10.44` | `-58.05%` (`0.4195x`) |
| **B04-on** | `280.81` | `418.35` | `-32.88%` (`0.6712x`) | `4.39` | `10.43` | `-57.91%` (`0.4209x`) |
| **B05-off** | `96.72` | `125.03` | `-22.64%` (`0.7736x`) | `6.63` | `11.57` | `-42.70%` (`0.5730x`) |
| **B05-on** | `132.32` | `163.29` | `-18.97%` (`0.8103x`) | `6.66` | `11.60` | `-42.59%` (`0.5741x`) |

提示参考集計値（PP64/PP96/TG64/TG96）は生ログ実測と全項目完全一致した。

| 指標 | UMA64 | UMA96 (E2C2) |
|---|---|---|
| **MMQ ON/OFF PP 高速化率 (B04)** | **`+69.70%`** (`1.6970x`, `165.47 -> 280.81`) | `+75.59%` (`1.7559x`, `238.26 -> 418.35`) |
| **MMQ ON/OFF PP 高速化率 (B05)** | **`+36.81%`** (`1.3681x`, `96.72 -> 132.32`) | `+30.60%` (`1.3060x`, `125.03 -> 163.29`) |
| **MMQ による TG 影響 (B04 / B05)** | `+0.23%` (`4.38 -> 4.39`) / `+0.45%` (`6.63 -> 6.66`) | `-0.10%` (`10.44 -> 10.43`) / `+0.26%` (`11.57 -> 11.60`) |
| **MTP による PP 低下率 (OFF / ON)** | `-41.55%` (`165.47 -> 96.72`) / `-52.88%` (`280.81 -> 132.32`) | `-47.52%` (`238.26 -> 125.03`) / `-60.97%` (`418.35 -> 163.29`) |
| **MTP による TG 高速化率 (OFF / ON)** | **`+51.37%`** (`1.5137x`) / **`+51.71%`** (`1.5171x`) | `+10.82%` (`1.1082x`) / `+11.22%` (`1.1122x`) |
| **MTP 提案・受理数・受理率 (B05-off)** | `303 / 413` (`73.37%`, `0.73366`) | `303 / 413` (`73.37%`, `0.73366`) |
| **MTP 提案・受理数・受理率 (B05-on)** | `304 / 413` (`73.61%`, `0.73608`) | `304 / 413` (`73.61%`, `0.73608`) |

- B05-off / B05-on の `FAST_PP_MMQ` ログ件数（`LLAMA_TRACE=1`, `GGML_HIP_FAST_PP_MMQ_LOG=1`）は、B05-off `fallback:disabled=15012`、B05-on `dispatch:eligible=2989 / fallback:tokens=11850 / fallback:shape=122` であり、E2C2 UMA96 と完全一致した（B04-off/on は `GGML_HIP_FAST_PP_MMQ_LOG=0` のためログ 0 件）。

### 3.2 メモリ・GPU・監視・警告詳細（UMA64）

| 項目 | B04-off (`361`) | B04-on (`768`) | B05-off (`503`) | B05-on (`513`) |
|---|---|---|---|---|
| 全所要時間 (`秒`) [UMA96 `ram-detail` 秒] | `569.389` [`367.773`] | `417.245` [`257.268`] | `785.281` [`598.833`] | `621.278` [`501.873`] |
| 最小空き物理 RAM (`GiB`) [UMA96] | `29.1835` [`22.5886`] | `29.1819` [`22.8406`] | `25.5929` [`22.5271`] | `25.7311` [`22.3647`] |
| 最大 commit (`GiB`) [UMA96] | `102.278` [`101.490`] | `102.236` [`101.473`] | `105.896` [`105.102`] | `105.838` [`105.262`] |
| Adapter Dedicated / Shared 最大 (`GiB`) | `63.799 / 27.247` | `63.800 / 27.210` | `63.806 / 30.163` | `63.806 / 30.132` |
| PID Dedicated / Shared 最大 (`GiB`) | `63.140 / 27.168` | `63.140 / 27.132` | `63.146 / 30.091` | `63.146 / 30.059` |
| (参考) UMA96 Adapter Ded / Shr (`GiB`) | `90.282 / 0.660` | `90.241 / 0.665` | `93.218 / 0.652` | `93.207 / 0.665` |
| ADLX 最高温度 (`°C`) [UMA96] | `61.0` [`70.0`] | `60.0` [`70.0`] | `54.0` [`60.0`] | `51.0` [`56.0`] |
| ADLX 平均/最大電力 (`W`) [高負荷平均] | `76.15 / 99.0` [`92.492`] | `71.13 / 100.0` [`93.257`] | `73.73 / 102.0` [`89.061`] | `70.04 / 104.0` [`90.533`] |
| (参考) UMA96 高負荷平均電力 (`W`) | `107.00` (Max `121`) | `117.96` (Max `121`) | `111.00` (Max `115`) | `112.53` (Max `115`) |
| ADLX 平均/最大クロック (`MHz`) | `2714.5 / 2900.0` | `2706.8 / 2900.0` | `2154.4 / 2879.0` | `1982.7 / 2899.0` |
| P-MODE (開始 -> 終了 / 電力分類) | `Perf -> Perf` / `Balanced-like` | `Perf -> Perf` / `Balanced-like` | `Perf -> Perf` / `Balanced-like` | `Perf -> Perf` / `Balanced-like` |
| ResourceMonitorStatus | `Partial` (`PerfMonPidGpuStatus` 混在) | `Partial` (`PerfMonPidGpuStatus` 混在) | `Partial` (`25/386` Partial) | `Partial` (`44/304` Partial) |
| ADLX Status | `Complete` (`284`) | `Complete` (`208`) | `Partial` (`392`, `stdout=0B`) | `Complete` (`310`) |
| RAM 回復 / GPU 回復 | `WithinTolerance` / `WithinTolerance` | `WithinTolerance` / `WithinTolerance` | `WithinTolerance` / `WithinTolerance` | `WithinTolerance` / `WithinTolerance` |
| ExitCode / Status | `0` / `OK` | `0` / `OK` | `0` / `OK` | `0` / `OK` |
| モデル配置 / 実効ロード方式 | `49/49` GPU / `none` | `49/49` GPU / `none` | `50/50` GPU / `none` | `50/50` GPU / `none` |
| `ROCm_Host` compute buffer 不一致警告 | `1` 件 (`435.0703 vs 73.1927 MiB`) | `1` 件 (`435.0703 vs 73.1927 MiB`) | `0` 件 | `0` 件 |

- **解釈の境界**:
  - UMA64 環境では専用 VRAM 約 `63.8 GiB` に対し約 `27.2`〜`30.2 GiB` が `Shared GPU Memory` に配置されており、PP/TG 低下の有力な仮説となるが、実効メモリ帯域やページ移動回数は未計測。
  - 全 4 run で WMI 権威 P-MODE は `Performance` だが、ADLX 高負荷平均電力は `89.1`〜`93.3 W`（`Balanced-like`、UMA96 は `107.0`〜`118.0 W`）であり、`PMODE_ADLX_POWER_MISMATCH` 警告が発生している。この電力挙動差も交絡要因候補として保持する。
  - B04-off/on の `ResourceMonitorStatus Partial`、B05-off の `ADLX Partial`（数値サンプル `392/392` 取得・`adlx_result=0` だが `adlx-monitor.stdout.log` 空/`AdlxSupport` 空）、B04 の `ROCm_Host` 警告（E2C2 UMA96 と同様）をそのまま記録し、隠蔽しない。なお、既知の `monitor_ended` 競合は本 6 run の `Measure-LlamaCli.ps1` 実行では発生していない（`Status=OK`）。

---

## 4. 残留 PowerShell 異常メモリ消費事例（2026-12-21）

- **発生経緯**: 2026-12-21 の Codex による B08 過去ログ調査中に発生。
- **観測プロセス事実**:
  - PID: `7448` / 親 PID: `8580`（`cmd.exe`）
  - 起動時刻: `2026-12-21 21:36:58 JST`
  - コマンド形態: `powershell.exe -NoProfile -NonInteractive -EncodedCommand ...`
  - Working Set: `28.418449 GiB` / Private Memory: `43.244728 GiB` / 累積 CPU 時間: `2420.265625` 秒
- **デコード済みコマンドに含まれる処理**:
  - `Import-Csv` による過去 `resources.csv` 読み込み（対象 `resources.csv` は `7,615 bytes`）
  - `guard-result.json` 読み込み
  - `Get-WinEvent` によるカーソル・boot 取得
  - 過去 `stderr.log` からの `mmap` / `load_mode` 抽出
  - `ConvertTo-Json -Depth 10` による結果返却
- **原因・影響・リスク評価**:
  - `resources.csv` 自体は `7,615 bytes` であり、大容量 CSV の単純展開が原因とは断定できない。PowerShell オブジェクトの `ConvertTo-Json -Depth 10` 等が原因候補だが詳細原因は未特定（SSH タイムアウトや親子プロセス終了処理との関係も未確定、再現実験は行わない）。
  - 運用者が PID `7448` を終了した後、実機メモリ使用量は通常の約 `6 GB` に回復した。
  - B08 初回（`22:04:58`）のメモリ逼迫（最小空き `0.188 GiB`）・性能低下に影響したと考えられるが、影響量の厳密な分離は行っていない。
  - 同じ異常が `UMA96GB` 環境（ホスト物理 RAM `32 GiB` 弱）で発生すると、ホスト RAM 不足により実機が応答不能になる危険性がある。

---

## 5. 実機調査コマンド安全性改善（`M-19`）と次工程順序

- 既存の統合項目 `M-01`〜`M-18` を維持したまま、優先度 A の新規項目 **`M-19`**（実機調査コマンドの安全性改善）を登録した（[BENCHMARK-MONITORING-BACKLOG-AUDIT-20261220.md](BENCHMARK-MONITORING-BACKLOG-AUDIT-20261220.md), [consolidated-backlog.tsv](backlog-audit-20261220/consolidated-backlog.tsv)）。
- 原因究明より先に低リスクの再発防止策（出力サイズ・件数制限、複雑オブジェクトの直接 JSON 変換回避とプリミティブ値のみ抽出、SSH タイムアウト後の残留プロセス確認、PID/実行パス/起動時刻による同一性確認、調査前後 RAM/commit 確認、GPU 計測直前のメモリ上位プロセス確認、読み取り専用処理でも実機負荷が発生することの明文化）を整備する。
- **次工程の順序**:
  1. **`M-19`**: 実機調査コマンド安全性の追加項目
  2. **`M-01`**: `monitor_ended` 競合判定
  3. **`M-02`**: 既知の無害イベントの厳密な分類
  4. **`M-03`**: 連続計測用バッチラッパー
- 既存の安全閾値や HOLD 条件は緩和しない。共有 GPU メモリ使用時の性能低下原因調査は将来課題とする。

---

## 6. 原始ログ所在と ZIP SHA-256

実機原本所在地: `C:\llama-build\_logs\codex\<run_id>`

| Run ID | 実機/ThinkPad 取得 ZIP SHA-256 |
|---|---|
| `20261221-220458-282-cli-rocm-b12700-ctx4096-35a32d943eeb` | `28503ad76a4d63344cf7a98102b38640e0d5f3b490207d1bc83003f244e3b7ea` |
| `20261221-222130-293-cli-rocm-b12700-ctx4096-35a32d943eeb` | `9145e550912ec4dd7f4daef9bf9895088478243094fb0a7f1e4cf59091e9a123` |
| `20261221-223557-361-cli-rocm-b12700-ctx65536-707f1c6045a5` | `cfb2bba885730ef7d6a7a1f22875a4d9b8412402d42424173e91a661df77c124` |
| `20261221-224935-768-cli-rocm-b12700-ctx65536-3e9bcf9f980e` | `3d5002251a9b45c30b78e654f6ee12c264954a380d9cbf4ab687a02cad9322b6` |
| `20261221-230109-503-cli-rocm-b12700-ctx65536-a9769c2d524b` | `45eed2d4b20d074990021a5dd5df86f786a90848168d28509972ae9567d23f25` |
| `20261221-231656-513-cli-rocm-b12700-ctx65536-bc1049605c9a` | `9776c29c2aeef91d6cf64126846ad7c9bb73a07a91bb1d0260b0a357153c6789` |
