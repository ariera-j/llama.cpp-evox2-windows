# M-01〜M-03 累積 A1 配置候補（`M-01-M-03-CUMULATIVE-A1-20261226`）

> **注意**: 本ディレクトリは **A1 実装候補の保存領域** であり、正式採用済みツールや稼働中配置を置換するものではありません。  
> **現行状態**: `M-03` **OPEN**、正式配置・GPU 検証 **HOLD**、承認済みケース **0 件**、公式イベントカーソル **`System 75226` / `Application 49460` 未更新**。  
> **独立レビュー判定**: `READY_FOR_B_REVIEW`（BLOCKER 0 / HIGH 0 / MEDIUM 5 / LOW 3。B 開始承認や正式採用を意味しません）。

## 固定識別値

- **A1 実装基準 `main`**: `b4f8949635992b6d45ec50b99882c547ba86cea0`（Tree `494cb22f0158384ebfcb8fba2762f2d65bee7aaf`）
- **AUDIT-SAVE 後 `main`**: `42e33a7c555b0a22e538304399f8e3d8669c9b22`（Tree `f8b1680855a5c728860e82b1ac09ba642f64d28b`、差分は監査文書 22 件のみ、`tools/evox2/` 変更 0 件）
- **A1 レビュー ZIP**: `M-01-M-03-CUMULATIVE-A1-REVIEW-20261226.zip`（SHA-256 `61054aab85a200b8363810cf80d4126bebfd368de0872cce2124a3be1d0d4058`）
- **配置候補 ZIP（Git 外保全）**: `M-01-M-03-CUMULATIVE-A1-DEPLOY-20261226.zip`（SHA-256 `d58f5e4468957c4d20e5bd5a980638eaea4151c6c566a242f66c6f3e33363b43`）
- **`DEPLOYMENT-MANIFEST.tsv` SHA-256**: `218d1c86ef87e80009452afcb0d4d81a6d6435851efde2d6bec146f4882dd394`
- **配置予定先（未配置）**: `C:\llama-build\automation\cum-a1-1226`

## 収録内容

- `candidate-source/` — A1 レビュー済み候補ソース全 101 点（原本とバイト一致、PowerShell 99 点すべて UTF-8 BOM 維持）
- `offline/` — オフライン検証スクリプト全 15 点
- `cumulative.patch` — 基準 `b4f89496...` に対する差分パッチ
- `DEPLOYMENT-MANIFEST.tsv` / `DEPLOYMENT-SHA256SUMS` — 配置台帳・照合ハッシュ
- `SOURCE-MANIFEST.tsv` / `CHANGED-FILES.tsv` / `EXTERNAL-DEPENDENCIES.tsv` / `LEGACY-TOOL-MAPPING.tsv` / `PIN-VERIFICATION.tsv` — 由来・変更・外部依存 329 件・旧資産対応・固定ピン検証記録
- `OFFLINE-MANIFEST.tsv` / `OFFLINE-PLAN.tsv` / `TEST-RESULTS.tsv` / `ASSERTIONS.tsv` / `OFFLINE-TEST-NOTES.md` — オフライン試験計画・結果・根拠ログ SHA
- `PIN-DEPENDENCY-PLAN.md` / `DESIGN-DECISIONS.md` / `B-NON-GPU-TEST-PLAN.md` / `REPORT.md` / `HANDOVER-NEXT.md` — 設計・再 pin 順・B 非 GPU 検証計画・A1 報告

## A1 オフライン試験結果（Linux PowerShell 7.4.22、合計 572/572 PASS）

- **M-01**: 54/54（終了境界・監視・CSV と保存・合成）
- **M-02**: 168/168（厳格 XML・件数と差分・異常入力）
- **M-03**: 174/174（試験用親・dummy・停止・Resume・証跡・イベント）
- **M-19**: 23/23（同一バイト・合成の状態・同一性）
- **累積版固有**: 142/142（共通排他・承認 47/47、例外注入 28/28、ピン・Plan 59/59、親子結合 8/8）
- **関連回帰・配置 ZIP 検査**: 11/11（関連 6/6、展開照合 5/5）

> **模擬試験と実機試験の区別**: 上記は Linux PowerShell 7.4.22 上の模擬試験であり、Windows 固有機能（Desktop 5.1 x64、Global 別セッション Mutex、Win32 NamedPipe PID・100ns `FILETIME`、NTFS ACL / `FileShare.None` / `Flush($true)` / `Replace` / reparse point、実 Job 回収、外部依存 329 件の実体）は **実機未検証** です。

## 関連文書

- [A1 保存・独立レビュー・B01 中断引継ぎ](../../../../docs/evox2/automation/m01-m03-cumulative-a1-save-20261226/README.md)
- [独立レビュー報告（READY_FOR_B_REVIEW）](../../../../docs/evox2/automation/m01-m03-cumulative-a1-save-20261226/INDEPENDENT-REVIEW-REPORT.md)
- [B01 中断時点引継ぎ記録](../../../../docs/evox2/automation/m01-m03-cumulative-a1-save-20261226/B01-INTERRUPTION-HANDOFF.md)
- [Codex 再開引継ぎ](../../../../docs/evox2/automation/m01-m03-cumulative-a1-save-20261226/HANDOVER-NEXT.md)
