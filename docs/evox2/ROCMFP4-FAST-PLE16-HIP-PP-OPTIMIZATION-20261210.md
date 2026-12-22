# ROCmFP4 FAST PLE16 HIP PP 高速化入口文書（2026-12-10）

本書は、**Qwen3.8-Flash-Next ROCmFP4 FAST PLE16** の HIP Prompt Processing（PP）高速化実験（`HIP-5C-2` 以降）を再開するための単一入口である。長期間にわたった監督ツール開発・実機適格化（`HIP-5B`）の経緯をすべて読み直さなくとも、本来の高速化作業（目的、実モデル基準速度・目標、現行 PP 演算経路、初回 PP-A0 計測ベースライン、高速化候補、次工程）に直接戻れる構成としている。

- **現行到達点（2026-12-14 `HIP-5C-2C-D4-SAVE`）**: `D3`（MH 3 反復 `164.314 → 295.785 tok/s` 約 `1.800×`、MH-Hard 再現的退行 4 件で `HOLD`）に続き、`D4`（WikiText-2 PPL 検証）を完了。`D4A01` Step 1 HOLD（`verbosity=3` による診断ログ不在）を経て `-lv 4` 追加の `Ppl-R1.ps1` で `D4A02` 全 6 Step `Valid=True` 完走。本計測 48 チャンクで OFF `3.9969` → ON `4.0015`（**`+0.1151%`**, `+0.5%` 基準 **`PASS`**）、PP `306.65 → 613.29 tok/s`（**約 `2.000×`**）。ただし MH-Hard 再現的退行 4 件のため **FAST MMQ 正式採用は `HOLD` 維持**。翌日は Neon/Opus 独立レビューから再開し、統合完了後は `HIP-4` TG 直接 dot（長コンテキスト TG 含む）へ進む。詳細は [D4 PPL 検証報告](../../tools/evox2/experiments/hip-5/fast-mmq-d-e-20261213/d4-ppl-validation/D4-PPL-VALIDATION-REPORT.md) および [次工程引継](../../tools/evox2/experiments/hip-5/fast-mmq-d-e-20261213/HANDOVER-NEXT.md)。
- **関連正本**:
  - 現行ステータス: [STATUS.md](STATUS.md)
  - HIP-5C-2C-C-1〜C-4-R7（製品統合・初回実モデル 32k 探索）保存索引・HOLD 累積・次工程引き継ぎ: [fast-mmq-product-2c-c/README.md](../../tools/evox2/experiments/hip-5/fast-mmq-product-2c-c/README.md) · [HOLD-CUMULATIVE-RECORD.md](../../tools/evox2/experiments/hip-5/fast-mmq-product-2c-c/hold-cumulative/HOLD-CUMULATIVE-RECORD.md) · [HANDOVER-NEXT.md](../../tools/evox2/experiments/hip-5/fast-mmq-product-2c-c/HANDOVER-NEXT.md)
  - HIP-5C-2C-A〜B-5（FAST MMQ 限定試作）保存索引・引き継ぎ: [fast-mmq-proto-2c/README.md](../../tools/evox2/experiments/hip-5/fast-mmq-proto-2c/README.md) · [HANDOVER-HIP-5C-2C-C.md](../../tools/evox2/experiments/hip-5/fast-mmq-proto-2c/HANDOVER-HIP-5C-2C-C.md) · [HOLD-PRESERVATION.md](../../tools/evox2/experiments/hip-5/fast-mmq-proto-2c/HOLD-PRESERVATION.md)
  - HIP-5C-2B 一次報告・定常ベースライン・次工程引き継ぎ: [HIP-5C-2B-REPORT.md](../../tools/evox2/experiments/hip-5/r10-qualification/HIP-5C-2B-REPORT.md) · [HIP-5C-2B-HANDOVER-HIP-5C-2C.md](../../tools/evox2/experiments/hip-5/r10-qualification/handover/HIP-5C-2B-HANDOVER-HIP-5C-2C.md) · [op-times.csv](../../tools/evox2/experiments/hip-5/r10-qualification/evidence/hip-5c-2b/r4-pass/op-times.csv) · [steady-statistics.csv](../../tools/evox2/experiments/hip-5/r10-qualification/evidence/hip-5c-2b/r4-pass/steady-statistics.csv) · [performance.json](../../tools/evox2/experiments/hip-5/r10-qualification/evidence/hip-5c-2b/r4-pass/performance.json)
  - HIP-5C-2A 静的調査報告・詳細: [REPORT.md](../../tools/evox2/experiments/hip-5/pp-optimization-2a/REPORT.md) · [CODE-PATHS.md](../../tools/evox2/experiments/hip-5/pp-optimization-2a/CODE-PATHS.md) · [OPTIMIZATION-CANDIDATES.md](../../tools/evox2/experiments/hip-5/pp-optimization-2a/OPTIMIZATION-CANDIDATES.md) · [MEASUREMENT-PLAN.md](../../tools/evox2/experiments/hip-5/pp-optimization-2a/MEASUREMENT-PLAN.md) · [HANDOVER-HIP-5C-2B.md](../../tools/evox2/experiments/hip-5/pp-optimization-2a/HANDOVER-HIP-5C-2B.md)
  - R2F-A〜HIP-5C-1 累積記録: [ROCMFP4-FAST-PLE16-HIP-5B-R2F-HIP5C1-CUMULATIVE-20261210.md](ROCMFP4-FAST-PLE16-HIP-5B-R2F-HIP5C1-CUMULATIVE-20261210.md)
  - HIP-5A 静的分析・コストモデル: [HIP-5A-REPORT.md](../../tools/evox2/experiments/hip-5/static-pp/HIP-5A-REPORT.md)
  - HIP-5C-1 一次報告・性能生データ: [HIP-5C-1-REPORT.md](../../tools/evox2/experiments/hip-5/r10-qualification/HIP-5C-1-REPORT.md) · [performance-metrics.json](../../tools/evox2/experiments/hip-5/r10-qualification/evidence/hip-5c-1/performance-metrics.json)
  - TG 直接 dot 検証記録（HIP-4）: [ROCMFP4-FAST-PLE16-HIP-TG-DIRECT-DOT-VALIDATION-20261206.md](ROCMFP4-FAST-PLE16-HIP-TG-DIRECT-DOT-VALIDATION-20261206.md)
  - 監督ツール・運用規則: [AGENT-RULES.md](automation/AGENT-RULES.md) · [BENCHMARK-RULES.md](automation/BENCHMARK-RULES.md) · [RUNBOOK.md](automation/RUNBOOK.md) · [KNOWN-ISSUES.md](automation/KNOWN-ISSUES.md)
  - E2C2 確定記録・UMA64 比較記録: [E2C2 確定記録](ROCMFP4-FAST-PLE16-HIP-5C-2C-E2C2-FINAL-20261220.md) · [UMA64 比較記録](ROCMFP4-FAST-PLE16-HIP-5C-2C-UMA64-COMPARISON-20261222.md)

---

## A. 本来の目的

EVO-X2（Windows 11 / 96 GiB UMA / Radeon 8060S `gfx1151` / TheRock 10.0.0）上で **Qwen3.8-Flash-Next ROCmFP4 FAST PLE16** の HIP 演算性能を改善する。

1. **HIP-1〜HIP-3（移植成果）**: ROCmFP4 FAST PLE16（約 `93.48 GB`）をほぼ全量 `ROCm0` に配置し、`UMA96GB` 環境で空き物理 RAM 約 `24.1–24.9 GiB` の安全域を維持した動作を確立（基準ソース: `ce6ce3646d7da98b028447b8f42697c78f26f897`）。
2. **HIP-4（TG 直接 dot 成果）**: `M=1`（Token Generation）限定の wave32 直接 dot カーネル（`GGML_HIP_FAST_TG_DIRECT_DOT=1`）を実装し、単体 12 プロセス（`fixed 7.5138x` / `rotate 6.1967x`）および実モデル 32k/64k TG（`2.099x` / `2.000x`）の改善を観測。
3. **HIP-5（PP 高速化の目的）**: TG 直接 dot は `M=1` 限定であり、PP（`ubatch` 単位の多数 token）は依然として F32 展開＋`SGEMM` 経路に留まっている。`HIP-5` はこの **PP ボトルネックを解消し、実モデル PP 速度を実用域へ引き上げること** を目的とする。
4. **製品採用状態と実験状態（2026-12-10 時点）**:
   - **製品ブランチ（`a650d641ee99198543697e1e3913c593059721f7`）**: 変更なし（HIP FP4 未統合）。
   - **TG 直接 dot**: 実験版、`GGML_HIP_FAST_TG_DIRECT_DOT` は **既定 OFF** を維持（製品未統合、全 48 層個別証明・長文品質/MH 回帰・128k/256k 等は未検証）。
   - **PP 高速化**: 設計・最適化実装ともに **未実施**。

---

## B. 元の実モデル性能と暫定目標

保存済み原典（[HIP-4 検証記録 §4.2 / §5](ROCMFP4-FAST-PLE16-HIP-TG-DIRECT-DOT-VALIDATION-20261206.md#42-長文-32k--64k-計測phase-b-hip-4c-4--r1--r2)、[2026-12-05 引き継ぎ §1](ROCMFP4-FAST-PLE16-HIP-PERFORMANCE-HANDOFF-20261205.md#1-実測ベースラインと当面の目標)、[2026-12-06 次工程引き継ぎ §1](ROCMFP4-FAST-PLE16-HIP-PERFORMANCE-NEXT-20261206.md#1-現時点の実測到達点と残余ボトルネック)、[R5 比較記録](R5-QWEN38-TWO-BINARY-MODEL-COMPARISON-2026-10-23.md)）との照合結果は以下のとおり（単位: `tok/s`）。

| 構成 | 32k PP | 32k TG | 64k PP | 64k TG | 原典・比較条件の注記 |
|---|---:|---:|---:|---:|---|
| 旧 IQ3 ROCm | `495.25` | `24.88` | — | — | `B1-2E-E` (`w68/build-h3n`, `UMA96GB`, `--load-mode none`)。別モデル・ロード中空き RAM `4.36 MiB` へ低下。64k は未計測 |
| FAST Vulkan R5 | `422.08` | `27.18` | `277.50` | `26.12` | `R5` (`b11588`, 異バックエンド参考値)。32k は `R5-QWEN38-TWO-BINARY-MODEL-COMPARISON-2026-10-23.md`、64k は 12/05・12/06 引き継ぎ記録と一致 |
| FAST HIP 移植直後 | `247.89` | `10.74` | `235.61` | `10.05` | `B1-2E-D` (`w68/build-h3n`, 別時点・別バイナリ) |
| FAST HIP 直接 dot OFF | `260.91` | `10.75` | `236.64` | `10.08` | `HIP-4C-4` (`32k-off`, SPP HOLD) / `HIP-4C-4-R2` (`64k-off`, PASS), `r4c4/run`, `UMA96GB`, `P-MODE Performance` |
| FAST HIP 直接 dot ON | `260.62` | `22.56` | `234.83` | `20.16` | `HIP-4C-4-R1` (`32k-on` PASS / `64k-on` HOLD + WU Defender 更新外乱可能性), `r4c4/run`, 生成長が OFF と異なる |

※ 上表は運用者側復元メモの全数値について保存済み原典と一致を確認済み（未照合値なし）。ただしモデル（旧 IQ3 vs FAST）、バックエンド（Vulkan vs ROCm）、ビルド・時点・生成トークン数が異なる列が含まれるため、単純同一条件比較とは区別する。

### 32k PP の暫定目標（目標・参考値であり達成可能性は未実証）

- **第 1 目安**: **`350 tok/s` 程度**
- **第 2 目安**: Vulkan R5 相当の **`422 tok/s` 程度**
- **参考上限候補**: 旧 IQ3 ROCm 相当の **`495 tok/s` 程度**

---

## C. 現在の PP 演算経路と問題

`HIP-5A` 静的分析（[HIP-5A-REPORT.md](../../tools/evox2/experiments/hip-5/static-pp/HIP-5A-REPORT.md)）に基づく現行 PP（`MUL_MAT_ID`）の構造：

1. **非空 expert ごとの FAST 重み F32 展開**: packed FAST 重み（型 101）を逐次 F32 一時バッファへ展開。
2. **expert ごとの SGEMM**: 展開済み F32 重みを用いて rocBLAS `SGEMM` を非空 expert ごとに実行。
3. **ID / grouping および起動・同期処理**: expert ID の D2H 転送、CPU grouping、map H2D 転送、多数の kernel/BLAS 起動および同期処理。
4. **モデル規模（`balanced512-fixed`: `T=1024, E=512, K=640, M=2560, slots/token=10`、全 512 expert に各 20 列）の論理アクセス量**:
   - FAST packed payload: **`445,644,800 B/op`**（約 `425.0 MiB`）
   - F32 展開書込み: **`3,355,443,200 B/op`**（約 `3.125 GiB`）
   - SGEMM A 論理読取り: **`3,355,443,200 B/op`**（約 `3.125 GiB`）

> **注意**: 上記 `3.355 GB/op` は論理アクセス量であり、L2/MALL キャッシュや書戻しを含む **実測 DRAM 転送量とは区別する**（実測 DRAM 転送量は未計測）。

---

## D. 初回実測ベースライン（HIP-5C-1）

後継 EXE（`C:\llama-build\automation\d53r11c\runtime\evox2-pp-a0.exe`, SHA-256 `b7f6ccbc41768f389a1b63da0bc92e1da7a051c402d373a9e1448723c9196ff5`, `ce6ce3646` 無変更ベース）による `HIP-5C-1` 正式計測結果（`balanced512-fixed`, `seed=1`, `warmup=0`, `samples=1`, 計 3 dispatch: cold 1 + steady 欄 1 + 検証 replay 1）。

| 計測区間 | 実測時間 | 備考 |
|---|---:|---|
| **Cold op**（初回） | **`187.2162 ms`** | 実効 **`179.23 GFLOP/s`**（`54,696 slot/s`） |
| **Steady 欄の単発 op** | **`46.5488 ms`** | 実効 **`720.84 GFLOP/s`**（`219,984 slot/s`） |
| 数値照合用 replay | `46.9705 ms` | FP64 参照照合用の別 dispatch |
| Worker wall / `main_to_summary` | `1,210 ms` / `1,148.1497 ms` | setup `144.2065`, fixture 生成 `424.6557`, upload `103.2199`, readback `15.8569`, CPU 参照 `87.1198 ms` |

- **計時境界**: 入力準備完了〜同一 backend stream sync 復帰までの単発 op wall。1 op の論理演算量は `2 × 640 × 2560 × 10240 = 33,554,432,000 FLOP`。
- **数値照合・安全適格化**: FP64 参照 **`1,546 / 1,546` 点一致**（不一致 0、全 `26,214,400` 要素有限性確認・非有限 0、output hash `1cf617311d189595`）、実行中新規 System/Application イベント 0、`safety_hold=0`、回復監視 `8.715` 秒（連続 3 点成立）、両終了監査 PASS、内部 census 55 モジュール PASS。
- **重要な解釈上の注意**:
  - 本結果は **`warmup=0, samples=1` の初回単発計測** であり、**定常性能・再現性・高速化倍率は未評価**。
  - **`46.5488 ms` は既存方式の基準値** であり、高速化後の結果ではない。
  - 独立 PP-A0（単層 MoE down 相当 op）の演算時間を実モデル全体の PP `tok/s` と混同しない。

---

## E. 今後の高速化候補（実現可能性・精度・倍率・優先順位は未確定）

1. **F32 展開経路の効率化**: 現行 F32 展開カーネルのメモリアクセス・ベクトル化・一時バッファ削減。
2. **F16 等への展開と対応 GEMM**: 展開先を F16/BF16 に縮小して展開書込み・GEMM 読取り論理量を半減し、`hipBLAS` / `hipBLASLt` 等で実行（精度・数値契約要確認）。
3. **Expert grouping・batched/grouped GEMM・起動回数削減**: 非空 expert ごとの逐次起動・D2H/H2D 同期・grouping オーバーヘッドの削減。
4. **FAST 専用 MMQ / WMMA 等の融合演算**: F32/F16 展開と一時バッファを排し、packed FAST 重みのままタイル化・融合積和（WMMA / MFMA / MMQ 相当）で直接演算。
5. **Vulkan R5 高速経路からの知見移植**: Vulkan R5（32k PP `422.08 tok/s`）におけるデータレイアウト・展開・fusion 構造の HIP 側への適用検討。

---

## F. 次工程（HIP-5C-2A 完了 → HIP-5C-2B 以降）

### F.1 `HIP-5C-2A` 静的調査結果（PASS、2026-12-10）

一次調査報告は [pp-optimization-2a/REPORT.md](../../tools/evox2/experiments/hip-5/pp-optimization-2a/REPORT.md) に原文のまま保存している。要点は以下のとおり：

- **現行 HIP 経路**: `balanced512-fixed` において、**512 回の F32 展開と 512 回の `hipblasSgemm` API 呼出**、CPU `O(E·R)` grouping、**2 回の中間ホスト同期**（`ids` D2H 後、`map` H2D 後）を伴う（同時生存 scratch 約 `131.33 MiB`）。
- **Vulkan R5 高速経路の設計**: GPU grouping（`count_experts.comp`）、`Q8_1` 量子化、圧縮重み（17 B/32 要素）のタイル内復号、融合整数演算（`dotPacked4x8EXT`）、直接 writeback を使用する設計。
- **高速化候補の整理**:
  - **最有力候補（C-4/C-5 統合）**: 既存 `MXFP4` MMQ 骨格（`ggml/src/ggml-cuda/` の RDNA3.5 `gfx1151` `int8` WMMA 含む）を流用した FAST 専用 MMQ。ただし既存 MMQ の **負 ID（`-1` sentinel）処理、FAST 固有 LUT/UE4M3 スケール復号、K 境界、`Q8_1` 数値参照および実モデル品質検証** が必要。
  - **代替候補（C-1）**: F16 展開＋F32 累積・出力の混合精度 `hipblasGemmEx`。
  - **低リスク先行パッチ候補（C-2 最小）**: CPU grouping の `O(E+R)` 化。
- **未確認事項の境界（設計値と実測値の区別）**:
  - Vulkan 実測時の pipeline 発火トレース、HIP MMQ の実機性能、高速化倍率は **未確認**。
  - MMQ の `3 dispatch`、約 `11.3 MiB` scratch 等は **設計上の値** であり、実装・実測済みの値として扱わない。

### F.2 運用者側レビュー補足（次工程への引き継ぎ制約）

1. **CPU grouping と ID D2H の区別**: CPU grouping の `O(E+R)` 化が直接改善するのは CPU grouping 時間であり、ID D2H 転送自体や同期待ちを削減するものではない。両者を区別して計測・評価する。
2. **15% 基準の扱い**: CPU grouping が全体の 15% 以上という選択基準は暫定判断基準であり、実証済みの閾値ではない。
3. **数値検証の二段階分離**: `Q8_1` 参照との一致による実装検証と、元の F32 参照に対する量子化誤差の評価を分離し、既存 F32 契約を無条件に緩和しない。
4. **MXFP4 と FAST の復号差**: 既存 `MXFP4` と FAST はブロックサイズ等（17 B / 32 要素）が共通するが、スケール・LUT の復号は異なる。型登録だけで正しく動作するとみなさない。
5. **計測と試作の進行選択肢**: 定常ベースライン確定を優先する。一方、区間別計測の準備が長期化する場合は、限定 MMQ 試作と直接 A/B 比較を優先する選択肢を残す（安全契約の緩和は行わない）。
6. **ソース差分の事前照合**: 実装対象の clean base（`ce6ce3646d7da98b028447b8f42697c78f26f897`）と、調査で流用元を確認した `main`（`36913ed...`）のソース差を次回実装前に照合する。

### F.3 完了工程 `HIP-5C-2B`（定常ベースライン計測・P-MODE 正式採用、2026-12-11 PASS）

- **使用バイナリ・条件**: 既存後継 EXE（`evox2-pp-a0.exe`, SHA-256 `b7f6ccbc41768f389a1b63da0bc92e1da7a051c402d373a9e1448723c9196ff5`）・必須 16 DLL・memory plan・commit 上限無変更。`balanced512-fixed`（`seed=1`, `T=1024`, `E=512`, `K=640`, `M=2560`）、`cold=1`, `warmup=5`, `steady=20`, `replay=1`（独立 3 プロセス、計 81 dispatch、steady 60 サンプル）。
- **確定ベースライン**:
  - `R3-1`（旧監督版）: cold `182.6308 ms` / steady 中央値 **`46.6083 ms`** / CV `0.638%`
  - `R4-2`（修正後監督版）: cold `178.0501 ms` / steady 中央値 **`46.4916 ms`** / CV `1.187%`
  - `R4-3`（修正後監督版）: cold `174.9715 ms` / steady 中央値 **`46.0527 ms`** / CV `1.061%`
  - **後続 A/B 比較用代表値**: プロセス中央値の中央値 **`46.4916 ms`**（`721.73 GFLOP/s`、`220,255 routed slots/s`）。全 60 点: median `46.45225 ms`、mean `46.376158 ms`、min/max `45.0511 / 47.3269 ms`、IQR `0.64745 ms`、標本 SD `0.501177 ms`、CV `1.081%`。
  - 全 run で FP64 参照 `1,546 / 1,546` 一致、全出力有限、mismatch/nonfinite `0`、output hash `1cf617311d189595`、全監査・両 lock 解放成立。
  - R3-1（旧監督版）と R4-2/R4-3（修正後）は admission 後の P-MODE 観測間隔が異なる（`471 ms` vs `1,408 / 1,428 ms`）。60 点は記述的ベースラインとして採用し、微小性能差の A/B 判定は同じ監督版・同じ boot のペアで行う。実モデル全体の PP `tok/s` とは区別する。
- **P-MODE 限定修正の正式採用（`PMODE-FRESHNESS-1/2`）**: `candidate-source/live/connect.py`（`7143dc7a...`）および `PModeTaskObservation.ps1`（`8b21eb37...`）を正本へ反映。保護済み `\Evox2\PModeProbe` / Program Files / ACL は無変更。
- **旧 HOLD 保全と次工程 `HIP-5C-2C`**: R0（WER 4 組確認待ち）、R1/R2（system commit 増加上限超過 HOLD・オフライン調査）、R3-2（`LastRunTime` 秒単位衝突 HOLD）、`PMODE-FRESHNESS-2` 先行 2 セッションのハーネス HOLD を保全。次工程 `HIP-5C-2C` への引き継ぎは [HIP-5C-2B-HANDOVER-HIP-5C-2C.md](../../tools/evox2/experiments/hip-5/r10-qualification/handover/HIP-5C-2B-HANDOVER-HIP-5C-2C.md) を参照。
- **現時点の未計測項目**: F32 展開/SGEMM/grouping/同期の区間別時間、実測 DRAM 転送量、`ROCm_Host compute buffer` 警告（`435.07 MiB`）および `graph reallocs`（31/63 回）の寄与度、実モデル PP 改善率。
- **監督ツール関連**: 詳細経緯は [R11〜R2E 累積記録](ROCMFP4-FAST-PLE16-HIP-5B-3-R11-R2E-CUMULATIVE-20261210.md) および [R2F〜HIP-5C-1 累積記録](ROCMFP4-FAST-PLE16-HIP-5B-R2F-HIP5C1-CUMULATIVE-20261210.md) を参照。
