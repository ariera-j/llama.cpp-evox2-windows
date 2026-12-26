# EVO-X2 現行ステータス・正本入口（STATUS）

- **最終確認日**: `2026-12-26`（`EVENT-AUDIT-EFFICIENCY-PHASE1-A4-SAVE`、保存前 main `8d37e0fdf517a3f4a97fcd9d59d22dc12b0f1c8f`）
- **本書の役割**: 現行状態の短い要約と各正本文書への単一入口。詳細な数値・履歴は各正本を参照し、本書は今後の更新時に該当箇所を上書き更新する（日付別ログの堆積場所としない）。本書は `automation/` 配下の詳細な安全規則に優先しない。
- **PP 高速化再開の入口**: [ROCMFP4-FAST-PLE16-HIP-PP-OPTIMIZATION-20261210.md](ROCMFP4-FAST-PLE16-HIP-PP-OPTIMIZATION-20261210.md)

---

## 1. 4 軸別の現行状態

| 軸 | ブランチ / タグ / SHA | 現行状態 | 正本リンク |
|---|---|---|---|
| **1. 公開済み配布物** | `evox2-integrated-2026-10-29` (`b11908` / `b82243bf0`) | Vulkan Experimental Preview ZIP 公開済み・不変。ROCm バイナリ・HIP FP4 非同梱 | [README.md](../../README.md) · [INTEGRATED-RELEASES.md](INTEGRATED-RELEASES.md) |
| **2. 固定製品ブランチ（未公開）** | `codex/vulkan-manifest-cpu-variants-20261124` (`a650d641ee99198543697e1e3913c593059721f7`) | `COMMON-001`・`ROCmFP4 Vulkan`・`ROCM-002` 採用済み（11/28 最終回帰 4/4 PASS）。HIP FP4 は未統合 | [PATCHES.md](PATCHES.md) · [B12651-D0-5](B12651-D0-5-HIP-IQ4NL-GETROWS-INTEGRATION-20261127.md) · [ROCM002-FINAL](B12651-ROCM002-FINAL-REGRESSION-20261128.md) |
| **3. 実験・移植候補ブランチ（未採用）** | `candidate/hip-5c-2c-e1-product-porting-20261213` (`w74`: `4a71c0f10c0c5eb44caac1bdd2b9c876bd7eee32`, tree `a033b39be1ea250c71ea20f6088928d6435887d5`) / 実験 `w72` (`b77fb184...`), `w73` (`08153a684`) | **E2C2 有人計測 17/17 完了・FAST PP MMQ 製品統合承認（既定 OFF・TG direct dot OFF 維持）**。2026-12-21 UMA64 計測（B08 mmap 配置非干渉・B04/B05 MMQ 効果維持／Shared GPU Memory・Balanced-like 電力分類を伴う絶対性能低下）を保存。今回保存工程では製品ソース未統合・常用版無変更。Unsloth Original UMA96 計測非推奨。 | [E2C2](ROCMFP4-FAST-PLE16-HIP-5C-2C-E2C2-FINAL-20261220.md) · [UMA64](ROCMFP4-FAST-PLE16-HIP-5C-2C-UMA64-COMPARISON-20261222.md) · [TG監査](TG-HISTORY-AUDIT-1-20261220.md) · [引継ぎ](../../tools/evox2/experiments/hip-5/uma64-save-20261222/HANDOVER-NEXT.md) |
| **4. 共通ビルド・計測・運用ツール** | `main` (`docs/evox2/automation/`, `tools/evox2/`) | b12651 標準ビルド・計測統合済み。`STARTUP-CHECK-1-R3B` 補助ツール採用済み。**`M-19`・`M-01`・`M-02` は `CLOSED` 維持**。**`M-03` は `OPEN`**（候補 3 本保存済み・正式採用保留）。**`M-01〜M-03` 累積監査保存（`42e33a7c...`）および A1 配置候補・独立レビュー・B01 中断引継ぎ保存完了**（正式採用・B 開始承認ではない）。A1 オフライン試験 572/572 PASS（Linux PS 7.4.22 模擬）、独立レビュー **`READY_FOR_B_REVIEW`**（BLOCKER 0 / HIGH 0 / MEDIUM 5 / LOW 3）。B01 は利用枠切れ中断（B1 書込み 0 件、暫定引継ぎ）。**管理者一括点検 Phase 1 A4 候補・独立レビュー保存済み（未正式採用候補）**: 独立レビュー **`READY_FOR_CANDIDATE_SAVE_WITH_CONDITIONS` / `READY_FOR_PHASE1_B_WITH_CONDITIONS`**（BLOCKER 0 / HIGH 0 / MEDIUM 0 / LOW 2、A5 現時点不要）。Phase 1-B **未実施（運用者承認待ち）**、管理者実行 **未承認**、Windows PS 5.1 直接テスト 28 件・mutation 11 件等は未検証。**正式配置・GPU 検証は `HOLD`**、承認済み計測ケース **0 件**、`TOOL-PINS` 未更新。公式イベントカーソルは **`System 75226` / `Application 49460` 未更新**。 | [A4 保存](automation/event-audit-efficiency-phase1-a4-20261226/README.md) · [A4 候補](../../tools/evox2/admin-preflight/README.md) · [A1 保存](automation/m01-m03-cumulative-a1-save-20261226/README.md) · [A1 候補](../../tools/evox2/experiments/m01-m03-cumulative-a1-20261226/README.md) · [累積監査](automation/m01-m03-cumulative-audit-20261226/README.md) · [M-03 記録](automation/M-03-ATTENDED-BATCH-20261224.md) · [KNOWN-ISSUES](automation/KNOWN-ISSUES.md) · [BACKLOG](BENCHMARK-AND-MONITORING-BACKLOG-20261206.md) |

---

## 2. 実機環境・常用版の扱い（未確認事項の明記）

- **実機環境の正本**: Windows 11 `26300.10253` / **2026-12-22 20:56 JST 起動時点検（運用者実施）**: `UMA96GB` 復帰済み、Radeon 8060S / Driver `32.0.32029.2010`、P-MODE `Performance`、空き物理 RAM `25.29 GiB`、commit 余裕 `119.41 GiB`、固定ファイル `55/55` 一致、前回正常シャットダウン、Fast Startup OFF。**注意**: 旧公式カーソルからの 2,000 件上限によりイベント収集は不完全であり、**公式カーソルは未更新**（次回 GPU 計測前には最新カーソルの正式確認・`EventAudit` が必須）。TheRock `10.0.0` / VS2022 x64 + VS2026 Clang `22.1.3` / CMake `3.31.6-msvc6` / Ninja `1.12.1`（[EVOX2-ENVIRONMENT.md](automation/EVOX2-ENVIRONMENT.md)）。
- **実機常用版・未確認事項**:
  - 製品ブランチ実装（`a650d641...`）の採用と、実機常用版への入替・公開配布は別の状態である（今回変更なし）。Gemma 4 常用版（r6 / b10919 等）および b12651 製品系バイナリの現在実機上の配置・稼働状態はリポジトリ単体からは確定できない（最終文書確認日: `2026-11-30` [PERFORMANCE-RESEARCH-LOG.md](PERFORMANCE-RESEARCH-LOG.md)、実機確認が必要）。
  - HIP-4 TG 直接 dot の未検証 6 項目: ①全 48 層個別適用証明、②長文品質・MH 系回帰、③128k/256k 性能・メモリ、④既存量子化・PP 非干渉、⑤OFF 等価性・HIP-2/3 累積回帰、⑥製品統合・既定値判断。
  - 次工程の暫定順序は **`M-01`〜`M-03` 累積正式配置・有人 GPU 検証（別途承認。`M-03` は `OPEN` 維持・候補保存済み・正式採用保留）→ MMQ と TG direct dot の共存検証 →（必要時ボトルネック別追加 TG 高速化）→ MTP ON PP 低下調査 → Qwen4 対応 upstream 移植・常用化**（12/27〜1/4 開発休止予定。`M-19`・`M-01`・`M-02` は `CLOSED` 維持）。共有 GPU メモリ使用時の性能低下原因調査は将来課題。 [ロードマップ](ROADMAP.md) · [M-03 記録](automation/M-03-ATTENDED-BATCH-20261224.md) · [M-02 記録](automation/M-02-KNOWN-BENIGN-EVENTS-20261223.md) · [M-01 記録](automation/M-01-MONITOR-LIFECYCLE-20261223.md) · [M-19 記録](automation/M-19-INVESTIGATION-SAFETY-20261222.md)

---

## 3. 現行の安全制約（P0 要約）

1. **自動 backend-op・`-RunBackendTest`・広範 `FLASH_ATTN_EXT` 禁止**: [AGENT-RULES.md](automation/AGENT-RULES.md)・[KNOWN-ISSUES.md](automation/KNOWN-ISSUES.md) を遵守（限定試験は個別承認＋厳格フィルター必須）。
2. **旧 IQ3（`UnslothOriginal`）`UMA96GB / --load-mode none` 無人再計測禁止**: `B1-2E-E` で空き RAM `4.36 MiB`・`<4 GiB` 79 サンプル発生。標準計測経路の 4 GiB 自動強制停止は未実装（`BL-MEM-01` は PP-A0 限定の `LOCAL_FIX_ONLY`、`BL-MEM-02` は `OPEN`）。
3. **P-MODE 保護運用**: `\Evox2\PModeProbe` および `C:\Program Files\Evox2\PModeProbe` を変更・上書きしない（[PMODE-PROBE.md](automation/PMODE-PROBE.md)）。

---

## 4. AI エージェント最小読解セットと文書更新ルール

- **作業開始時の最小読解セット**: ①ルート [AGENTS.md](../../AGENTS.md)、②本書 `STATUS.md`、③作業内容に応じ `docs/evox2/automation/` の必須正本（[AGENT-RULES.md](automation/AGENT-RULES.md), [BENCHMARK-RULES.md](automation/BENCHMARK-RULES.md), [EVOX2-ENVIRONMENT.md](automation/EVOX2-ENVIRONMENT.md), [RUNBOOK.md](automation/RUNBOOK.md), [KNOWN-ISSUES.md](automation/KNOWN-ISSUES.md)）、④該当タスクの最新検証記録・[BACKLOG](BENCHMARK-AND-MONITORING-BACKLOG-20261206.md)。
- **今後の文書保存時の更新原則**（毎回すべての横断文書を書き換えない）:
  - 現在状態が変わった場合 → `STATUS.md`（上書き更新）
  - パッチ採否・既定値が変わった場合 → [PATCHES.md](PATCHES.md)
  - 今後の優先順位が変わった場合 → [ROADMAP.md](ROADMAP.md)
  - 基準計測結果が追加された場合 → [BASELINE.md](BASELINE.md)
  - 共通運用規則・既知問題が変わった場合 → `automation/` の該当正本
  - 未解決課題の状態が変わった場合 → [BACKLOG](BENCHMARK-AND-MONITORING-BACKLOG-20261206.md)
  - 新規検証結果 → 日付付き記録（数値・公式判定を保存）と必要な索引
- **歴史記録の扱い**: `R1`〜`R6`・`V1`・日付付き検証記録・[CURRENT-REFRESH.json](CURRENT-REFRESH.json)（2026-10-25 r6 開始時スナップショット、完全凍結）は当時の事実を保存する不変の履歴記録として扱う。
