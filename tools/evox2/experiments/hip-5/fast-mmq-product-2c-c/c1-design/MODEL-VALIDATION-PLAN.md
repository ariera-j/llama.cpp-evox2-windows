# MODEL-VALIDATION-PLAN: 実モデル性能・品質評価計画

- **タスク**: `HIP-5C-2C-C-1`（オフライン調査・設計のみ、実機実行なし）
- **作成日**: `2026-12-12`
- **準拠文書**: `docs/evox2/automation/BENCHMARK-RULES.md`, `AGENT-RULES.md`, `RUNBOOK.md`, `KNOWN-ISSUES.md`, `tools/evox2/README.md`

---

## 1. 評価の二段階分離原則（混同禁止）

| 段階 | 検証対象 | 判定の意味 |
|---|---|---|
| **Stage 1: 実装正当性 PASS** | 単体演算（`Q8_1` 量子化後の FP64 参照 `1e-7 + γ(80)Σ\|term\|`、CPU/GPU 量子化一致、非有限 0、sentinel `+0` 厳密）および実機でのエラー・クラッシュ・非有限なし | **実装バグがないことの証明**。`Q8_1` 追加量子化によるモデル出力品質の良否は証明しない。 |
| **Stage 2: 製品品質 PASS** | 実モデル（`Qwen3.8-Flash-Next ROCmFP4 FAST PLE16`）における `GGML_HIP_FAST_PP_MMQ=0` (OFF) vs `1` (ON) の PPL/logprob 差分、検索正答率（MH-128K / MH-Hard）、日本語要約スクリーニング、MTP 受理率 | **実運用で opt-in 利用・将来製品採用してよい品質かの判定**。判定基準は実モデル評価前に §4 で事前固定し、結果を見てから恣意的に緩和・変更しない。 |

---

## 2. 性能評価計画

### 2.1 固定条件（`BENCHMARK-RULES.md` 準拠）
- **モデル**: `Qwen3.8-Flash-Next ROCmFP4 FAST PLE16`（`AgentionRocmFp4FastPle16`、同一 GGUF ファイル・同一サイズ/mtime）
- **ビルド**: 同一製品統合ビルドバイナリ（同一 `llama-cli.exe` / `llama-bench.exe` SHA-256、同一 `evox2-build.json` `BuildIdentity=Verified`、同一 TheRock 10.0.0 DLL 群）
- **比較対照**: 同一バイナリでの **`GGML_HIP_FAST_PP_MMQ=0` (OFF) vs `GGML_HIP_FAST_PP_MMQ=1` (ON)**
- **実機環境**: Windows 11 / 96 GiB UMA / Radeon 8060S (`gfx1151`) / P-MODE **`Performance`**（開始・終了時 `\Evox2\PModeProbe` 確認）/ 同一 OS boot 内でペア比較
- **標準計測ツール**: `tools/evox2/benchmark/Measure-LlamaCli.ps1` および `Invoke-BenchmarkMatrix.ps1`（事前に必ず `-PlanOnly` 展開確認、通常監視 2 秒 + ADLX 2,000 ms、必要に応じ `-RamDetail -RamDetailIntervalMs 250`）
- **固定パラメータ**: `ngl=999`, `ncmoe=0`, `threads=4`, `KV=f16/f16`, `FA=auto`, `batch=2048`, **実運用優先 `ubatch=1024`**（副条件 `ubatch=512`）、`warmup` は比較構成間で統一

### 2.2 段階的実行ゲート（PP/TG 分離・MTP OFF 基本・MTP ON 別枠）

| Gate | 目的 | ワークロード・設定 | 比較構成・反復 | 合格・次段階進行条件 |
|---|---|---|---|---|
| **Gate 0: 発火・非発火スモーク** | 正常動作、`T>1` 発火、`T=1` 非発火、安全回復の確認 | `AllocationOnly` / 4k 短文、`ubatch=1024`、`MTP=OFF`、`GGML_HIP_FAST_PP_MMQ_LOG=1`（診断用・速度比較外） | OFF / ON 各 1 run（TG direct dot OFF および ON も各 1 確認） | `Status=OK`, `ExitCode=0`, ON のみ `FAST PP MMQ dispatched` 出力、生成文正常、新規重大イベント 0、RAM/GPU 回復確認。 |
| **Gate 1: 32k 実入力 PP/TG（主比較・MTP OFF）** | 実モデル 32k PP 高速化率と TG 非回帰の定量確認 | 既存 32k 実入力（`29,557 tok` 相当）、`ctx=32768`, `ubatch=1024`, `MTP=OFF`, `GGML_HIP_FAST_PP_MMQ_LOG=0` | **ABBA 3 ラウンド（計 6 独立プロセス）**:<br>- 主ペア: `TG_DOT=0` 下で `PP_MMQ=0` vs `1`<br>- 併用確認ペア: `TG_DOT=1` 下で `PP_MMQ=0` vs `1`（各 3 run） | 全 run `OK`、P-MODE `Performance` 維持、新規重大イベント 0。PP `tok/s` と TG `tok/s` を分離集計し、中央値・最小/最大・ラウンド差を報告。TG が OFF 比で回帰していないこと。 |
| **Gate 2: 64k 実入力 PP/TG（主比較・MTP OFF）** | 長文 64k での PP 改善持続性とメモリ・安定性確認 | 既存 64k 実入力（`61,789 tok` 相当）、`ctx=65536`, `ubatch=1024`, `MTP=OFF` | ABBA 3 ラウンド（`PP_MMQ=0` vs `1`、各 3 独立プロセス） | 全 run `OK`、空き物理 RAM 安全域維持（`4 GiB` 床余裕）、TG 非回帰、PP 改善倍率確定。 |
| **Gate 3: 実運用 MTP ON（別枠確認）** | `DraftMax=2` 等での `T=2..3` 検証ステップへの影響確認 | 64k 実入力、`ctx=65536`, `ubatch=1024`, **`MTP=ON`**（`DraftMax=2`） | `PP_MMQ=0` vs `1`（各 1〜3 run、独立枠） | `Status=OK`、PP 改善 + TG・draft acceptance rate が悪化しないこと。もし `T=2..3` で TG 低下が見られた場合は `T` 下限（例: `T >= 16`）調整へフィードバック。 |
| **Gate 4: 既存量子化非干渉・`ubatch=512` 確認** | 他量子化モデル（`IQ3_XXS` 等）への非干渉と `ubatch=512` 動作 | ① `UnslothPle16`（IQ3_XXS, 4k〜32k）で `PP_MMQ=1` 実行<br>② FAST モデル `ubatch=512` 32k 1 ペア | 各 1〜2 run | ① IQ3_XXS で FAST PP MMQ が一切発火せず速度・出力不変。<br>② `ubatch=512` 正常完了。<br>**※ `UnslothOriginal` UMA96GB `--load-mode none` の無人再計測は禁止（`KNOWN-ISSUES.md` 厳守）。** |

### 2.3 性能評価の暫定目標（`ROCMFP4-FAST-PLE16-HIP-PP-OPTIMIZATION-20261210.md` §B 準拠）
- 既存 32k PP 基準: `260.91 tok/s`（`HIP-4C-4` OFF）
- 暫定第 1 目安: **`350 tok/s` 程度**（約 `+34%`）
- 暫定第 2 目安: Vulkan R5 相当の **`422 tok/s` 程度**（約 `+62%`）
- ※ 目標は参考値であり、達成可否は実測で判定する。モデルロード・初回 eval・PP・TG・プロセス全体は別区間として記録する。

---

## 3. 既存品質ベンチマーク資産の再利用可否

| 既存資産 | 所在・根拠 | 再利用可否 | 位置づけ・注意点 |
|---|---|---|---|
| **日本語論文要約** | `evox2-llm-experiments/benchmarks/summary-prompt-variation`（`R6-OUTPUT-QUALITY-EXTENSION-PLAN-2026-11-07.md` §3） | **再利用可（スクリーニング限定）** | 過去検証で「量子化差より seed 差が大きい」ことが確認済み。小差の優劣判定には使わず、**重大な事実誤認・抜け落ち・指示逸脱・文体崩壊の検出**に限定して使用する。 |
| **検索系ベンチマーク `MH-128K` / `MH-Hard`** | `evox2-llm-experiments/benchmarks/search-retrieval/mh-128k`（`R6-COMMON005-MH128K-QUALITY-PLAN-2026-11-03.md`、`validate_mh128k.py`） | **再利用可（条件付き）** | 固定入力（`seed 20261025 / 20261026`, A/B 質問順）と厳密一致採点がそのまま使える。ただし ① `128k` の 96 GiB UMA 収容可否を 32k/64k 確認後に検証すること（厳しければ 64k 版または `MH-Hard` 短尺を優先）、② ROCm は `temp=0` でも非決定的なため、単発ではなく **同一入力で OFF/ON 各 3 反復** の対応のある比較を行うこと。 |
| **Perplexity (PPL) / Logprob 比較** | `llama-perplexity`（同一ビルド） | **新規追加推奨（主定量指標）** | `Q8_1` 活性値量子化による確率分布シフトを最も高感度・客観的に測定できる。ROCm 非決定性の影響も生成よりはるかに小さく、OFF vs ON の直接比較に適する。 |

---

## 4. 事前固定の製品品質判定条件（評価前提案・恣意変更禁止）

実モデル評価の実施前に、以下の判定基準を提案・固定する（運用者承認をもって確定し、実測後に基準を緩和しない）：

### 4.1 必須ハードゲート（1 項目でも違反すれば製品品質 FAIL）
1. **出力健全性**: 全評価 run（Gate 0〜4 および品質全 run）で、非有限値（NaN/Inf）、文字化け、無限反復ループ、異常早期 EOG による出力崩壊が **0 件**。
2. **PPL 劣化上限**: 同一固定評価コーパス（4k〜32k、`ubatch=1024`, `MTP=OFF`）における `PP_MMQ=1` の PPL が `PP_MMQ=0` に対し **相対増加 `+0.5%` 以内**（`(PPL_on - PPL_off) / PPL_off <= 0.005`）。
   - ※ `Q8_1` 活性値量子化は Vulkan R5 (`mul_mmq.comp`) および上流 HIP `Q4_K` MMQ で既に実用採用されている精度水準であり、通常 `+0.1%` オーダーに収まることが期待されるが、安全側の上限ゲートとして `+0.5%` を事前設定する。

### 4.2 検索系品質ゲート（`MH-128K` または `MH-Hard`、同一入力・OFF/ON 各 3 反復）
3. **総正答率の非劣化**: 独立設問群に対する平均正答率（3 反復平均）で、ON が OFF を **1 問相当（約 8% pt、12 問構成時）以上下回らないこと**。
4. **再現的退行 0 件**: OFF の 3/3 反復すべてで正答した設問が、ON の 3/3 反復すべてで誤答になる「再現的退行（deterministic regression）」が **0 件**。

### 4.3 日本語要約スクリーニングゲート（固定論文入力、OFF/ON 同一 seed・同一サンプラー）
5. **重大欠陥 0 件**: OFF と比較して、ON 固有の重大な事実誤認（数値・固有名詞の捏造）、指示無視、または出力破綻が **0 件**（文体や表現の揺れは除外）。

### 4.4 MTP ON 確認ゲート（別枠）
6. **Draft 受理率の非劣化**: 64k MTP ON 比較において、ON の draft acceptance rate が OFF 比で **`2.0% pt` 超の低下を示さないこと**。

### 4.5 判定区分
- **opt-in 限定採用 PASS**: §4.1〜§4.3 すべて PASS かつ Gate 1/2 で有意な PP 高速化・TG 非回帰を確認（MTP ON は §4.4 PASS 後に MTP ON 併用を許容）。
- **HOLD / 要調査**: PPL `+0.5%` 超、再現的退行発生、または TG 回帰が確認された場合は、既定 OFF のまま停止し、原因（`Q8_1` 誤差 vs 実装バグ vs `T` 下限）を切り分ける。
