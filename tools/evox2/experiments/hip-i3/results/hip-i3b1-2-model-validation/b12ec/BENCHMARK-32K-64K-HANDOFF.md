# BENCHMARK-32K-64K-HANDOFF：次工程 32k / 64k 速度計測 PlanOnly 準備

本資料は B1-2E-C の短時間推論成功を受けて、既存ベンチマークツール `Invoke-BenchmarkMatrix.ps1 -PlanOnly` により準備・展開確認した **32k / 64k 速度計測計画** である。**32k / 64k の本計測は本ターンでは実行しておらず、次回承認待ち**である。

---

## 1. `-PlanOnly` 展開結果（EVO-X2 実機確認済み、`rc = 0`）

- 実行コマンド:
  ```powershell
  & 'C:\llama-build\automation\llama.cpp-evox2-windows\tools\evox2\benchmark\Invoke-BenchmarkMatrix.ps1' `
      -Plan 'C:\llama-build\_logs\codex\b12ec_matrix_32k_64k.psd1' `
      -LocalConfig 'C:\llama-build\_logs\codex\b12ec_local_matrix.psd1' `
      -PlanOnly
  ```
- 展開結果: `Runs = 2`（`PlanOnly: no benchmark processes were started.`）
  - **`M001`**: `cli` / Job `rocmfp4-fast-ple16-32k-64k` / Case `32k` / Variant `fast-ple16-default` / Build `W68BuildH3nROCm` / Model `AgentionRocmFp4FastPle16` / `ctx=32768`
  - **`M002`**: `cli` / Job `rocmfp4-fast-ple16-32k-64k` / Case `64k` / Variant `fast-ple16-default` / Build `W68BuildH3nROCm` / Model `AgentionRocmFp4FastPle16` / `ctx=65536`

---

## 2. 比較可能な入力・パラメータ一覧（過去 `local.codex.psd1` / `common005` 条件準拠）

| 項目 | 32k (`M001`) | 64k (`M002`) | 備考 |
|---|---|---|---|
| **入力ファイル** | `C:\llama\inputs\qwen38\nlp-survey-paper-japanese\long-input-abstract-out\data\nlp-survey-ch3-d3-b1.txt` | `C:\llama\inputs\qwen38\nlp-survey-paper-japanese\long-input-abstract-out\data\nlp-survey-ch3-d7-b1.txt` | 既存 `local.codex.psd1` 登録の公式比較入力 |
| **入力サイズ** | `145,547 B` | `304,931 B` | 実測確認済み |
| **入力 SHA-256** | `1709ebfd6f2e005d94af03fe7029e8d4d87f66ba1a22a226d9f63da6a003b601` | `2c06456c13b9b2b60292742bbff116d234805bfe88ce5765a83721c3ce2d4751` | 実測確認済み |
| **Context (`-c`)** | `32768` | `65536` | 各単発・独立容量判定 |
| **Build / Model** | `w68\build-h3n\bin\Release\llama-cli.exe` (`ce6ce3646`) / `Qwen3.8-Flash-Next-ROCmFP4-FAST-v2-ple16.gguf` | 同左 | 製品 `a650d641...` と分離 |
| **b / ub / threads** | `b=2048`, `ub=1024`, `t=4`, `tb=4` | 同左 | 既存 `common005` と統一 |
| **GPU / MoE / Load** | `ngl=999`, `ncmoe=0`, `--load-mode none`, `--no-host`, `-dev ROCm0` | 同左 | B1-2E-C 実証済み |
| **FA / KV / MTP** | `-fa auto`, `KV F16 (-ctk f16 -ctv f16)`, `MTP OFF (--spec-type none)` | 同左 | `Reasoning=off`, `Fit=off`, `PromptCacheMiB=0` |
| **生成数 / seed / warmup** | `-n 1024`（初回安全確認で `-n 128` 等に短縮も可）, `-s 42`, warmup ON（`llama-cli` 既定） | 同左 | `temp=0.2`, `top-p=0.8` |
| **監視** | 通常監視 2s + ADLX 2,000 ms + RAM 詳細 250 ms + P-MODE + PhaseMarkers | 同左 | `LogRoot = C:\llama-build\_logs\codex\b12ec-planonly`（本実行時は専用ログ先を指定） |

---

## 3. 容量見積もり（B1-2E-C 実測 `c=2048` からの外挿）

B1-2E-C の `c=2048` 実測では `ROCm0` の空きは **`19,920 MiB` (`19.45 GiB`)** であった（`model 88,645 + context 172 (KV 48 + Indexer KV 12 + RS 112.57) + compute 420 + unaccounted 1,297`）。

- **32k (`c=32768`) 見積もり**:
  - Attention KV (16倍): `768 MiB` + Indexer KV (16倍): `192 MiB` = **`960 MiB`**（旧 I3-A 計画値と完全一致）+ RS `112.57 MiB` = Context 約 `1,073 MiB`（`c=2048` 比 `+901 MiB`）。
  - 残余 VRAM は compute 増加分を含めても **約 18 GiB 以上の余裕**が見込まれる。
- **64k (`c=65536`) 見積もり**:
  - Attention KV (32倍): `1,536 MiB` + Indexer KV (32倍): `384 MiB` = **`1,920 MiB`**（旧 I3-A 計画値と完全一致）+ RS `112.57 MiB` = Context 約 `2,033 MiB`（`c=2048` 比 `+1,861 MiB`）。
  - 残余 VRAM は compute 増加分を含めても **約 16〜17 GiB の余裕**が見込まれる。
- **実行順序**: `RUNBOOK.md` に従い、ThinkPad 側から `-OnlyCase 32k -MaxRuns 1 -StopOnError` でまず **32k 単発1回** を実行し、終了・回復・イベント差分確認後に **64k 単発1回**（`-OnlyCase 64k -MaxRuns 1 -StopOnError`）へ進むことを推奨する。
- **注記**: 既存の `qwen38-common005-rocm-longctx.psd1` では `ExtraArgs` に `--ctx-checkpoints 0t` が入っているが、32k/64k 比較時に過去データと揃える場合は次回承認時に `--ctx-checkpoints 0t` の有無および `-n` トークン数を最終確定する。
