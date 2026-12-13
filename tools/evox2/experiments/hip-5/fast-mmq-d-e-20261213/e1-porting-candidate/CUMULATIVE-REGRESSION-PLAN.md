# CUMULATIVE-REGRESSION-PLAN: HIP-2 / HIP-3 / HIP-5 FAST MMQ 製品移植 累積回帰計画

- **工程**: `HIP-5C-2C-E-0`（オフライン事前調査・設計）
- **作成日**: `2026-12-13`
- **運用前提**:
  - 定型実機ビルド・計測は **運用者のローカル手動実行（在席実行）** を基本とする。
  - **新しい遠隔監督システムの開発は本計画に含めない**（既存の `Invoke-CodexBuild.ps1`、`Measure-LlamaCli.ps1`、`Measure-LlamaBench.ps1`、`Invoke-BenchmarkMatrix.ps1`、`Invoke-F1Official.ps1`、`startup-check`、および R6/R7 ローカル安全監視を再利用する）。
  - 既存の安全制約（`AGENT-RULES.md`, `BENCHMARK-RULES.md`, `KNOWN-ISSUES.md`）を一切緩和しない：**自動 backend-op テスト・`-RunBackendTest`・広範 `FLASH_ATTN_EXT` は禁止維持**、**旧 IQ3 `UnslothOriginal` の `UMA96GB / --load-mode none` 無人再計測は禁止維持**、**P-MODE 保護タスク無変更**。

---

## 1. 既存テスト資産の再利用方針

| 資産カテゴリ | 既存ツール / 設定（GitHub `main` / 製品ツリー正本） | 再利用用途 |
|---|---|---|
| **ビルド・依存監査** | `tools/evox2/automation/Invoke-CodexBuild.ps1`<br>`tools/evox2/build/Build-Vulkan.ps1`, `Build-ROCm.ps1`<br>`tools/evox2/build/Test-Evox2DependencyInputs.ps1`<br>`tools/evox2/build/Test-Evox2VulkanCpuAllVariants.ps1`<br>`tools/evox2/build/Test-Evox2RuntimeDependencies.ps1` | 依存キャッシュ監査（`-PreflightOnly -Offline`）、Vulkan/ROCm Release ビルド、`BuildIdentity=Verified`、TheRock DLL / rocBLAS / hipBLASLt ダイジェスト照合、PowerShell 5.1 構文・UTF-8 BOM 検証 |
| **単一条件 / マトリクス計測** | `tools/evox2/benchmark/Measure-LlamaCli.ps1`<br>`tools/evox2/benchmark/Measure-LlamaBench.ps1`<br>`tools/evox2/benchmark/Invoke-BenchmarkMatrix.ps1`<br>`tools/evox2/benchmark/Monitor-LlamaProcess.ps1`<br>`tools/evox2/benchmark/Monitor-Evox2RamDetail.ps1`<br>`tools/evox2/adlx-gpu-monitor/` | 実モデル PP/TG、MTP OFF/ON、FAST MMQ OFF/ON 比較（`-PlanOnly` 事前展開＋`-DryRun` 確認＋`-ResourceMonitor` 2 秒＋ADLX 2,000 ms＋必要時 `-RamDetail` 250 ms） |
| **既存マトリクス / 比較設定** | `tools/evox2/benchmark/configs/qwen4-qwen38-mh128k-mhh-fmmq-20261213.psd1`<br>`tools/evox2/benchmark/configs/qwen38-b12651-vulkan-abba.example.psd1`<br>`tools/evox2/benchmark/configs/gemma4-r6-s9-vulkan-smoke.psd1`<br>D0-4A/4B/4C 実績設定（`B12651-ROCM002-FINAL-REGRESSION-20261128.md`） | MH-128k / MH-Hard 品質計測、IQ3 PLE16 64k/128k/256k、Gemma 4 31B 32k の同一入力・同一引数での退行確認 |
| **F1 正式 GPU 数値検証** | D-2F 採用済みローカル手動実行一式：`Invoke-F1Official.ps1`、`f1-host-qpcfix.exe`、`f1_result.py`、`f1_census.py`（D-2F 終了記録参照） | 移植版 `ggml-hip.dll` に対する `skew-hot-empty-1024` Stage 1 (`Q8_1` FP64 参照 1066 点) / Stage 2 (F32 参照) / 全 26,214,400 要素有限性 / module census 確認 |
| **起動時点検・イベント監査** | `tools/evox2/startup-check/Invoke-Evox2StartupCheck.ps1`（情報収集補助）＋ 既存前後 EventRecordID / P-MODE / RAM・Commit・ADLX 回復確認 | セッション開始前後の boot/OS/ドライバ/EventRecordID/残留プロセス確認 |

---

## 2. 最小十分な累積回帰マトリクス（Gate 0〜Gate 5）

全 12 要求軸を重複なく最小回数で検証できるよう、6 段階のゲートに構造化する。前段ゲートが FAIL / HOLD の場合は後段へ進まない。

### Gate 0: オフライン静的監査・PowerShell 単体テスト（GPU 0 回）

| ID | 対象軸 | 実行手順・再利用資産 | 合格基準 |
|---|---|---|---|
| **G0-1** | 差分純度・非混入監査 | `git diff --name-status a650d641..HEAD`、`grep` による `GGML_HIP_FAST_TG_DIRECT_DOT` / `GGML_HIP_ROCMFP4_TEST` 非混入確認、`ggml-vulkan`・`ggml-cpu`・`src/models`・`mmq.cu`・`mmid.cu`・`quantize.cu` の差分 0 確認 | 予定外ファイル変更 0 件、TG 直接 dot 0 件、FAST MMQ 既定 OFF 確認 |
| **G0-2** | 依存監査・ビルドツール単体試験 | `Test-Evox2DependencyInputs.ps1`、`Test-Evox2VulkanCpuAllVariants.ps1`、`Test-Evox2RuntimeDependencies.ps1`（PowerShell 5.1 構文・UTF-8 BOM・`$input` 非使用含む） | 全テスト PASS。製品 `ggml/src/ggml-hip/CMakeLists.txt` の blob SHA が期待値（案 A: `b34b2a4239ec9978c004e62b021c9c221c034336`）と完全一致 |

### Gate 1: Windows Vulkan / ROCm Release ビルド＆スモーク（実機ローカル手動）

| ID | 対象軸 | 実行手順・再利用資産 | 合格基準 |
|---|---|---|---|
| **G1-1** | Windows Vulkan ビルド | `Invoke-CodexBuild.ps1 -Backend Vulkan -BuildDir build-vk-p1 -VulkanLlvmBin <VS2026 Clang 22.1.3> -ExpectedVulkanClangVersion 22.1.3 -CpuAllVariants OFF -PreflightOnly -Offline` → 通過後に `-PreflightOnly` を外してビルド | exit 0、`LLAMA_BUILD_UI=OFF` / `LLAMA_USE_PREBUILT_UI=OFF`、`BuildIdentity=Verified`、`llama-cli --version` / `--list-devices` で `Vulkan0` Radeon 8060S 確認 |
| **G1-2** | Windows ROCm ビルド | `Invoke-CodexBuild.ps1 -Backend ROCm -BuildDir build-rm-p1 -PreflightOnly -Offline` → 通過後に `-PreflightOnly` を外してビルド（初回 CMake 再 configure 必須） | exit 0、`GGML_HIP=ON`、`AMDGPU_TARGETS=gfx1151`、`rocmfp4-fast-mmq.cu` 編入・単一 TU 精度フラグ確認、TheRock DLL 8 本＋rocBLAS (150)＋hipBLASLt (100) digest 一致、`BuildIdentity=Verified`、`ROCm0` 列挙確認 |
| **G1-3** | 既存 CPU 経路スモーク | G1-1 または G1-2 ビルドの `llama-cli.exe` に対し `-ngl 0`（CPU のみ）で短文スモーク（Gemma 4 または軽量テストモデル、`ctx 4096`, `-n 16`） | exit 0、異常終了・文字化けなし、`CPU` 経路で正常応答・終了後メモリ回復 |

### Gate 2: F1 等の数値検証（限定 GPU 検証、自動 backend-op 禁止維持）

| ID | 対象軸 | 実行手順・再利用資産 | 合格基準 |
|---|---|---|---|
| **G2-1** | 統合版 F1 正式 GPU 数値検証 | D-2F と同一手順（`Invoke-F1Official.ps1` + 移植版 `ggml-hip.dll` + 固定 17 変数子環境、`skew-hot-empty-1024`, `GGML_HIP_FAST_PP_MMQ=1`） | `ExitCode=0`、`F1_NUMERIC_PASS backend_released=1`、`FAST_PP_MMQ ... action=dispatch reason=eligible`、Stage 1 `1066/1066` 一致（`mismatch=0`, `max_bound_fraction <= 1.0`）、全 `26,214,400` 要素有限、出力ハッシュ `d5ce68deba999aa0` と一致（または差分根拠確認）、module census 混入 0 件、イベント差分 0 |
| **G2-2** | FAST MMQ OFF/ON 発火・非発火確認 | 短文スモーク（Qwen3.8 ROCmFP4 FAST PLE16, `ctx 4096`, `27` tokens, `GGML_HIP_FAST_PP_MMQ_LOG=1`）を `GGML_HIP_FAST_PP_MMQ` 未指定（OFF）と `=1`（ON）で各 1 回 | OFF: 全層 `reason=disabled` / 発火 0。ON: `blk.0..46`（47 層）`action=dispatch reason=eligible`、`blk.47`（`T=1`）`action=fallback reason=tokens` で設計どおり fallback |
| **G2-3** | *(条件付き)* HIP-2/3 23 ケース再確認 | `P1`/`P2` のコア差分が `ce6ce364` と意味同一であることを G0-1 で静的証明済み。`P1`/`P2` に手動改変が入った場合のみ、分離検証ブランチで `run_hip_i_suite.py`（またはローカル手動実行）による 23 ケースを再確認 | コア無改変なら `ce6ce364` の 23/23 PASS 証跡を継承。改変時のみ 23/23 PASS を再取得 |

### Gate 3: Qwen3.8 ROCmFP4 FAST PLE16（FAST MMQ OFF/ON・MTP OFF/ON・PP/TG・品質・PPL）

| ID | 対象軸 | 条件 | 再利用資産 | 合格基準 |
|---|---|---|---|---|
| **G3-1** | 32k PP/TG 再現性（MTP OFF、OFF vs ON） | `ctx 32768`, `nlp-survey-ch3-d3-b1.txt` (29,557 tokens), `b=2048, ub=1024, KV f16, MTP OFF`, **固定生成長（例：`-n 256 --ignore-eos` または同長比較）**、ABBA 各 3 試行（計 6 run） | `Invoke-BenchmarkMatrix.ps1`（ローカル手動実行、2 秒監視＋ADLX 2,000 ms） | 全 6 run `Status=OK`, `ExitCode=0`。PP が D1-R2 / R7 水準（OFF ~268 / ON ~508 tok/s, 約 1.89x）を再現。同生成長での TG 退行なし（5% 超の低下なし）。空き RAM >= 16 GiB、終了後回復・P-MODE `Performance` 維持 |
| **G3-2** | MTP ON 動作・性能（OFF vs ON） | `ctx 32768`（および `ctx 4096` スモーク先頭）、Qwen3.8 ROCmFP4 FAST PLE16 + 対応 Draft モデル、`MTP ON` (`-DraftMax 2`)、FAST MMQ OFF / ON 各 1〜2 試行 | `Measure-LlamaCli.ps1` | 全 run `Status=OK`、`ExitCode=0`、MTP 受理率が OFF/ON で異常低下しないこと。`T=2..3` 検証ステップが `T < 16` により安全に fallback し、PP 高速化と MTP ON TG が破綻なく両立すること |
| **G3-3** | 実モデル品質（MH-128k / MH-Hard） | 進行中の 50 run 合同品質計測（`qwen4-qwen38-mh128k-mhh-fmmq-20261213.psd1`）の結果を一次基準とし、移植版バイナリでは代表ケース（抜粋 1 ラウンド）で退行なしを確認 | 既存品質計測設定・採点手順 | 50 run 合同計測で FAST MMQ ON が OFF に対し品質劣化なし（許容基準は運用者確定）。移植版抜粋確認で異常出力・破綻 0 件 |
| **G3-4** | PPL 検証（OFF vs ON） | `llama-perplexity.exe`（同一ビルド）による Qwen3.8 ROCmFP4 FAST PLE16 の FAST MMQ OFF vs ON 比較（固定コーパス・固定 ctx/ubatch） | 同一 ROCm ビルドの `llama-perplexity.exe` | ON/OFF の PPL 差が `Q8_1` 量子化誤差の許容範囲内であり、NaN/Inf・発散がないこと |
| **G3-5** | 長コンテキスト（64k / 128k、任意で 256k） | `ctx 65536` (`nlp-survey-ch3-d7-b1.txt`, 61,789 tokens) および `ctx 131072` (`d15-b1.txt`, 126,253 tokens)、FAST MMQ OFF / ON 各 1 試行（**開始前に `B12651-ROCM002` 方式の容量判定を実施**） | `Measure-LlamaCli.ps1` + `-RamDetail -RamDetailIntervalMs 250` | `Status=OK`, `truncated=0`, 全 49/49 層 GPU 配置維持（`CPU_Mapped=0`）、空き RAM 安全床維持、終了後 RAM/Commit/ADLX VRAM 回復 `WithinTolerance`、重大イベント 0 |

### Gate 4: 過去採用済み最適化・他モデル・他バックエンドの退行確認

| ID | 対象軸 | 対象モデル / バックエンド | 比較基準（固定記録） | 合格基準 |
|---|---|---|---|---|
| **G4-1** | **ROCM-002 + COMMON-001**（IQ3 PLE16 長コンテキスト） | ROCm0 / `Qwen3.8-Flash-Next-UD-IQ3_XXS-ple16.gguf` / `64k`, `128k`（各 1 run、FAST MMQ OFF；任意で `256k`） | `B12651-ROCM002-FINAL-REGRESSION-20261128.md`（64k `408.18 / 21.76`, 128k `302.65 / 17.45`, 256k `199.03 / 12.53`） | 49/49 層 GPU 配置・バッファ容量一致（`ROCm0` 77,657.12 MiB 等）、5% 超の PP/TG 低下なし、空き RAM 1 GiB 未満 0 サンプル、回復正常 |
| **G4-2** | **Original モデル**（ROCM-002 host 配置制限の維持確認） | ROCm0 / `UnslothOriginal`（3 シャード）/ **`ctx 4096` 短文スモーク・在席手動のみ**（※`UMA96GB / --load-mode none` の長文無人計測は禁止。`mmap` 有効または `B12651-D0-4D-4` 準拠の在席確認） | `B12651-D0-4D-4-HIP-IQ4NL-GETROWS-ORIGINAL-20261127.md` | joined PLE が `ROCm_Host` へ誤配置されず CPU 配置を維持し、仮想メモリ枯渇・ROCm エラーなく正常応答・終了後回復すること |
| **G4-3** | **Gemma 4**（ROCm / Vulkan 非干渉） | ROCm0 / `gemma-4-31B_q4_0-it.gguf` / `32k` (`nlp-survey-ch3-d3-b1.txt`, 29,379 tokens) 1 run ＋ Vulkan0 短文スモーク 1 run | `B12651-ROCM002-FINAL-REGRESSION-20261128.md`（ROCm 32k `186.30 / 9.03`, 61/61 層 GPU） | 61/61 層 GPU 配置維持、5% 超の PP/TG 低下なし、出力正常、回復正常 |
| **G4-4** | **ROCmFP4 Vulkan**（Vulkan 側非干渉） | Vulkan0 / `Qwen3.8-Flash-Next ROCmFP4 FAST PLE16` / `4k` スモーク＋`32k` または `64k` 1 run | `B12651-STAGE2-ROCMFP4-VULKAN-20261124.md` / 既存 Vulkan 基準 | 49/49 層 Vulkan0 配置、`Status=OK`、既存 Vulkan 速度・出力に退行なし |

### Gate 5: メモリ使用量・回復・イベント監査の横断基準（全実機 Gate 共通）

- **開始前確認**: OS 起動時刻（`Kernel-General 12`）、System / Application 最新 `EventRecordID`、P-MODE `Performance`、競合プロセス 0、空き物理 RAM 余裕。
- **実行中監視**: 通常監視 2 秒＋ADLX 2,000 ms（長コンテキスト・モデルロード確認時は `-RamDetail -RamDetailIntervalMs 250` を併用）。
- **終了後回復**: 残留プロセス 0、空き物理 RAM・Commit・ADLX VRAM・WDDM Dedicated が開始前基準へ許容範囲内（RAM 詳細回復 `WithinTolerance` / 128 MiB 許容等）で復帰、P-MODE `Performance` 維持。
- **停止条件**: 非ゼロ終了、GPU エラー・`VK_ERROR_DEVICE_LOST`・HIP 例外、新規重大 Windows イベント（Display/GPU・WHEA・BugCheck・リソース枯渇）、回復不良、P-MODE 変化が発生した場合は即座に後続 run を停止し、生ログを保全する（自動再試行・TDR 変更禁止）。
