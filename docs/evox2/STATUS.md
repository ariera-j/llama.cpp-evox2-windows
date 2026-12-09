# EVO-X2 現行ステータス・正本入口（STATUS）

- **最終確認日**: `2026-12-10`（基準 `main` SHA: `a111fd7d32ad23ac30c894899e129a31c4744535` からの HIP-5B-3-R12-SAVE 更新）
- **本書の役割**: 現行状態の短い要約と各正本文書への単一入口。詳細な数値・履歴は各正本を参照し、本書は今後の更新時に該当箇所を上書き更新する（日付別ログの堆積場所としない）。本書は `automation/` 配下の詳細な安全規則に優先しない。

---

## 1. 4 軸別の現行状態

| 軸 | ブランチ / タグ / SHA | 現行状態 | 正本リンク |
|---|---|---|---|
| **1. 公開済み配布物** | `evox2-integrated-2026-10-29` (`b11908` / `b82243bf0`) | Vulkan Experimental Preview ZIP 公開済み・不変。ROCm バイナリ・HIP FP4 非同梱 | [README.md](../../README.md) · [INTEGRATED-RELEASES.md](INTEGRATED-RELEASES.md) |
| **2. 固定製品ブランチ（未公開）** | `codex/vulkan-manifest-cpu-variants-20261124` (`a650d641ee99198543697e1e3913c593059721f7`) | `COMMON-001`・`ROCmFP4 Vulkan`・`ROCM-002` 採用済み（11/28 最終回帰 4/4 PASS）。HIP FP4 は未統合 | [PATCHES.md](PATCHES.md) · [B12651-D0-5](B12651-D0-5-HIP-IQ4NL-GETROWS-INTEGRATION-20261127.md) · [ROCM002-FINAL](B12651-ROCM002-FINAL-REGRESSION-20261128.md) |
| **3. 実験ブランチ（未採用）** | `ce6ce3646d7da98b028447b8f42697c78f26f897`（HIP-2/3 累積）+ `direct-dot` パッチ | HIP-4 TG 直接 dot（`GGML_HIP_FAST_TG_DIRECT_DOT=1`, **既定 OFF**・製品未統合）: 単体 12 プロセス PASS。32k/64k OFF/ON 全 4 条件で推論・回復完了、公式判定 2 PASS（`32k-on` `2.099x`, `64k-off`）/ 2 HOLD（`32k-off` SPP, `64k-on` `2.000x` + Defender 更新外乱可能性）。HIP-5B-3B-R11A〜R11D-2-R2E: R11C 後継 EXE（`162,304 B`, `b7f6ccbc...`, 内部 DLL census + `PinnedFileGuard` 実装）をビルド・静的検査 PASS、R11D-1-R1 で実 SSH 切断・終端契約 PASS、R11D-2/R2-R1 で同期 P-MODE `>1,000 ms` 抵触のため **案 B（GPU/P-MODE 独立観測）** へ移行し R2B で B3-2・SSH 切断実機 PASS。最新 **R2E `small-2-valid` で後継 EXE 初回起動・実 GPU 演算 exit 0（wall `548 ms`）**、保存済み実出力のオフライン数値照合（`51,200/51,200` 点一致）および内部 census（56 modules, 11+5 DLL 一致）を確認したが、回復中の既知 WER 再掲 27 件（`48293`–`48319`）により **総合 `HOLD`（`unqualified event`）**。正式 run 内 census 監査未到達、**HIP-5C-1 未開始・PP 高速化効果未実証** | [TG-DIRECT-DOT-VALIDATION](ROCMFP4-FAST-PLE16-HIP-TG-DIRECT-DOT-VALIDATION-20261206.md) · [R11〜R2E 累積記録](ROCMFP4-FAST-PLE16-HIP-5B-3-R11-R2E-CUMULATIVE-20261210.md) · [GPU 観測設計再評価](ROCMFP4-FAST-PLE16-HIP-5B-3-R10-GPU-OBSERVATION-DESIGN-20261207.md) · [r10-qualification](../../tools/evox2/experiments/hip-5/r10-qualification/README.md) |
| **4. 共通ビルド・計測・運用ツール** | `main` (`docs/evox2/automation/`, `tools/evox2/`) | b12651 標準ビルド・計測統合済み。BACKLOG 42 件（`OPEN=13`, `PARTIALLY_RESOLVED=15`, `LOCAL_FIX_ONLY=12`, `RESOLVED=0`, `NOT_VERIFIED=2`）は一部個別実験のみ回避済みで共通ツール未統合 | [AGENT-RULES](automation/AGENT-RULES.md) · [BENCHMARK-RULES](automation/BENCHMARK-RULES.md) · [BACKLOG](BENCHMARK-AND-MONITORING-BACKLOG-20261206.md) |

---

## 2. 実機環境・常用版の扱い（未確認事項の明記）

- **実機環境の正本**: Windows 11 `26300.10248`（12/09 Windows Update `KB5135566`/`KB5137299` 適用後、boot RecordID `73337`, System `73526`, Application `48331`） / 96 GiB UMA / Radeon 8060S (`gfx1151`, LUID `luid_0x00000000_0x0000d831`) / Adrenalin `26.11.2`（`32.0.32029.2010`）/ TheRock `10.0.0` / VS2022 x64 + VS2026 Clang `22.1.3` / CMake `3.31.6-msvc6` / Ninja `1.12.1`（[EVOX2-ENVIRONMENT.md](automation/EVOX2-ENVIRONMENT.md)）。
- **実機常用版・未確認事項**:
  - 製品ブランチ実装（`a650d641...`）の採用と、実機常用版への入替・公開配布は別の状態である。Gemma 4 常用版（r6 / b10919 等）および b12651 製品系バイナリの現在実機上の配置・稼働状態はリポジトリ単体からは確定できない（最終文書確認日: `2026-11-30` [PERFORMANCE-RESEARCH-LOG.md](PERFORMANCE-RESEARCH-LOG.md)、実機確認が必要）。
  - HIP-4 TG 直接 dot の未検証 6 項目: ①全 48 層個別適用証明、②長文品質・MH 系回帰、③128k/256k 性能・メモリ、④既存量子化・PP 非干渉、⑤OFF 等価性・HIP-2/3 累積回帰、⑥製品統合・既定値判断。
  - 次工程の順序: ①`R11D-2-R2F-A`（既知 WER 再掲の限定分類設計・実装・オフライン検証）→ ②`R11D-2-R2F-B`（正式採用承認・Windows 確認・`small-2-valid` 再検証：正式 census 監査、回復 3 点、両終了監査、terminal-confirmation 成立確認）→ ③`small-2-valid` 総合 PASS 後の `HIP-5C-1` 初回性能計測（別途承認後）。PP 高速化効果は未実証。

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
