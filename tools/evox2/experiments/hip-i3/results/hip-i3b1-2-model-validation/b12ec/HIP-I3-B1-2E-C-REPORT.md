# HIP-I3-B1-2E-C：ROCmFP4 FAST PLE16 初回短時間推論・性能計測レポート

- **実施日**: 2026-12-05 (JST)
- **担当エージェント**: Gemini 4 Neon Medium (Antigravity)
- **ローカル参照リポジトリ (`rules-main`) HEAD**: `9789d94975fea9dc849b97366a1d8f1004d13a95`
- **実行 RunId**: `20261205-111736-974-cli-rocm-b12705-ctx2048-6f85b6143a35`
- **ConditionId**: `6f85b6143a35`
- **対象モデル**: `C:\llama\models\agentionai\Qwen3.8-Flash-Next-ROCmFP4-FAST-v2-ple16.gguf`
  - Size: `93,484,237,760 B` (`mtime_filetime = 134331204908906089`、B2 `model-pin.json` SHA-256 `552a7a162f6a620c3aa0850d070086bc2b95094e0a4e8b860694c7f212cb59d8` と同一確認済み）
- **使用バイナリ**: `C:\llama-build\automation\w68\build-h3n\bin\Release\llama-cli.exe`（`b12705`, commit `ce6ce3646d7da98b028447b8f42697c78f26f897`, `BuildIdentity = Verified`, `Dirty = False`, Clang `23.0.0`）
- **計測経路**: 既存標準ツール `Measure-LlamaCli.ps1`（単発1回実行・自動再試行なし）

---

## 1. 総合判定（短時間推論 PASS と C3 監督公式 PASS の明確な区別）

- **初回短時間推論（標準計測経路 `Measure-LlamaCli.ps1`）**: **PASS（`Status: OK`, `ExitCode: 0`）**
  - `Qwen3.8-Flash-Next-ROCmFP4-FAST-v2-ple16.gguf` の全 49/49 層を `ROCm0` にオフロードし、固定短文プロンプト（27 tokens）に対し **32 tokens を正常生成**（意味の通る英語出力・NaN なし・HIP エラーなし・異常終了なし）。
  - **Prompt Processing (PP)**: **`21.20 tok/s`**（`1,273.82 ms / 27 tokens`）
  - **Token Generation (TG)**: **`11.69 tok/s`**（`2,651.60 ms / 32 tokens`）
  - 実行直後のメモリ・VRAM 回復：`RamDetailSystemRecovery = WithinTolerance`（使用 RAM 差 `+19.5 MiB` / Commit 差 `-53.7 MiB`）、`GpuRecovery = WithinTolerance`（ADLX VRAM `393 → 90,152 → 393 MB`）。
- **C3 監督公式判定との区別**:
  - 本試験は `Measure-LlamaCli.ps1` による限定短時間推論実験であり、**C3 監督ツールの公式 PASS ではない**。B1-2E-B2 の C3 公式 `FAIL / HOLD` 記録は未変更のまま維持している。

---

## 2. 実行直前の健全性・RAM 回復確認（Section 4）

`b12ec_preflight.json` により以下全条件の成立を確認してから推論へ進んだ：

| 確認項目 | 実測値 | 判定 |
|---|---|---|
| 同一 boot | `boot_record_id = 71535`, `boot_start_filetime = 134409030025000000` (`2026-12-05T00:10:02.5000000Z`) | GO |
| GPU 識別 | `LUID = luid_0x00000000_0x0000d862`, `BDF = 0000:c5:00.0`, `ROCm0: 110456 MiB (110301 MiB free)` | GO |
| P-MODE | `ProbeSucceeded: true`, `Mode: "Performance"`, `MethodId: 2`, `RawValue: 1` | GO |
| **RAM・Commit 回復（6サンプル・5秒間）** | B2 `ram-detail.csv` Pre 基準比で **使用 RAM `-474.99 〜 -476.81 MiB`**、**Commit `-172.98 〜 -177.80 MiB`**（128 MiB 回復基準を十分充足）。空き物理 RAM `26.09 GiB`（≥16 GiB）、空き Commit `120.00 GiB` | GO |
| ADLX / GPU メモリ | ADLX 5サンプル `rc=0`、VRAM `392 MB`、温度 `20–21 °C`、電力 `4–12 W`、WDDM Dedicated `392.8 MiB` / Shared `61.5 MiB` | GO |
| 競合・残留プロセス | `0` 件 | GO |
| B2 後イベント差分 | System 1件（`VMICTimeProvider` 情報）、App 2件（`Security-SPP` 情報）。GPU/WHEA/BugCheck/WER 異常 0 件 | GO |

---

## 3. 使用バイナリ pin（`C:\llama-build\automation\w68\build-h3n\bin\Release`）

- ソース worktree: `C:\llama-build\automation\w68` / `HEAD = ce6ce3646d7da98b028447b8f42697c78f26f897`（clean、固定製品 `a650d641...` とは完全分離）
- `evox2-build.json`: `BuildIdentity.Status = Verified`（SHA-256: `259ec11f5b4be34218b6737a2b14f7a71dd2f83f5d04d66f79e42cda88478824`）
- 同一ビルド組ファイル SHA-256（混在なし）：

| ファイル | サイズ (B) | SHA-256 |
|---|---:|---|
| `llama-cli.exe` | `10,240` | `aeb4a42e8f35c8139a3845d6deae5e97fa2e5297819f5a073db632adc902d36d` |
| `llama-bench.exe` | `10,240` | `ca6cb1069024c509892aaa6d4cf451f9575073236ba77a8781ec0f5554233f87` |
| `llama.dll` | `4,207,104` | `b99f49a2263a4d81098f5d0c3bcd94ec30623042a0a3ccabdb96fefa8b4be636` |
| `ggml.dll` | `86,528` | `8d5e4c78cf62f9a5cb12bbf7f4384aa89a711cd7cf2618086ead4bfcca713c92` |
| `ggml-base.dll` | `921,600` | `d653c5552eaaeb4682f157cc8fe3e8f1450bdf0121bd8977339bd1ddbe65df5c` |
| `ggml-cpu.dll` | `1,495,552` | `39eeabf505c5f0bc7563ab4ca917a7e0af4bcd543225a32284c501043e5d7f6b` |
| `ggml-hip.dll` | `80,092,672` | `0011aa3b85dd62cd117a65789e00a1156b70388c312f88bbf5495caeefbb0d37` |
| `amdhip64_7.dll` | `16,555,520` | `546fb3d6e2d2194a9526fb94ec2fd3aa5b92a48a7595f04efece80162047ef69` |

---

## 4. 実コマンド・実行条件（`--help` & `-DryRun` 検証済み）

`b12705` の `--help` では `--no-mmap` が廃止され `--load-mode none` に移行しているため、`-DryRun` で以下コマンドを事前確定した：

```text
C:\llama-build\automation\w68\build-h3n\bin\Release\llama-cli.exe ^
  -m C:\llama\models\agentionai\Qwen3.8-Flash-Next-ROCmFP4-FAST-v2-ple16.gguf ^
  -c 2048 -ngl 999 -ncmoe 0 -t 4 -b 2048 -ub 1024 -fa auto -lv 4 ^
  -ctk f16 -ctv f16 -fit off --cache-ram 0 --temp 0.2 --top-p 0.8 ^
  --reasoning off --jinja --single-turn --spec-type none -n 32 ^
  -f C:\llama-build\_logs\codex\b12ec_prompt.txt ^
  -tb 4 --load-mode none --no-host -s 42 -dev ROCm0
```

- 入力ファイル: `b12ec_prompt.txt`（`86 B`, SHA-256 `cfda4420279f9ba500c51953eea6f9f773cb0974ed3c2e1d9454bf7b0a5353b1`）
  - 内容: `Explain in two short sentences what unified memory architecture is for GPU inference.`
- `batch / ubatch`: 既存成功条件（`qwen38-common005-rocm-longctx.psd1` 等）と小 context (`2048`) の両方に適合する `b=2048, ub=1024` を採用。

---

## 5. 推論結果・性能・メモリ・クロック・温度・回復の実測値（Section 7）

### 5.1 生成テキストと健全性

- **生成テキスト（`stdout.log`, 32 tokens で `-n 32` 上限到達により正常停止）**:
  > `Unified memory architecture allows the CPU and GPU to share a single, coherent address space, eliminating the need for explicit data transfers between separate memory pools. This simplifies`
- **NaN / HIP エラー / 異常終了**: **なし**（`ExitCode = 0`, `graphs reused = 31`, `graph reallocs = 0 / 0`）
- **警告（非致命）**: 終了時に `W ~llama_context: ROCm_Host compute buffer size of 425.2262 MiB, does not match expectation of 41.2845 MiB` が1件記録（`FAILURE-REGISTER.md` に記録）。

### 5.2 区間別タイミング（`stderr.log` / `result.json`）

| 区間 | 実測値 | 計測元・始点〜終点 |
|---|---|---|
| プロセス全体 (`DurationSeconds`) | `259.134 s` (`4.319 min`) | `result.json`（前後監視待機含む） |
| モデルロード（テンソル読込開始〜完了） | 約 `232.65 s`（`0.00.429` → `3.53.084`） | `stderr.log`（`load_mode = none`、B2 より長い理由は未特定、OS キャッシュ状態または `w68/build-h3n` vs 診断ドライバの読込経路差の可能性） |
| context 初期化＋KV/RS/compute 確保 | `0.101 s`（`3.53.084` → `3.53.185`） | `stderr.log`（`constructing llama_context` → `sched_reserve` 完了） |
| Warmup（空実行） | `1.633 s`（`3.53.185` → `3.54.818`） | `stderr.log`（`warming up` → `load_model` 完了） |
| 初回 PP（27 tokens） | **`1,273.82 ms`** / **`21.20 tok/s`**（`47.18 ms/tok`） | `stderr.log` (`slot print_timing`) |
| TG（32 tokens） | **`2,651.60 ms`** / **`11.69 tok/s`**（`85.54 ms/tok`） | `stderr.log` (`slot print_timing`) |
| 推論合計（59 tokens） | `3,925.42 ms` | `stderr.log` (`total time`) |

### 5.3 KV / RS / Compute バッファサイズ（`stderr.log`）

| バッファ | 実測サイズ |
|---|---:|
| `ROCm0` model buffer | `88,645.76 MiB` (`86.568 GiB`) |
| `CPU` model buffer (`token_embd.weight`) | `497.31 MiB` |
| `ROCm0` KV buffer (Attention 12層, K/V F16, 2048 cells) | `48.00 MiB` (`K: 24.00`, `V: 24.00`) |
| `ROCm0` KV buffer (Indexer 12層, K F16, 2048 cells) | `12.00 MiB` (`K: 12.00`, `V: 0.00`) |
| `ROCm0` RS buffer (Recurrent 48層, F32) | `112.57 MiB` (`R: 4.22`, `S: 108.00`, `P: 0.35`) |
| `ROCm0` compute buffer | `420.05 MiB` |
| `ROCm_Host` output / compute buffer | `0.95 MiB` / 予定 `41.28 MiB`（終了時実測 `425.23 MiB` 警告） |
| **終了時 `ROCm0` 内訳 (`common_memory_breakdown_print`)** | `total 110,456 = free 19,920 + self 89,238 (model 88,645 + context 172 + compute 420) + unaccounted 1,297 MiB` |

### 5.4 リソース・ADLX・回復・イベント差分

| 項目 | 実測値 | 備考 |
|---|---|---|
| ADLX VRAM (`gpu-metrics.csv`, 125行 `Complete`) | 開始 `393 MB` → 最大 **`90,152 MB`** → 終了 **`393 MB`** | `GpuRecovery = WithinTolerance` |
| ADLX GPU コア / VRAM クロック | コア: `600` 〜 **`2,884 MHz`**（推論ピーク `2,805 MHz`） / VRAM: `471` 〜 **`1,000 MHz`**（推論ピーク `994 MHz`） | 推論時 GPU 利用率最大 `79.0%` |
| ADLX 温度 / GPU 電力 | 温度: `21.0` 〜 **`40.0 °C`** / 電力: `4.0` 〜 **`68.0 W`** | `PModeStart/Finish = Performance` (`PModeWarningCount = 0`) |
| PID WDDM GPU (`resources.csv`, 96行 `PerfMonPidGpuStatus=Complete`) | Dedicated 最大 `87.655 GiB` / Shared 最大 `0.542 GiB` / Local 最大 `88.197 GiB` / NonLocal `0 GiB` | `ResourceMonitorStatus = Partial`（`BackgroundProbeStatus = CpuUnavailable` 由来） |
| 物理 RAM (`ram-detail.csv`, 964行 `Complete`) | 開始空き `25.926 GiB` → 最小空き **`23.629 GiB`** (`25,371,156,480 B`) → 終了空き **`25.901 GiB`**（使用増分ピーク `+2,345.85 MiB`、終了差 `+19.5 MiB`） | `RamDetailSystemRecovery = WithinTolerance`（床 `4 GiB`・終了 `16 GiB` 余裕で充足） |
| Commit (`ram-detail.csv`) | 開始 `7.867 GiB` → 最大 **`98.292 GiB`** (`77.0%`, 空き最小 `29.355 GiB`) → 終了 **`7.814 GiB`**（開始比 `-53.7 MiB`） | 床 `4 GiB` 余裕で充足 |
| 実行前後イベント差分 (`b12ec_postcheck_clean.json`) | System 1件（`EventLog 6013` 稼働時間情報）、App 4件（`Security-SPP` 情報のみ）。GPU/Display/WHEA/BugCheck/WER 異常 **0 件** | 残留推論/監視プロセス `0` 件 |

*(注: 推論終了後、当方作成の外側ラッパー `b12ec_run_short.ps1` の後処理 `ConvertTo-Json` が巨大オブジェクトをシリアライズして残留したため、当該 PID 9856 のみを停止・回収し、物理 RAM `24.38 GiB`・Commit `10.83 GiB` への回復を確認した。詳細は `FAILURE-REGISTER.md` を参照。)*
