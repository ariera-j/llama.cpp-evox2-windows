# EVO-X2 現行ステータス・正本入口（STATUS）

- **最終確認日**: `2026-12-18`（基準 `main` SHA: `2e945c2fbe9b91660746067b90067bbcb87db187` からの HIP-5C-2C-D5C-SAVE-20261218 中間保存）
- **本書の役割**: 現行状態の短い要約と各正本文書への単一入口。詳細な数値・履歴は各正本を参照し、本書は今後の更新時に該当箇所を上書き更新する（日付別ログの堆積場所としない）。本書は `automation/` 配下の詳細な安全規則に優先しない。
- **PP 高速化再開の入口**: [ROCMFP4-FAST-PLE16-HIP-PP-OPTIMIZATION-20261210.md](ROCMFP4-FAST-PLE16-HIP-PP-OPTIMIZATION-20261210.md)

---

## 1. 4 軸別の現行状態

| 軸 | ブランチ / タグ / SHA | 現行状態 | 正本リンク |
|---|---|---|---|
| **1. 公開済み配布物** | `evox2-integrated-2026-10-29` (`b11908` / `b82243bf0`) | Vulkan Experimental Preview ZIP 公開済み・不変。ROCm バイナリ・HIP FP4 非同梱 | [README.md](../../README.md) · [INTEGRATED-RELEASES.md](INTEGRATED-RELEASES.md) |
| **2. 固定製品ブランチ（未公開）** | `codex/vulkan-manifest-cpu-variants-20261124` (`a650d641ee99198543697e1e3913c593059721f7`) | `COMMON-001`・`ROCmFP4 Vulkan`・`ROCM-002` 採用済み（11/28 最終回帰 4/4 PASS）。HIP FP4 は未統合 | [PATCHES.md](PATCHES.md) · [B12651-D0-5](B12651-D0-5-HIP-IQ4NL-GETROWS-INTEGRATION-20261127.md) · [ROCM002-FINAL](B12651-ROCM002-FINAL-REGRESSION-20261128.md) |
| **3. 実験・移植候補ブランチ（未採用）** | `experiment/hip-5c-2c-c3-fast-mmq-20261212` (`c161aacf5...`) / 修正版 `experiment/hip-5c-2c-d5b-tiny-fix-20261215` (`b77fb184453124bb4e0d7173417548b0d70f928f`) / 製品移植候補 `candidate/hip-5c-2c-e1-product-porting-20261213` (`119aeaaab1ad07490f0c1d499a34c42d2ef0bbed`) | **HIP-5C-2C-D5C（2026-12-18 中間保存）**: 無人監視置換競合（`RETEST4` 削除共有あり `WinError 5`）を後回し・`HOLD` とし、有人計測方式（`D5C-2A` + `ENV-NULL-FIX`）へ切替。旧 ROCmFP4 MTP ドラフトの非互換（`output_hc_*` + `compress_ratios[48]=0`）を再ビルドなしで解決する派生 GGUF（**QSA `ratio=4`**, 34/34 テンソル SHA-256 一致）を作成し、64k 壁時計制限を `900s`（RAM 監視 `930s`）へ限定修正（`D5C-3B-R1`）。8k 短診断 OFF/ON（`5,369` tokens, PP `138.98 → 183.16`, `+31.79%`）および **64k 正式第 1 ペア `ON-001` / `OFF-003`**（PP `123.94 → 161.89 tok/s`, **`+30.62%`**, TG `11.12 / 11.11`, 受容率 `73.37% / 73.61%`, `ON-001` App `52226/52227` は既知 Security-SPP 定常イベント）を完走。D3 (`MTP OFF`) 比で MTP による大幅な PP 低下（`-47.6%` / `-60.9%`）と生成本文差（品質未確定）を確認。**FAST MMQ 正式採用 `HOLD`（既定 `OFF`）・無人計測 `HOLD` 維持**。次は 64k 第 2・第 3 ペア → `D5D`（同 `w72` での Unsloth IQ3 PLE16 MTP OFF/ON 各 1 回）→ 製品統合判断。 | [D5C 中間保存](ROCMFP4-FAST-PLE16-HIP-5C-2C-D5C-INTERMEDIATE-20261218.md) · [D5C 保存索引](../../tools/evox2/experiments/hip-5/fast-mmq-d5c-20261218/README.md) · [次工程引継](../../tools/evox2/experiments/hip-5/fast-mmq-d5c-20261218/HANDOVER-NEXT.md) |
| **4. 共通ビルド・計測・運用ツール** | `main` (`docs/evox2/automation/`, `tools/evox2/`) | b12651 標準ビルド・計測統合済み。`STARTUP-CHECK-1-R3B` 通常権限起動時点検補助ツール（`tools/evox2/startup-check/`、管理者 WER 一括読み取りは HOLD）採用済み。BACKLOG 42 件（`OPEN=13`, `PARTIALLY_RESOLVED=15`, `LOCAL_FIX_ONLY=12`, `RESOLVED=0`, `NOT_VERIFIED=2`）は一部個別実験のみ回避済みで共通ツール未統合 | [AGENT-RULES](automation/AGENT-RULES.md) · [BENCHMARK-RULES](automation/BENCHMARK-RULES.md) · [BACKLOG](BENCHMARK-AND-MONITORING-BACKLOG-20261206.md) · [STARTUP-CHECK-1](STARTUP-CHECK-1-CUMULATIVE-20261211.md) |

---

## 2. 実機環境・常用版の扱い（未確認事項の明記）

- **実機環境の正本**: Windows 11 `26300.10253`（12/12 `HIP-5C-2C-C-4-R7` 終了時点の過去記録: boot RecordID `75002`, FILETIME `134415142975000000`, System `75248`, Application `49579`, LUID `luid_0x00000000_0x0000d86a`, P-MODE `Performance` — 次回実機再開時に現在値として流用せず再取得すること） / 96 GiB UMA / Radeon 8060S (`gfx1151`) / Adrenalin `26.11.2`（`32.0.32029.2010`）/ TheRock `10.0.0` / VS2022 x64 + VS2026 Clang `22.1.3` / CMake `3.31.6-msvc6` / Ninja `1.12.1`（[EVOX2-ENVIRONMENT.md](automation/EVOX2-ENVIRONMENT.md)）。
- **実機常用版・未確認事項**:
  - 製品ブランチ実装（`a650d641...`）の採用と、実機常用版への入替・公開配布は別の状態である（今回変更なし）。Gemma 4 常用版（r6 / b10919 等）および b12651 製品系バイナリの現在実機上の配置・稼働状態はリポジトリ単体からは確定できない（最終文書確認日: `2026-11-30` [PERFORMANCE-RESEARCH-LOG.md](PERFORMANCE-RESEARCH-LOG.md)、実機確認が必要）。
  - HIP-4 TG 直接 dot の未検証 6 項目: ①全 48 層個別適用証明、②長文品質・MH 系回帰、③128k/256k 性能・メモリ、④既存量子化・PP 非干渉、⑤OFF 等価性・HIP-2/3 累積回帰、⑥製品統合・既定値判断。
  - 次工程の順序: **実モデル 32k 性能再現性確認 → `MTP ON` 実測 → `F1` 正式 GPU 数値検証 → 実モデル品質評価（PPL / 検索 / 要約 / 64k）→ 現行製品ブランチ（`a650d641...`）への移植判断**。詳細は [PP 高速化入口文書](ROCMFP4-FAST-PLE16-HIP-PP-OPTIMIZATION-20261210.md) および [HANDOVER-NEXT.md](../../tools/evox2/experiments/hip-5/fast-mmq-product-2c-c/HANDOVER-NEXT.md) を参照。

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
