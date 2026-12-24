# Evo-X2 documentation index

> **M-03-SAVE（2026-12-24）:** 複数ケース連続計測上位コントローラーの実装候補 3 ファイル（+765 / -0 行、既存変更 0、A1/B バイト一致、UTF-8 BOM 維持）と非 GPU 検証記録（M-03 174 / M-01 54 / M-02 168 / M-19 23 / WindowsResource 3、NTFS 33、Stop/Resume 33、実 Mutex 同一セッション確認・別セッション排他制約、実機 150 操作・タイムアウト 0）を保存。正式採用は保留し **`M-03` は `OPEN` 維持**（System `80096`–`80098` `safety_hold` 未解決、Application 39 件は既知 WER 再掲、公式カーソル未更新）。`M-19`・`M-01`・`M-02` は `CLOSED` 維持。正式配置・有効化・`TOOL-PINS` 更新・GPU 実測は `M-01`〜`M-03` 累積正式配置工程へ引継ぎ。 [M-03 記録](automation/M-03-ATTENDED-BATCH-20261224.md) · [検証結果 TSV](automation/m03-verification-results-20261224.tsv)

> **M-02-SAVE（2026-12-23）:** 既知無害イベント厳密分類（`SecurityCenter ID 15` / `edgeupdate ID 0`、候補 168 / 基準 167 チェック PASS、M-01 両版各 54 チェック PASS、旧 WER 39 テスト PASS、実ログ 6 件監査 PASS・実ログ陽性 SKIP・保存済み実 XML 陽性 PASS、無残留・RAM/commit 回復 PASS）を正式採用・保存し、`M-02` を **`CLOSED`（修正採用・非 GPU 検証完了）** とした。M-02-B での候補ソース追加変更なし。正式配置・有効化・`TOOL-PINS` 更新・GPU 実測は `M-01`〜`M-03` 累積検証へ引継ぎ。`M-19`・`M-01` は `CLOSED` 維持、次工程は `M-03`（`OPEN`）。 [M-02 記録](automation/M-02-KNOWN-BENIGN-EVENTS-20261223.md)

> **M-01-SAVE（2026-12-23）:** `monitor_ended` 終了競合修正（`M-01-A` オフライン回帰 54/28 件 PASS、`M-01-B` Windows PS 5.1 非 GPU `D1`〜`D7` 全 PASS）の最終ソース・テスト・文書を正式採用・保存し、`M-01` を **`CLOSED`（修正採用・非 GPU 検証完了）** とした。正式ランチャー・監視ツールの実機配置・有効化、`TOOL-PINS` 更新、GPU 実測は未実施（`M-01`〜`M-03` 完了後の累積検証で実施）。`M-19` は `CLOSED`（初期対策完了）、`M-02`・`M-03` は `OPEN` 維持、次工程は `M-02`。 [M-01 記録](automation/M-01-MONITOR-LIFECYCLE-20261223.md) · [検証結果 TSV](automation/m01-verification-results-20261223.tsv)

> **M-19-SAVE（2026-12-22）:** 実機調査コマンド安全性改善（`M-19-A` / `B` / `B-R1` 全 Phase PASS）の累積成果（独立診断ツール・スキーマ 2・回帰 23 チェックおよび `AGENT-RULES.md` / `BENCHMARK-RULES.md` / `RUNBOOK.md` 改訂）を正式採用し、`M-19` を初期対策完了・`CLOSED` とした。次工程順序は `M-01` → `M-02` → `M-03`。 [M-19 記録](automation/M-19-INVESTIGATION-SAFETY-20261222.md) · [独立診断ツール](../../tools/evox2/experiments/m19-investigation/README.md)

> **ANTIGRAVITY-PERMISSION-AUDIT-3-SAVE（2026-12-22）:** `_logs/codex` 直下 ZIP ダウンロード自動承認追加と `AGENTS.md` 更新の監査・R1 検証（静的 60/60、正常系自動承認 0 回、境界 3 件手動承認表示、実用採用・残存リスク明記）を保存。`M-19` は `OPEN` 維持、次工程順序は `M-19` → `M-01` → `M-02` → `M-03`。 [AUDIT-3/R1 報告](automation/ANTIGRAVITY-PERMISSION-AUDIT-3-20261222.md)

> **HIP-5C-UMA64-SAVE（2026-12-22）:** 2026-12-21 の UMA64GB 有人計測（B08 Original `mmap` 配置非干渉・安全床評価、B04/B05 UMA64 vs E2C2 UMA96 比較）、残留 PowerShell 異常メモリ消費事例（PID `7448`）、実機調査安全性改善 `M-19` 追加および次工程順序（`M-19` → `M-01` → `M-02` → `M-03`）を保存。 [UMA64 比較記録](ROCMFP4-FAST-PLE16-HIP-5C-2C-UMA64-COMPARISON-20261222.md) · [保存索引](../../tools/evox2/experiments/hip-5/uma64-save-20261222/README.md) · [引継ぎ](../../tools/evox2/experiments/hip-5/uma64-save-20261222/HANDOVER-NEXT.md)

> **HIP-5C-2C-E2C-2-SAVE & TG-HISTORY-AUDIT-1（2026-12-20）:** E2C2 有人計測 17/17 完了・独立再計算・B07 採点（49/56→47/56, D3 一致）・R1D-R1 監視修正（34/34 PASS）・FAST PP MMQ 製品統合承認（既定 OFF・TG direct dot OFF 維持・常用版無変更）・TG 高速化目標/候補調査を保存。 [E2C2 確定記録](ROCMFP4-FAST-PLE16-HIP-5C-2C-E2C2-FINAL-20261220.md) · [TG-HISTORY-AUDIT-1](TG-HISTORY-AUDIT-1-20261220.md) · [保存索引](../../tools/evox2/experiments/hip-5/e2c2-save-20261220/README.md) · [引継ぎ](../../tools/evox2/experiments/hip-5/e2c2-save-20261220/HANDOVER-NEXT.md)

> **HIP-5C-2C-D5CD-SAVE（2026-12-19）** D5C の QSA MTP ON・MMQ 6 件と D5D の Dense 互換性・短文・64k 3 条件を保存。 [D5C](ROCMFP4-FAST-PLE16-HIP-5C-2C-D5C-FINAL-20261219.md) · [D5D](ROCMFP4-FAST-PLE16-HIP-5C-2C-D5D-20261219.md) · [引継ぎ](../../tools/evox2/experiments/hip-5/d5cd-save-20261219/HANDOVER-NEXT.md)

> **現行ステータス入口（2026-12-15）:** 4 軸別の最新状態・製品/実験分離・最小読解セットは **[STATUS.md](STATUS.md)** を参照。PP 高速化再開の入口は **[ROCMFP4-FAST-PLE16-HIP-PP-OPTIMIZATION-20261210.md](ROCMFP4-FAST-PLE16-HIP-PP-OPTIMIZATION-20261210.md)** を参照。

> **HIP-5C-2C-D5B-SAVE（2026-12-15）:** `D5A` 独立レビュー（`F-A01` 特定）・`D5B-1` 方式 A 限定修正（`b77fb184`）・`D5B-2A` `w72` (`b12708`) Windows ビルド・`D5B-2B` 実 GPU 数値回帰 6/6 PASS（`51,942,400` finite, `3,566/3,566` Stage 1、`tail-001` HOLD 別保存、DLL `PENDING_OPERATOR_REVIEW`）・`D5B-2B-R1` 32k PP 非退行 PASS（`506.330` vs `506.337` tok/s、ペア比中央値 `0.999526`）を保存。**FAST MMQ 正式採用 `HOLD`（既定 `OFF`）維持**、次は `D5C`（`MTP ON` 検証）。 [D5 累積記録](ROCMFP4-FAST-PLE16-HIP-5C-2C-D5-CUMULATIVE-20261215.md) · [D5 保存索引](../../tools/evox2/experiments/hip-5/fast-mmq-d5-20261215/README.md) · [次工程引継](../../tools/evox2/experiments/hip-5/fast-mmq-d5-20261215/HANDOVER-NEXT.md)

> **HIP-5C-2C-D3-SAVE（2026-12-14）:** 初回 50 run＋夜間 46 run 計 96 run を独立検証・採点完了（Qwen3.8 66 run 全正常終了）。MH-128k `168/168` 一致、MH-Hard `204/252 -> 207/252`、PP 平均 `164.314 -> 295.785 tok/s`（約 `1.800×`）、64k/128k/256k 要約は ON 固有欠陥なし（256k PP `702.126` 秒短縮）。ただし MH-Hard **再現的退行 4 件** により **FAST MMQ 正式採用は `HOLD`**（`Q8_1` 誤差 vs 実装不具合未確定）。PPL（`llama-perplexity.exe` 最小追加ビルド後）・MTP ON・E-1 累積回帰は未完了。 [D3 独立検証](../../tools/evox2/experiments/hip-5/fast-mmq-d-e-20261213/d3-mh-3rep-longctx/D3-INDEPENDENT-VERIFICATION-REPORT.md) · [D/E 累積記録](ROCMFP4-FAST-PLE16-HIP-5C-2C-DE-CUMULATIVE-20261213.md) · [次工程引継](../../tools/evox2/experiments/hip-5/fast-mmq-d-e-20261213/HANDOVER-NEXT.md)

> **HIP-5C-2C-D/E-SAVE（2026-12-13）:** `D1`（32k PP `R2` OFF `268.73`・ON `507.77/507.82 tok/s`、試行 4 `transfer-heartbeat.json` `Permission denied` で 6 試行未完了）、`D2`（`D-2F` 正式 F1 GPU 数値検証 PASS・追加 26 System32 DLL 運用者承認・原監査 `exit 3` 保全）、`D3`（合同 50 run のうち Qwen3.8 20 run 初回 MH 報告値：MH-128k `56/56`・PP `1.796×`、MH-Hard `68/84 -> 69/84`・PP `1.870×`、原ログ ThinkPad 不在のため独立未検証・3 反復未完了）、`E-0`（移植設計）、`E-1`（隔離候補ブランチ `candidate/hip-5c-2c-e1-product-porting-20261213` `119aeaaab1ad07490f0c1d499a34c42d2ef0bbed`、既定 OFF・TG 直接 dot 不含・Gate 0 残 2 試験 Windows PS 5.1 待ち）を保存。夜間 44 run 完了後に回収・独立採点・製品累積回帰を再開。 [D/E 累積記録](ROCMFP4-FAST-PLE16-HIP-5C-2C-DE-CUMULATIVE-20261213.md) · [D/E 保存索引](../../tools/evox2/experiments/hip-5/fast-mmq-d-e-20261213/README.md) · [次工程引継](../../tools/evox2/experiments/hip-5/fast-mmq-d-e-20261213/HANDOVER-NEXT.md)

> **HIP-5C-2A-SAVE（2026-12-10）:** `HIP-5C-2A`（FAST HIP PP 高速化候補のオフライン静的調査）**PASS** を保存。最有力候補は既存 `MXFP4` 骨格流用 FAST 専用 MMQ（設計値であり実機未検証）、代替候補は混合精度 GemmEx、低リスク先行パッチ候補は CPU grouping `O(E+R)` 化。**`HIP-5C-2B` 未開始、PP 高速化実装未実施・倍率未評価**。 [PP 高速化入口](ROCMFP4-FAST-PLE16-HIP-PP-OPTIMIZATION-20261210.md) · [HIP-5C-2A 報告](../../tools/evox2/experiments/hip-5/pp-optimization-2a/REPORT.md)

> **HIP-5C-1-SAVE 累積保存（2026-12-10）:** `R2F-A`（既知 WER 限定分類 91 PASS / 2 SKIP）・`R2F-B`（実機事前確認 HOLD、限定追加修正 15 PASS）・**`R2F-B-R1`（`small-2-valid` 正式適格化 PASS）**・**`HIP-5C-1`（`balanced512-fixed` 初回正式 PP 性能計測 PASS: cold `187.2162 ms` / steady 欄単発 `46.5488 ms` / `720.84 GFLOP/s`）** を保存（`R2E`・`R2F-B` の旧 HOLD は保持）。**`HIP-5C-2` 未開始、PP 高速化実装未実施・倍率未評価**。 [PP 高速化入口](ROCMFP4-FAST-PLE16-HIP-PP-OPTIMIZATION-20261210.md) · [R2F〜HIP-5C-1 累積記録](ROCMFP4-FAST-PLE16-HIP-5B-R2F-HIP5C1-CUMULATIVE-20261210.md) · [r10-qualification](../../tools/evox2/experiments/hip-5/r10-qualification/README.md)

> **HIP-5B-3-R12-SAVE 累積保存（2026-12-10）:** `R11A`〜`R11D-2-R2E`（13 工程）の累積成果を保存。R11C 後継 EXE（`162,304 B`, `b7f6ccbc...`）ビルド・R11D-1-R1 実 SSH 切断 PASS・案 B（GPU/P-MODE 独立観測）移行・R2B B3-2 実機 PASS を経て、最新 **R2E `small-2-valid` で初の正式 PP-A0 実 GPU 演算 exit 0**（オフライン `51,200/51,200` 点一致・56 module census 照合）を確認。ただし回復中の既知 WER 再掲により **総合 `HOLD`（`unqualified event`）**、**HIP-5C-1 未開始・PP 高速化未実証**。 [R11〜R2E 累積記録](ROCMFP4-FAST-PLE16-HIP-5B-3-R11-R2E-CUMULATIVE-20261210.md) · [r10-qualification](../../tools/evox2/experiments/hip-5/r10-qualification/README.md)

> **HIP-5B-3-R11-SAVE 累積保存（2026-12-08）:** `R3A`（案 A オフライン 58/58 PASS）、`R3B`（案 A B3-2 Windows 実機 PASS、現 boot `72414`、旧案 B 移行不要）、`R4`（PP-A0 起動前確認・**総合 `HOLD`**、PP-A0 演算起動 0 回・HIP-5C 未実施・PP 高速化未実証）、および R4 後の限定設計調査 4 件（`R4-AUDIT` / `DLL-DESIGN` / `RECOVERY-DESIGN` / `INTERNAL-CENSUS-DESIGN`、オフライン試験 32 件）を保存。内部 DLL 採取と SSH 切断対策は設計段階、TG 直接 dot は既定 OFF、製品統合未実施。 [HIP-5B-3 累積記録](ROCMFP4-FAST-PLE16-HIP-5B-3-CUMULATIVE-20261207.md#10-hip-5b-3b-r10b-r3ar4-および限定設計調査-4-件の累積成果2026-12-08-追記) · [r10-qualification](../../tools/evox2/experiments/hip-5/r10-qualification/README.md) · [設計調査 4 件](../../tools/evox2/experiments/hip-5/r10-qualification/design-investigations/README.md)

> **HIP-5B-3-R10 累積保存・GPU 観測設計再評価（2026-12-07）:** HIP-5B-3B-R10A〜R10B-R2 の累積成果と GPU 観測設計再評価を保存。R10A-R2 非 GPU 4 試験は `PASS_LIMITED`、R10B-R2 は単発 GPU probe PASS・B3-2 反復 HOLD の **総合 `HOLD`**（PP-A0 独立 EXE 起動 0 回・HIP-5C 開始不可・PP 高速化未実証）。R10B-R2 `candidate-source` は PP-A0 connector 未配線。 [HIP-5B-3 累積記録](ROCMFP4-FAST-PLE16-HIP-5B-3-CUMULATIVE-20261207.md) · [GPU 観測設計再評価](ROCMFP4-FAST-PLE16-HIP-5B-3-R10-GPU-OBSERVATION-DESIGN-20261207.md)

> **HIP-5 PP 準備（2026-12-06）:** 静的分析・単体ベンチのオフライン検証と R1 の Windows 非GPU適格化を保存。250 ms presence 周期は HOLD、PP の GPU 性能改善は未実証。 [累積記録](ROCMFP4-FAST-PLE16-HIP-PP-PREPARATION-20261206.md)

> **HIP-4C-4-R2 累積検証 / HIP-4C-5 保存（2026-12-06）:**
> ROCmFP4 FAST PLE16 TG 直接 dot（`GGML_HIP_FAST_TG_DIRECT_DOT=1`、**既定 OFF・製品未統合**）は、32k/64k OFF/ON の全 4 条件で推論・終了後回復を確認し、公式判定は 2 件 PASS（`32k-on` `2.099x`, `64k-off`）・2 件 HOLD（`32k-off` SPP, `64k-on` `2.000x` + Defender 更新による性能外乱の可能性）。全 48 層証明・128k/256k・長文品質/MH 回帰は未検証。`HIP-4C-5` は成果保存および BACKLOG 整理工程。詳細は [ROCMFP4-FAST-PLE16-HIP-TG-DIRECT-DOT-VALIDATION-20261206.md](ROCMFP4-FAST-PLE16-HIP-TG-DIRECT-DOT-VALIDATION-20261206.md)、[BENCHMARK-AND-MONITORING-BACKLOG-20261206.md](BENCHMARK-AND-MONITORING-BACKLOG-20261206.md)、[ROCMFP4-FAST-PLE16-HIP-PERFORMANCE-NEXT-20261206.md](ROCMFP4-FAST-PLE16-HIP-PERFORMANCE-NEXT-20261206.md)、[tools/evox2/experiments/hip-4/README.md](../../tools/evox2/experiments/hip-4/README.md) を参照。

> **共通文書と安全制約（P0）:**
> 作業前は [STATUS.md](STATUS.md)、[AGENT-RULES.md](automation/AGENT-RULES.md)、[実機のビルド環境](automation/EVOX2-ENVIRONMENT.md)、[RUNBOOK.md](automation/RUNBOOK.md)、[既知の問題](automation/KNOWN-ISSUES.md) を参照する。自動 backend-op 実行・`-RunBackendTest` は禁止。また、旧 IQ3（`UnslothOriginal`）`UMA96GB / --load-mode none` の無人再計測は禁止（`B1-2E-E` で空き RAM `4.36 MiB`・`<4 GiB` 79 サンプル発生、標準計測経路の 4 GiB 自動強制停止は未実装、`BL-MEM-01` の対策は PP-A0 限定）。
> b12651 ベースライン、COMMON-001、ROCmFP4 FAST Vulkan、PR #30904 移植前調査、IQ2_S MatVec 実験の確定記録は [基準計測・検証記録の索引](BASELINE.md) を参照する。

> **文書ファイル名の整理（2026-11-24）:** バージョン固有の実験・計測・調査は `R2-` ～ `R6-` / `V1-` を先頭に付ける。旧ファイル名との対応、履歴ブランチとの比較方法は [DOCUMENT-NAMING.md](DOCUMENT-NAMING.md) を参照。汎用ビルド手順・運用ルール・横断ログは従来の名前を維持する。ベースラインの横断入口は [BASELINE.md](BASELINE.md)。

## Historical checkpoints (r5 / r6)

> **2026-11-23 の作業状況（歴史的チェックポイント）:** [文書・ブランチ差分の統合状況と作業ステータス](DOCUMENTATION-RECONCILIATION-2026-11-23.md)を参照。**下の 2026-10-25 以前のブロックは歴史的チェックポイントであり、現行の作業順ではない。**

> **[HISTORICAL 2026-10-25] r6 execution order (supersedes the historical r5/V1 'next' notice):** r6 is bootstrapped on locked upstream b11870. Follow [the fixed r6 patch and measurement-gate plan](R6-INTEGRATION-EXECUTION-PLAN-2026-10-25.md): clean Vulkan/ROCm → COMMON-001 → ROCmFPx Vulkan → MTP compatibility → VULKAN-002 → DENSE → NOOP → Stage-B → flatten → final Qwen/Gemma checks. IQ3 original is measured only around PLE16 migration; IQ3 split PLE16 and, after support, ROCmFP4 are primary benchmarks. IQ4/huihui/Gemma4 are deferred until the integrated candidate, except a necessary clean-build compatibility probe. r5 research documents remain historical evidence; no new optimization experiments enter this first r6 integration.

> **r6 S4 complete / S5 in progress (2026-10-26):** [S4 Vulkan QSA grouped-union audit and full Windows results](R6-QSA-UNION-S4-IMPLEMENTATION-2026-10-25.md) are **12/12 PASS**, with approximately **+6% PP at 64k and +22% at 128k** across IQ3 PLE16 and ROCmFP4 FAST PLE16, and minimal TG change. Keep union **opt-in/default OFF** until S7. Next: [S5 MTP-DENSE-001 upstream audit, isolated implementation and Windows acceptance plan](R6-MTP-DENSE-S5-IMPLEMENTATION-2026-10-26.md). S5 is not yet Windows-validated, and NOOP/Stage-B/flatten are not included.

> **Output-content comparison (2026-10-24):** The planned Qwen3.8 quantization/abliteration comparison was completed as a five-model summary study; its results and run index are in [evox2-llm-experiments / summary-prompt-variation](https://github.com/ariera-j/evox2-llm-experiments/tree/main/benchmarks/summary-prompt-variation). This implementation repository retains only the reference and historical plan.

> **2026-10-24 huihui UD-IQ4_XS PLE16 128k PASS:** [actual Windows log-backed results and four-model next steps](R5-HUIHUI-IQ4XS-PLE16-VALIDATION-2026-10-24.md) — 87.24 GiB model, Vulkan COMMON-001 b11521 full-GPU 4k–128k allocation gates, 126,253-token paper input + 256-token generation, PP 183.26/TG 22.73 tok/s and no truncation; ROCm retains ~26.82 GiB PLE on CPU. User's next comparison: Unsloth UD-IQ4_XS original PLE16 smoke, four-model output-detail/v1 tests on ROCmFPx-capable r5 build, then exact-input recheck after the future integrated candidate. Existing integration order unchanged.

> **2026-10-24 PLE16 converter tools restored:** [model conversion README](../../tools/evox2/model/README.md) covers the r2-derived Python head splitter adapted to r5 gguf-py, r3-style PowerShell wrapper, metadata/payload verification and non-writing preflight for the huihui IQ4_XS GGUF. These are **model preparation tools only**: no model was converted or tested on Windows by this commit; stable r5 inference source is unchanged. Converted split heads need COMMON-001 or equivalent loader support, not b11517 clean.



> **2026-10-21 post-integration optimization research:** [R5-POST-INTEGRATION-OPTIMIZATION-PLAN-2026-10-21.md](R5-POST-INTEGRATION-OPTIMIZATION-PLAN-2026-10-21.md) is the canonical point-in-time priority document for **after** the next integrated build is complete. It consolidates s1/Strata plus halo-box, tetherto, Gufo Windows, pwilkin and wider upstream/fork research. The current integration plan remains authoritative first; re-check upstream/fork/PR state when post-integration optimization actually begins.

> **2026-10-20 docs + tools staging only — integration target ~2026-10-25/26:** [r5 collected investigation reports and 26 diagnostic scripts/plans/tests](R5-RESEARCH-ASSET-INVENTORY-2026-10-20.md) are now indexed centrally. Earlier reports were already synced; 5 missing reports and 26 opt-in research assets were added with no inference-source or existing benchmark-tool changes. The latest-upstream integration is **deferred** until around Oct 25–26 and requires a separate user go-ahead; stable r5 is **not** an integrated Stage-B/flatten runtime. P-MODE/ADLX local uncommitted work is a separate sync check.

**Current handoff (2026-10-19):** [Research and new-upstream integration plan, flatten RGP procedure, external s1/Strata watch](R5-RESEARCH-AND-INTEGRATION-PLAN-2026-10-19.md). Authoritative 10/16 flatten ABBA, RGP plan and build provenance remain [on the dedicated investigation branch](https://github.com/ariera-j/llama.cpp-evox2-windows/blob/22e4b1f09ce35509ad2d1da0d613546676e69435/docs/evox2/R5-MTP-EH-PROJ-FLATTEN-IMPLEMENTATION-2026-10-16.md). **This stable branch has documentation only for Stage B / flatten; the source remains experimental.**


This directory contains downstream documentation for the Windows Evo-X2 work in this repository.

## Completed research documentation and sync rule — 2026-10-12

**`r5/upstream-refresh-20261009` is the canonical home for completed r5 research documents**, but is **not an integrated optimized runtime**. A report in `docs/evox2/` does *not* by itself imply that its experimental inference source, tests, flags, or build configuration are in stable; explicitly integrated measurement tooling (for example ADLX/P-MODE) is called out separately. [PATCHES.md](PATCHES.md) explicitly separates pinned stable source from experiment-branch source and the scope of validation.

Find research results here:

- **Source and verification matrix:** [PATCHES.md](PATCHES.md); **current integration order:** [R5-INTEGRATION-PLAN-2026-10-21.md](R5-INTEGRATION-PLAN-2026-10-21.md); **post-integration optimization priority snapshot:** [R5-POST-INTEGRATION-OPTIMIZATION-PLAN-2026-10-21.md](R5-POST-INTEGRATION-OPTIMIZATION-PLAN-2026-10-21.md). [ROADMAP.md](ROADMAP.md) remains the chronological roadmap/index.
- **MTP-DENSE-001:** [r5 candidate implementation and 64k–256k Vulkan/ROCm measurements](R5-MTP-DENSE-INDEXER-PORT-2026-10-11.md); actual source stays on `investigation/r5-mtp-dense-indexer-20261011`.
- **MTP-NOOP-001:** [implementation + correctness gates](R5-MTP-NOOP-IMPLEMENTATION-2026-10-12.md), [Vulkan 64k–256k](R5-MTP-NOOP-VULKAN-VALIDATION-2026-10-12.md), [ROCm 64k–256k](R5-MTP-NOOP-ROCM-VALIDATION-2026-10-12.md), [ROCm 128k detail](R5-MTP-NOOP-ROCM-128K-2026-10-12.md); source/tests/scripts stay on `investigation/r5-mtp-noop-20261012`.
- **MTP ON PP investigation (2026-10-13):** [source trace, 64k/128k OFF/ON baselines, opt-in phase-tracing plan and r2 MTP-QSA no-port decision](R5-MTP-PP-INVESTIGATION-PLAN-2026-10-13.md). Source diagnostics belong only to `investigation/r5-mtp-pp-trace-20261013`; stable r5 carries **documentation only**.
- **MTP Stage-B K/V-only Draft FA-bypass (2026-10-14, b11618 64k ABBA / 128k A/B + MTP-OFF control pass):** [Stage-B implementation, exact K/V cache-write transforms, v2 active-graph diagnostic and Windows stop gates](R5-MTP-PP-KV-CROP-STAGE1-IMPLEMENTATION-2026-10-14.md#stage-b-implementation-dense-draft-kv-only-no-fa-graph-root--2026-10-14). Implementation and tests exist only on `investigation/r5-mtp-pp-kv-crop-stage1-20261014`; use the new `R5MtpKvOnlyVulkan` BuildKey, and b11618 active graph validates ON fa=0 and K/V writes 1/1 with identical short output; 64k ABBA with diagnostics disabled also passed: PP +3.63%, TG +2.38%, exact output bytes/acceptance, increasing PP benefit at long KV. 128k A/B additionally passes with PP +6.68%, TG +1.36% inconclusive and exact output/acceptance parity. Historical b11560 MTP OFF is faster but NOT a same-binary baseline; measure MTP OFF on b11618 before declaring full MTP PP overhead fixed. Same-build MTP OFF128k=305.98 PP /23.74 TG vs Stage B ON296.63/23.79, a remaining 13.01s PP penalty. Historical b11560 OFF335.455 PP is 8.79% faster than current OFF: prioritize old-binary contemporary rerun to isolate drift. Draft KV numeric parity/RGP still unverified. Stable r5 inference source unchanged.
- **MTP Stage-A Draft KV prefill graph crop (2026-10-14, 64k functional smoke passed; crop active but FA still present):** [opt-in implementation report, future upstream/Vision caveats, Windows build and A/B instructions](R5-MTP-PP-KV-CROP-STAGE1-IMPLEMENTATION-2026-10-14.md); source/tests/plan live **only** on [`investigation/r5-mtp-pp-kv-crop-stage1-20261014`](https://github.com/ariera-j/llama.cpp-evox2-windows/tree/df74d2f221d651ce3916973819f92d37fff94ab3). Stable inference source unchanged. A dedicated active-Draft-graph diagnostic was added subsequently on the experiment branch (`LLAMA_MTP_KV_CROP_DIAG=1` and `stage1-diag-short`); Vulkan b11608 was built and run: active graph 133→44 nodes, but Flash Attention remains 1 node. K/V-name matching needs correction; the next experiment should bypass `build_attn_mha()` while preserving K/V writes.
- **ADLX / display / power / P-MODE instrumentation (2026-10-15):** [automatic ADLX validation, overhead ABBA, P-MODE performance split, ACPI-WMI raw/event mapping, ImagesShow analysis and end-to-end benchmark validation](R5-ADLX-PMODE-VALIDATION-2026-10-15.md). The validated ADLX/P-MODE measurement tooling is now included in canonical r5; inference optimization source remains unchanged.
- **Earlier MTP controls and compatibility:** [Unsloth sidecar](R5-COMMON002-DENSE-MTP-COMPAT-2026-10-11.md), [Vulkan](R5-MTP-VULKAN-64K128K-ABBA-2026-10-11.md) and [ROCm](R5-MTP-ROCM-64K128K-ABBA-2026-10-11.md) baseline measurements, [r2–r5 recheck](R5-MTP-TG-R2-R5-RECHECK-2026-10-11.md), [Agention FP4 risks](R5-MTP-AGENTION-FP4-INTERACTION-2026-10-11.md).

**Repeatable documentation sync:** finish the experiment report with the branch name, actual *compiled* commit/build/binary fingerprint, conditions and raw log ZIP checksums; at a test milestone, copy the **finalized documentation files only** onto this docs home. Merge **content** of PATCHES/ROADMAP/README rather than replacing canonical indices blindly. **Do not merge/cherry-pick a source experiment into stable simply to sync docs**, and do not overwrite stable-specific investigation logs or upstream pins. Keep original raw ZIPs external to Git, linked by file name/sha. Time-stamped historical “NEXT” messages are snapshots, not current instructions. Choose the next stable docs home explicitly at a future refresh instead of implicitly scattering new reports.

## Historical r5/r6 refresh note (see STATUS.md for current state)

r5 began as a clean upstream-first refresh pinned at `de7fa0a3c6a2e1b4cd9f22eb8d6bf5b12dbdb63b`. Documentation/tooling were imported from r4 `bddf73442c24545879c9acadc078ba5b2c3cb7d8`. Since the clean baseline, r5 has selectively added COMMON-001, real-prompt llama-bench and opt-in Vulkan QSA grouped union/statistics. **Windows Vulkan/ROCm builds, model-loading and the 64k/128k corpus PP comparison were validated by 2026-10-10**; read the dated r5 reports for exact builds and gates.

[CURRENT-REFRESH.json](CURRENT-REFRESH.json) is preserved as a frozen historical snapshot from the r6 bootstrap (`2026-10-25`); see **[STATUS.md](STATUS.md)** for the current project state. Historical r5/r6 bootstrap context: [R5-REFRESH-2026-10-09.md](R5-REFRESH-2026-10-09.md) and [UPSTREAM-REFRESH.md](UPSTREAM-REFRESH.md).

The validated r3 comparison branch and the [r4 checkpoint](R4-CHECKPOINT-2026-10-09.md) remain available. Their implemented patches and results do not describe the initial r5 source.

Use the same source revision for Vulkan and ROCm. Re-port only downstream changes justified by the clean baseline and the roadmap.

### Research lane and integrated lane (historical 2026-10-11 policy vs 2026-10-29 publication)

This is a hobby research project: pinned research branches are allowed to run until a hypothesis is closed even if upstream refreshes weekly. On each research branch, COMMON-001 is restored to compare PLE16 models; additional downstream patches are applied only when relevant to that particular investigation.

The first public r6 source tag (`evox2-integrated-2026-10-29`) and Vulkan preview ZIP were published on `2026-10-29`, and the separate `b12651` product branch (`a650d641...`) is active for internal validation; see [STATUS.md](STATUS.md), [INTEGRATION-POLICY.md](INTEGRATION-POLICY.md), [INTEGRATED-RELEASES.md](INTEGRATED-RELEASES.md), and [PATCHES.md](PATCHES.md).

## Target machine

Primary validation machine:

```text
GMKtec Evo-X2
AMD Ryzen AI Max+ 395
Radeon 8060S
GPU architecture: gfx1151
System memory: 128 GB unified memory
Typical BIOS UMA allocation used for long-context tests: 96 GB
Windows 11
```

The manual `96GB` label used in benchmark files describes the configured test condition. Benchmark scripts should not pretend to detect the BIOS setting automatically unless they actually do so.

## Current toolchains

Authoritative machine and toolchain records are maintained in **[automation/EVOX2-ENVIRONMENT.md](automation/EVOX2-ENVIRONMENT.md)**. Current `b12651` verified configuration (historical r3/r5 builds used LLVM/Clang `20.1.8`, CMake `4.3.1`, Ninja `1.13.2`, Adrenalin `26.8.1`):

### Vulkan (b12651)

```text
VS2022 x64 Native Tools host (MSVC 14.44.35207) + VS2026 LLVM/Clang 22.1.3
LLVM OpenMP 22.1.8
Vulkan SDK 1.4.357.0
CMake 3.31.6-msvc6
Ninja 1.12.1
Adrenalin 26.11.2 (Display Driver 32.0.32029.2010)
```

### ROCm (b12651)

```text
ROCm 10.0.0 / TheRock
ROCm compiler: AMD Clang 23.0.0git
Visual Studio 2022 Build Tools (MSVC 14.44.35207)
CMake 3.31.6-msvc6 / Ninja 1.12.1
GPU target: gfx1151
```

ROCm 10.0 requires the `device-gfx1151` package for the rocBLAS/Tensile runtime data used by real model inference.

## Repository policy for downstream files

The normal upstream source tree and documentation are kept as intact as practical.

Downstream-specific material is concentrated in:

```text
docs/evox2/
tools/evox2/
```

The root `README.md` is downstream-specific.

Upstream instruction files are retained unchanged. The pinned upstream AGENTS.md explicitly excludes another repository or fork from its contribution rules. Re-check its actual scope at each refresh; this downstream repository uses the Evo-X2 procedures here.

## Tooling layout

The build/benchmark tooling began from the pinned r4 checkpoint and now also includes r5 measurement additions validated through 2026-10-15:

```text
tools/evox2/
├─ adlx-gpu-monitor/       # native ADLX GPU telemetry helper
├─ pmode/                  # read-only P-MODE probe + scheduled-task setup
├─ build/
│  ├─ Build-Vulkan.ps1
│  ├─ Build-ROCm.ps1
│  ├─ Evox2.Build.psm1
│  ├─ Evox2.DependencyCache.psm1
│  └─ README.md
├─ benchmark/
│  ├─ Evox2.Benchmark.psm1
│  ├─ Measure-LlamaCli.ps1
│  ├─ Measure-LlamaBench.ps1
│  ├─ Monitor-LlamaProcess.ps1
│  ├─ Invoke-BenchmarkMatrix.ps1
│  └─ configs/
└─ lib/
   └─ Evox2.Common.psm1
```

The clean plan is `benchmark/configs/qwen38-clean.psd1`; dated r3/r4 plans are historical references. Copy `local.clean.example.psd1` to ignored `local.psd1`, point `CleanVulkan` / `CleanROCm` at the new binaries, and reuse the actual model/input paths. Leave `LogRoot` empty for logs in the new worktree.

Use explicit `-BuildDir .\build-vulkan-clean` / `.\build-rocm-clean`; imported wrappers retain historical r4 defaults. See the dated r5 handoff before running imported experimental tests.

Build wrappers write `evox2-build.json` manifests and can reuse a shared
dependency cache outside the repository. Benchmark wrappers consume detected
runtime/build facts rather than trusting lookup-key labels.

## Documentation map

- [STATUS.md](STATUS.md): single current-status entry point and four-axis separation
- [CURRENT-REFRESH.json](CURRENT-REFRESH.json): frozen historical r6 bootstrap snapshot (`2026-10-25`)
- [INTEGRATION-POLICY.md](INTEGRATION-POLICY.md): optional upstream intake, selective porting and integrated-snapshot policy
- [INTEGRATED-RELEASES.md](INTEGRATED-RELEASES.md): integrated snapshot and release index (`evox2-integrated-2026-10-29` published; `b12651` active product branch unreleased)
- [AI-AGENT-EVALUATION-20261127.md](AI-AGENT-EVALUATION-20261127.md): AI agent evaluation and failure/approval records (through HIP-5B-3B-R9 and Opus R3 investigation)
- [EVOX2-UNEXPECTED-WINDOWS-RESTART-INCIDENT-LOG.md](EVOX2-UNEXPECTED-WINDOWS-RESTART-INCIDENT-LOG.md): ongoing unexpected Windows restart & manual-recovery hard-freeze ledger
- [INCIDENT-20261126-M005.md](automation/INCIDENT-20261126-M005.md): 2026-11-26 M005 hard-freeze incident report
- [ADRENALIN-UPDATE-COMPARISON-20261126.md](automation/ADRENALIN-UPDATE-COMPARISON-20261126.md): Adrenalin 26.8.1 -> 26.11.2 update comparison
- [PMODE-PROBE.md](automation/PMODE-PROBE.md): protected P-MODE read-only probe operation
- [UPSTREAM-OPTIMIZATION-REVIEW-2026-11-26.md](UPSTREAM-OPTIMIZATION-REVIEW-2026-11-26.md) · [B12651-ANTIGRAVITY-OPTIMIZATION-REVIEW-20261127.md](B12651-ANTIGRAVITY-OPTIMIZATION-REVIEW-20261127.md): b12651 upstream optimization reviews
- [DIAGNOSTIC-CODE-INVENTORY-2026-11-24.md](DIAGNOSTIC-CODE-INVENTORY-2026-11-24.md) · [BRANCH-ARCHIVE-INVENTORY-2026-11-23.md](BRANCH-ARCHIVE-INVENTORY-2026-11-23.md): diagnostic code and branch archive inventories
- [R5-REFRESH-2026-10-09.md](R5-REFRESH-2026-10-09.md): r5 bootstrap and pending validation gates
- [UPSTREAM-REFRESH.md](UPSTREAM-REFRESH.md): reusable branch/import/verification procedure
- [R4-CHECKPOINT-2026-10-09.md](R4-CHECKPOINT-2026-10-09.md): current r4 implementation state, open gates, investigation heads and r5 validation decision
- [PERFORMANCE-RESEARCH-LOG.md](PERFORMANCE-RESEARCH-LOG.md): upstream/model/engine research and the latest priority rationale
- [ROADMAP.md](ROADMAP.md): current optimization order and upstream-refresh policy
- [R4-R5-BASELINE.md](R4-R5-BASELINE.md): current pending validation gates and preserved r4/r3 measurements
- [BUILD-VULKAN-WINDOWS.md](BUILD-VULKAN-WINDOWS.md): Vulkan build procedure
- [BUILD-ROCM-WINDOWS.md](BUILD-ROCM-WINDOWS.md): ROCm 10.0 / TheRock build and runtime procedure
- [BENCHMARK-RULES.md](automation/BENCHMARK-RULES.md) — required policy for planning, running, monitoring and recording performance measurements
- [BENCHMARK-MATRIX-B12651.md](automation/BENCHMARK-MATRIX-B12651.md) — b12651 Matrix port, local configuration and non-inference validation
- [BENCHMARK-MONITORING-B12651.md](automation/BENCHMARK-MONITORING-B12651.md) — partial telemetry, output compatibility and SSH verification
- [BENCHMARK-RAM-DETAIL-B12651.md](automation/BENCHMARK-RAM-DETAIL-B12651.md) — pre/post memory sampling, phase markers and pulse capture validation
- [BENCHMARK-MATRIX-ROUNDS-B12651.md](automation/BENCHMARK-MATRIX-ROUNDS-B12651.md) — independent rounds, matched comparisons and monitoring overhead
- [BENCHMARK-INTEGRATION.md](automation/BENCHMARK-INTEGRATION.md) — standard benchmark tools and current integration status
- [BUILD-INTEGRATION.md](automation/BUILD-INTEGRATION.md) — standard build tools and Vulkan/ROCm release verification
- [BUILD-VALIDATION-20261126.md](automation/BUILD-VALIDATION-20261126.md) — current standard build and manifest validation
- [BUILD-IMPROVEMENTS-20261126.md](automation/BUILD-IMPROVEMENTS-20261126.md) — worktree, runtime dependencies and build state design
- [BENCHMARKING.md](BENCHMARKING.md) — historical long-context workload, throughput metrics and baseline references
- [R5-ADLX-PMODE-VALIDATION-2026-10-15.md](R5-ADLX-PMODE-VALIDATION-2026-10-15.md): ADLX benchmark integration/overhead, display/power-state validation and Evo-X2 P-MODE performance + WMI/event mapping
- [PATCHES.md](PATCHES.md): downstream patch registry and status
- [R5-MTP-PP-INVESTIGATION-PLAN-2026-10-13.md](R5-MTP-PP-INVESTIGATION-PLAN-2026-10-13.md): MTP ON prompt-wall slowdown breakdown plan and historical r2 QSA re-evaluation
- [R5-MTP-PP-TRACE-VULKAN-64K-2026-10-13.md](R5-MTP-PP-TRACE-VULKAN-64K-2026-10-13.md): verified b11569 Windows short/64k MTP PP phase diagnostic, draft depth trend and resource I/O caveat
- [R5-MTP-PP-TRACE-IMPLEMENTATION-2026-10-13.md](R5-MTP-PP-TRACE-IMPLEMENTATION-2026-10-13.md): isolated phase-tracing implementation, source/measurement boundaries and Windows validation gates; experimental source remains outside stable inference code.
- [R5-MTP-PP-TRACE-VULKAN-128K-2026-10-13.md](R5-MTP-PP-TRACE-VULKAN-128K-2026-10-13.md): same-binary b11569 128k Vulkan OFF/ON trace, stage/NextN wait depth trends and GPU-attribution boundary
- [R5-MTP-PP-VULKAN-SOURCE-RGP-PLAN-2026-10-13.md](R5-MTP-PP-VULKAN-SOURCE-RGP-PLAN-2026-10-13.md): pinned r5 target NextN final-layer crop, draft dense FA, Vulkan pinned-host readback/fallback, and bounded RGP evidence gate
- [2026-10-14 Draft K/V-only follow-up](R5-MTP-PP-VULKAN-OPTIMIZATION-SOURCE-REVIEW-2026-10-14.md#continuation-checkpoint--2026-10-14-outputfalse-is-not-a-kv-only-execution-mode): confirms zero Draft catch-up output flags do not suppress full-row FA/FFN; records implementation/correctness gates and keeps RGP evidence provenance.
- [R5-MTP-PP-VULKAN-OPTIMIZATION-SOURCE-REVIEW-2026-10-14.md](R5-MTP-PP-VULKAN-OPTIMIZATION-SOURCE-REVIEW-2026-10-14.md): RGP-grounded Vulkan PP candidate ranking, one-layer Draft KV-only graph dependency review and ROCm-before-implementation decision
- [R5-MTP-PP-RGP-MARKERS-IMPLEMENTATION-2026-10-14.md](R5-MTP-PP-RGP-MARKERS-IMPLEMENTATION-2026-10-14.md): Vulkan debug labels b11577 validated; extended b11587 captured both Target and Draft FA/MoE GPU events. Experimental source remains on the investigation branch.
- [R5-MTP-PP-RGP-DISPATCH-CALIBRATION-2026-10-14.md](R5-MTP-PP-RGP-DISPATCH-CALIBRATION-2026-10-14.md): opt-in dispatch ordinal logger; **b11587 RGP confirms Draft dense FA 139.918/139.159ms GPU per 1024 queries at KV=50176/51200, mask ~1.1ms, plus separate draft projection ~57ms**.
- [R4-BUILD-LOAD-VALIDATION-2026-10-03.md](R4-BUILD-LOAD-VALIDATION-2026-10-03.md): build/load results and ROCm test discrepancy

### ROCmFP4 / ROCmFPX HIP records

- [ROCM-002 (D0-5) final regression validation (2026-11-28)](B12651-ROCM002-FINAL-REGRESSION-20261128.md)
- [HIP-4 TG direct-dot cumulative validation (HIP-4A..4C-4-R2, 2026-12-06)](ROCMFP4-FAST-PLE16-HIP-TG-DIRECT-DOT-VALIDATION-20261206.md)
- [HIP-4 next PP investigation & docs audit handoff (2026-12-06)](ROCMFP4-FAST-PLE16-HIP-PERFORMANCE-NEXT-20261206.md)
- [HIP-5B-3 cumulative record (HIP-5B-3A..3B-R9, Opus investigation, 2026-12-07)](ROCMFP4-FAST-PLE16-HIP-5B-3-CUMULATIVE-20261207.md)
- [HIP-5 PP preparation and Windows non-GPU qualification (2026-12-06)](ROCMFP4-FAST-PLE16-HIP-PP-PREPARATION-20261206.md)
- [Benchmark & monitoring BACKLOG (42 items, 2026-12-06)](BENCHMARK-AND-MONITORING-BACKLOG-20261206.md)
- [HIP-I3-B1-2..B1-2E-E cumulative validation (2026-12-05)](B12651-ROCMFP4-HIP-I3-B1-2-VALIDATION-20261205.md)
- [HIP-I3-C3 cumulative validation (2026-12-04)](B12651-ROCMFP4-HIP-I3-C3-VALIDATION-20261204.md)
- [HIP-2E-4A scheduler placement investigation and preservation status](B12651-ROCMFP4-HIP2E4A-INVESTIGATION-STATUS-20261129.md)
- [HIP-3A FP3 GET_ROWS implementation](B12651-ROCMFP4-HIP3A-IMPLEMENTATION-20261129.md)
- [HIP-3B independent reviews](B12651-ROCMFP4-HIP3B-INDEPENDENT-REVIEW-20261129.md) ([Neon Cloud full review](B12651-ROCMFP4-HIP3B-NEON-CLOUD-REVIEW-20261129.md))
- [HIP-3B-1 fixes and HIP-3C / HIP-3D handoff](B12651-ROCMFP4-HIP3B1-REVIEW-FIXES-20261129.md)
- [HIP-3C-1 preflight stop and HIP-3C-1A dependency audit exception](B12651-ROCMFP4-HIP3C1-PREFLIGHT-AUDIT-20261129.md)
- [HIP-3C FP3 GET_ROWS Windows HIP Release build](B12651-ROCMFP4-HIP3C-BUILD-20261129.md)
- [HIP-3D/E FP3 GET_ROWS limited serial GPU validation](B12651-ROCMFP4-HIP3DE-VALIDATION-20261129.md) ([supervisor tools and 36 raw logs](../../tools/evox2/experiments/hip3d/README.md))
- [HIP-I1/I2 HIP-2/3 cumulative 23-case GPU validation](B12651-ROCMFP4-HIP-I1-I2-CUMULATIVE-VALIDATION-20261129.md) ([supervisor tools, pre-audit, and 92 raw logs](../../tools/evox2/experiments/hip-i/README.md))
- [HIP-I3-A..C2 model-load diagnostic design, external supervisor, and Windows non-model validation](B12651-ROCMFP4-HIP-I3ABC2-VALIDATION-20261130.md) ([design, B1/B1-1, B2/B2-1, C2-A..D4-B artifacts and 25 raw logs](../../tools/evox2/experiments/hip-i3/README.md)) — HIP-2/3 cumulative 23-case regression: PASS; HIP-I3 diagnostics: source-implemented & offline-verified, unbuilt; Windows non-model supervision: PASS; live monitoring & model supervision wiring: unimplemented; real model load: HOLD; product integration: not performed.

## Historical investigation documents imported from r4 (2026-10-10)

These records were copied from the two now-superseded `investigation/` branches **with the original experiment narrative preserved**. Their opening/closing annotations describe the later r5 ports and point to the current comparisons. The original investigations refer to older b11427/b11433 code, environment flags, and some different source-text slices; do not reuse them as current r5 settings.

- [R4-LLAMA-BENCH-REAL-PROMPT-2026-10-07.md](R4-LLAMA-BENCH-REAL-PROMPT-2026-10-07.md): real-file llama-bench semantics, r4 64k/256k real-vs-random PP comparisons, b11433 OFF rank reversal and related MoE tile caveats
- [R4-VULKAN002-QSA-UNION-STATS-2026-10-08.md](R4-VULKAN002-QSA-UNION-STATS-2026-10-08.md): original diagnostic design, CSV column meanings, group-weighted aggregation, 64k/256k union figures and error/overhead caveats

Original fixed investigation heads: `investigation/llama-bench-real-prompt-20261007` `e3466e8fa769928140f81c93c84889860732ff82` and `investigation/vulkan-qsa-union-stats-20261008` `979ef17eeff14440a58c866a966b355a1b63b17e`.

Both donor investigations were **selectively ported to r5** rather than merge-committed: real-prompt llama-bench is documented in [R5-LLAMA-BENCH-REAL-PROMPT-PORT-2026-10-09.md](R5-LLAMA-BENCH-REAL-PROMPT-PORT-2026-10-09.md), and optional union statistics in [R5-VULKAN002-UNION-STATS-IMPLEMENTATION-2026-10-09.md](R5-VULKAN002-UNION-STATS-IMPLEMENTATION-2026-10-09.md). Their old branches are superseded despite divergent ancestry. The stats investigation head contains the real-prompt head in its history, so preserving a tag at the stats head retains both histories before deleting branch names. Confirm no unpublished local changes and verify the pinned head SHAs before any deletion.

## Historical documents

Older r1/r2/r3 Evo-X2 documents are historical records. They may refer to:

- a LaurentZuijdwijk-based source tree
- selected upstream backports
- older build directories
- older patch names
- PLE16-converted models
- r2 QSA grouped-union experiments

Use the current build guides for commands on this refresh. The dated r3 validation/profiling documents and R3-BASELINE.md are retained as historical comparison evidence.

## Historical r5 performance decisions (2026-10-10)

> For current performance priorities (PP optimization investigation and TG direct-dot remaining checks), see [STATUS.md](STATUS.md) and [ROCMFP4-FAST-PLE16-HIP-PERFORMANCE-NEXT-20261206.md](ROCMFP4-FAST-PLE16-HIP-PERFORMANCE-NEXT-20261206.md).

r5 completed baseline and follow-up PP measurements by 2026-10-10; the old checklist below is historical decision context, **not a current pending-validation status**. For active evidence see [r5 Vulkan 64k/128k real-document A/B](R5-QSA-UNION-CORPUS-AB-64K-128K-2026-10-10.md), [Vulkan 64k seven-corpus union statistics](R5-QSA-UNION-SEVEN-CORPORA-64K-2026-10-10.md), [Vulkan 128k union statistics](R5-QSA-UNION-128K-THREE-CORPUS-STATS-2026-10-10.md), and [ROCm vs Vulkan 64k/128k](R5-ROCM-VULKAN-CORPUS-PP-64K-128K-2026-10-10.md). The Vulkan OFF FA dispatch **diagnostic source** is isolated in [`investigation/r5-vulkan-off-fa-dispatch-20261010`](https://github.com/ariera-j/llama.cpp-evox2-windows/tree/investigation/r5-vulkan-off-fa-dispatch-20261010), **not merged into stable r5**. Its complete [Vulkan FA / mask-tile investigation report](R5-VULKAN-OFF-FA-DISPATCH-DIAGNOSTICS-2026-10-10.md) is archived here on r5 for durable reference. The repeated late-KV result is ~4.1x FA-main GPU time (literature/code), while the completely skippable mask-tile share is 35.68%/75.03% respectively. **Next priority: verify ROCm HIP FA actual kernel/mask-scan/Stream-K runtime and FA time attribution, before attempting any Vulkan optimization or wholesale import of experimental diagnostics.**

- [R4-CHECKPOINT-2026-10-09.md](R4-CHECKPOINT-2026-10-09.md) and [ROADMAP.md](ROADMAP.md): current r4 checkpoint and next r5 validation order.
- [PERFORMANCE-RESEARCH-LOG.md](PERFORMANCE-RESEARCH-LOG.md): 2026-10-09 research, real/random PP findings and refresh priorities.
- [R4-R5-BASELINE.md](R4-R5-BASELINE.md): completed six-run clean baseline through 256k.
- [R4-PATCH-PRIORITIES-2026-10-03.md](R4-PATCH-PRIORITIES-2026-10-03.md): source audit, historical comparisons, and Vulkan diagnosis before optimization ports.
- [R4-PERFORMANCE-CANDIDATES-2026-10-03.md](R4-PERFORMANCE-CANDIDATES-2026-10-03.md): external engine survey and additional candidates, after the existing patch decisions.
