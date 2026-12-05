# HIP-I3-B1-2E-E：旧 IQ3 ROCm 32k 性能回帰対照計測レポート

- **実施日**: 2026-12-05 (JST)
- **担当エージェント**: Gemini 4 Hydrogen Medium (Antigravity)
- **ローカル参照リポジトリ (`rules-main`) HEAD**: `9789d94975fea9dc849b97366a1d8f1004d13a95`
- **実行ツール**: `Invoke-BenchmarkMatrix.ps1`（`Measure-LlamaCli.ps1` 経由、新規専用 `LogRoot = C:\llama-build\_logs\codex\b12ee-old-iq3-32k`）
- **RunId**: `20261205-131702-385-cli-rocm-b12705-ctx32768-560001919e54`（`ConditionId: 560001919e54`）
- **使用バイナリ（B1-2E-D と同一）**: `C:\llama-build\automation\w68\build-h3n\bin\Release\llama-cli.exe`
  - `b12705`, commit `ce6ce3646d7da98b028447b8f42697c78f26f897`（`Dirty = False`, SHA-256: `aeb4a42e8f35c8139a3845d6deae5e97fa2e5297819f5a073db632adc902d36d`）
- **対象モデル**: `UnslothOriginal`（旧3シャード `UD-IQ3_XXS`）
  - `00001-of-00003.gguf`: `10,946,624 B` (`mtime_filetime: 134324444034763482`)
  - `00002-of-00003.gguf`: `49,567,921,344 B` (`mtime_filetime: 134324568770099679`)
  - `00003-of-00003.gguf`: `32,382,955,968 B` (`mtime_filetime: 134324530610352838`)
  - 3シャードとも `UPSTREAM-B12651-32K-PP-TG-TRIAL-20261124.md` のバイト数と完全一致。

---

## 1. 結論（既存 HIP 演算経路の回帰有無）

- **判定**: **PASS（`Status: OK`, `ExitCode: 0`）— 既存 HIP 演算経路に性能回帰なし（暫定正常目安 `>= 95%` を達成）**
  - **今回 (A: 旧 IQ3 / ROCm / `w68`)**: **PP `495.25 tok/s`**（`29,557 tokens`） / **TG `24.88 tok/s`**（`580 tokens`）
  - **基準 (B: B12651 旧 IQ3 / ROCm / `b12662`)**: PP `502.35 tok/s` / TG `25.42 tok/s`
  - **対旧基準比 (A / B)**: **PP `98.59%`** / **TG `97.88%`**（いずれも `>= 95%`）
  - **対 FAST PLE16 比 (C: B1-2E-D / A)**: FAST PLE16 (`247.89 / 10.74 tok/s`) は同一 `w68/build-h3n` 上の旧 IQ3 比で **PP `50.05%`**（旧 IQ3 が `2.00x`）、**TG `43.17%`**（旧 IQ3 が `2.32x`）。
- これにより、B1-2E-D で観測された低速化は **`w68/build-h3n` の既存 HIP 基盤全体の回帰ではなく、ROCmFP4 FAST PLE16 経路固有の現象**であることが対照実測で裏付けられた。

---

## 2. 3者比較表（Section 9）

| 項目 | A. 今回：旧 IQ3 / ROCm / `w68` (B1-2E-E) | B. 基準：旧 IQ3 / ROCm / `b12662` (B12651) | C. 対照：FAST PLE16 / ROCm / `w68` (B1-2E-D) |
|---|---|---|---|
| **モデル** | `UnslothOriginal` (3シャード `UD-IQ3_XXS`) | `UnslothOriginal` (3シャード `UD-IQ3_XXS`) | `Qwen3.8-Flash-Next-ROCmFP4-FAST-v2-ple16.gguf` |
| **ビルド** | `w68/build-h3n` (`b12705`, `ce6ce3646`) | `build-b12651-r` (`b12662`, `7a06ee2a`) | `w68/build-h3n` (`b12705`, `ce6ce3646`) |
| **UMA / Load / Temp / 生成上限** | `UMA96GB`, `--load-mode none`, `--temp 0.2`, `-n 1024`, `--ctx-checkpoints 0` | `UMA64GB` 相当, `mmap` 既定, `--temp 0`, `-n 256`, `--ctx-checkpoints 0` | `UMA96GB`, `--load-mode none`, `--temp 0.2`, `-n 1024`, `--ctx-checkpoints 0` |
| **入力 (`32k`)** | `nlp-survey-ch3-d3-b1.txt` (`29,557 tokens`) | `nlp-survey-ch3-d3-b1.txt` (`29,557 tokens`) | `nlp-survey-ch3-d3-b1.txt` (`29,557 tokens`) |
| **PP 速度 / 時間** | **`495.25 tok/s`** (`59,680.57 ms`) | `502.35 tok/s` (`58,837 ms`) | `247.89 tok/s` (`119,235.21 ms`) |
| **TG 速度 / 実生成数** | **`24.88 tok/s`** (`580 tokens`, `23,271.88 ms`) | `25.42 tok/s` (`256 tokens`, `10,033 ms`) | `10.74 tok/s` (`614 tokens`, `57,059.72 ms`) |
| **対 B 比 (PP / TG)** | **`98.59%` / `97.88%`** | `100% / 100%` | `49.35% / 42.25%` |
| **graph reuse / reallocs** | `575` / **`0 / 0`** | — | `609` / **`31 / 0`** (same size / changed size) |
| **`ROCm_Host compute` 不一致警告** | **なし**（予定 `66.72 MiB` / 終了 `66 MiB`） | — | **あり**（`435.07 MiB` vs 予定 `56.72 MiB`） |

*注記*: A と B では UMA 容量（96 GiB vs 64 GiB）・ビルド版・`--load-mode none` vs `mmap`・`--temp`（0.2 vs 0）・生成上限（1024 vs 256）・P-MODE 検証状況が異なり、A/B/C いずれも単発1回計測であるため、環境変動やキャッシュ状態の差を含み得る。

---

## 3. 実行前健全性・実コマンド・安全制約の明記

- **実行前確認 (`b12ee_precheck.json`)**:
  - 同一 boot (`record_id = 71535`, `start_filetime = 134409030025000000`)、GPU LUID `luid_0x00000000_0x0000d862` / BDF `0000:c5:00.0`
  - P-MODE `Performance (MethodId=2)`、空き RAM `[27.146, 27.144, 27.144, 27.145] GiB`、Commit `[7.691, 7.688, 7.687, 7.687] GiB`
  - ADLX 4サンプル `rc=0`（VRAM `393 MB`）、WDDM Dedicated `392.5 MiB` / Shared `68.5 MiB`、競合プロセス `0` 件、新規警告/エラーイベント `0` 件
- **PlanOnly & 安全ゲート**:
  - `Invoke-BenchmarkMatrix.ps1 -Plan ... -LocalConfig ... -PlanOnly` で `M001 (ctx=32768, UnslothOriginal)` を事前確認。
  - `SafetyGate`（`MinimumAvailableGiB=16`, `PMode='Performance'`, `MaxCommitGrowthGiB=4`, `MaxGpuGrowthGiB=4`）により前後ゲートを強制（`matrix-safety-checks.json` 全 `Issue: null`）。
  - **制約の明記**: 実行中の物理 RAM / Commit 4 GiB 床での自動強制停止は標準計測経路に未実装であり、`RamDetail` (250 ms) および `resources.csv` (2 s) の監視・事後検査で記録した（実際、`UnslothOriginal` は `CPU model buffer` が `27,963.27 MiB` と大きいため、UMA96GB の 32 GiB OS RAM 環境での `--load-mode none` ロード中に一時的に物理 RAM 空き最小 `0.004 GiB` まで低下したが、Commit 空き最小 `38.523 GiB` を維持し、OOM や異常なく正常完了・完全回復した）。
- **実コマンド**:
  ```text
  C:\llama-build\automation\w68\build-h3n\bin\Release\llama-cli.exe ^
    -m C:\llama\models\unsloth_Qwen3.8-Flash-Next-GGUF\UD-IQ3_XXS\UD-IQ3_XXS\Qwen3.8-Flash-Next-UD-IQ3_XXS-00001-of-00003.gguf ^
    -c 32768 -ngl 999 -ncmoe 0 -t 4 -b 2048 -ub 1024 -fa auto -lv 4 ^
    -ctk f16 -ctv f16 -fit off --cache-ram 0 --temp 0.2 --top-p 0.8 ^
    --reasoning off --jinja --single-turn --spec-type none -n 1024 ^
    -f C:\llama\inputs\qwen38\nlp-survey-paper-japanese\long-input-abstract-out\data\nlp-survey-ch3-d3-b1.txt ^
    -tb 4 --ctx-checkpoints 0 --load-mode none --no-host -s 42 -dev ROCm0
  ```

---

## 4. 計測値・リソース・回復・イベント詳細（Section 9）

| 項目 | 実測値 |
|---|---|
| **モデルロード時間（`load_tensors`〜`llama_context`）** | 約 `56.87 s`（`0.00.452` → `0.57.326`） |
| **ラッパー総所要時間** | `2.719 min`（Matrix `4.21 min`） |
| **GPU offload / バッファ (`stderr.log`)** | `49/49 layers`（`ROCm0` `50,191.17 MiB` + `CPU` `27,963.27 MiB`）、KV `768.00 + 192.00 = 960.00 MiB`、RS `112.57 MiB`、`ROCm0` compute `428.59 MiB`、`ROCm_Host` compute `66.72 MiB` |
| **`ROCm0` breakdown** | `total 110,456 = free 58,096 + self 51,692 (model 50,191 + context 1,072 + compute 428) + unaccounted 667 MiB` |
| **ADLX VRAM (`min -> max -> last`)** | `392 → 52,628 → 392 MB`（`GpuRecovery = WithinTolerance`） |
| **ADLX クロック / 温度 / 電力（全体最大 / 高負荷≥80%平均）** | コア最大 `2,896`（平均 `2,863.4 MHz`）、VRAM 最大 `1,000`（平均 `983.8 MHz`）、温度最大 `74.0 °C`（平均 `65.1 °C`）、電力最大 `133.0 W`（平均 `111.5 W`）、利用率最大 `100.0%` |
| **PID WDDM GPU (`resources.csv`, 57行)** | Dedicated 最大 `51.011 GiB` / Shared 最大 `0.150 GiB` / NonLocal `0 GiB` |
| **RAM / Commit（`RamDetail`, Complete）** | 開始空き `26.967 GiB` → 最小空き `0.004 GiB`（`CPU 27.3 GiB` ロード時一過性）→ 終了 **`28.404 GiB`** (`WithinTolerance`) / Commit 最大 `89.124 GiB`（空き最小 `38.523 GiB`）→ 終了 `7.777 GiB` |
| **出力正常性 / 重大イベント / 残留** | 日本語要約正常・NaN/HIP エラー 0 件、`b12ee_postcheck.json` で P-MODE `Performance`・空き RAM `28.087 GiB`・Commit `7.70 GiB`・残留 `0` 件・System/App 新規イベント `0` 件 |
