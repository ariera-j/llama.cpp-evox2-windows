# M-01〜M-03 累積 B01 年末保存報告（2026-12-26）

- **保存日**: `2026-12-26 JST`
- **工程種別**: 年末保存・文書整理専用工程（B01 再開・追加イベント監査・M-19 再実行・B1 配置・A4 Phase 1-B 実機検証は**未実施**）
- **保存前 GitHub `main`（直近 A4 保存済み）**: `945f57dbbbf99fb5a0393e05bdc4fb3e66bd0182` / Tree `d2016c88d6b5be4f69b38e3518d547a4f66f9b77`
- **B01 検証固定基準（不変・保存 Commit と混同しない）**: `8d37e0fdf517a3f4a97fcd9d59d22dc12b0f1c8f` / Tree `40faf022565e01d22a6ce2f1e239996c6ac634a5`
- **主入力**: `M-01-M-03-CUMULATIVE-B01-R7-REVIEW-20261226.zip`（49,925 bytes、SHA-256 `85c9fe5d7285191fb202a57dd6ef12b38d2d85f19823ed8f384f67956e48347b`）
- **運用方針**: 2026-12-27 から運用者長期不在のため、本保存をもって 2026 年内の EVO-X2 実機開発作業を終了する。

---

## 1. B01 最終状態（R7 終了時点を正として保存）

| 項目 | 状態 |
|---|---|
| B0 | `HOLD` |
| B01 | `B01_PARTIAL_HOLD` |
| B1 | 未承認・未実施（配置 0 / SCP 0 / 外部照合 0 / Plan 0） |
| `M-03` | `OPEN` |
| `M-19` 原判定 | `HOLD`（exit 2 / `identity_unavailable`、不変） |
| 正式配置 | `HOLD` |
| GPU 検証 | `HOLD` |
| 承認済み GPU 計測ケース | `0 件` |
| `TOOL-PINS` | 未更新 |
| 公式イベントカーソル | **`System 75226` / `Application 49460`**（未更新） |

### R7 差分監査・履歴限定受容の要約

- **固定差分範囲**: `47` 件（`System 80710–80712`、`Application 55210–55253`）中 **`45` 件取得**
  - `Application 55210–55253`（44 件）: 連続取得完了（Level 4）
  - `System 80710`（1 件）: `DistributedCOM 10016` Level 3。**停止証跡として別保存し、個別履歴受容後も今回の停止を維持**
  - `System 80711–80712`（2 件）: **未監査**（5 ページ予算消費済み）
- **R7 開始後の純増分**: 両ログとも `0 件`
- **履歴限定受容（R7 照合済み・重複計上なし）**:
  - 旧未分類 `28` 件（R7 依頼 §4.1 の非 VDS `24` 件 ＋ 回答 1 の Virtual Disk Service `4` 件 `80704–80707`）
  - 旧 WER 再掲 `78` 件（原件 `47400–47438` の 39 件に対する 2 回分の再掲）
  - 新規 Edge `1` 件（`Application 55212`）
  - 新規 WER 再掲 `39` 件（`Application 55215–55253`、原件 `47400–47438` と 1 対 1 対応）
  - DCOM `1` 件（`System 80710`、**停止維持と両立**）
- **制約**: 履歴受容は **B1 非 GPU 静的検証限定** であり、原因解消、正式 PASS、将来の自動除外、GPU 安全性の証明ではない。

詳細表: [B01-R7-DECISION-SUMMARY.tsv](B01-R7-DECISION-SUMMARY.tsv) · [B01-R7-HISTORY-ACCEPTANCE.tsv](B01-R7-HISTORY-ACCEPTANCE.tsv)

---

## 2. 本ディレクトリ収録文書

- [B01-20261226-TIMELINE.md](B01-20261226-TIMELINE.md) — 2026-12-26 の B01 全体経緯と判明した問題（事実・推定・未解決を分離）
- [EVENT-AUDIT-EFFICIENCY-ISSUES.md](EVENT-AUDIT-EFFICIENCY-ISSUES.md) — イベント監査効率化の課題一覧と検討方針（規則緩和・自動除外は未承認）
- [HANDOVER-NEXT.md](HANDOVER-NEXT.md) — 年明け再開用引継ぎ（長期停止後再点検 → A4 Phase 1-B → イベント監査効率化 → B01 再開）
- [ROCMFP4-STATUS-AND-RESUME.md](ROCMFP4-STATUS-AND-RESUME.md) — ROCmFP4 高速化の正式記録に基づく現在地と再開条件
- [NEW-YEAR-PROVISIONAL-ROADMAP.md](NEW-YEAR-PROVISIONAL-ROADMAP.md) — 年明けの暫定開発ロードマップ（A4 優先・ROCmFP4 統合・upstream+PLE16 独立比較環境・現製品版ベース新高速化）
- [INPUT-VERIFICATION.tsv](INPUT-VERIFICATION.tsv) — 入力レビュー ZIP 12 本の SHA-256・サイズ・CRC・内部ハッシュ・MANIFEST 検証結果
- [B01-R7-DECISION-SUMMARY.tsv](B01-R7-DECISION-SUMMARY.tsv) — R7 の B0 最終判定表（公開安全な要約）
- [B01-R7-HISTORY-ACCEPTANCE.tsv](B01-R7-HISTORY-ACCEPTANCE.tsv) — R7 履歴限定受容結果の照合表

---

## 3. 公開境界・非干渉確認

- 非公開の実機原ログ、生 XML、コマンドライン機微情報、認証情報、不要なホスト識別子・SID、ZIP、bundle は本リポジトリへ収録していない。
- 既存 automation clone、M-19 専用 root（`C:\llama-build\automation\b01-m19-8d37e0f`）、A4 ソース・テスト・独立レビュー原本、`TOOL-PINS`、公式イベントカーソルは変更していない。
