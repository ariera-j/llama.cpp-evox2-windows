# 独立差分レビュー報告書 — EVENT-AUDIT-EFFICIENCY-PHASE1-A4-INDEPENDENT-REVIEW-20261226

- **レビュー実施日**: `2026-12-26 JST`
- **レビュー種別**: 読み取り専用・独立差分レビュー（ThinkPad Linux オフライン検証のみ。実装修正・SSH/SCP・Windows 実機操作・GitHub push・正式配置・GPU 計測は一切実施していない）
- **基準リポジトリ**: `ariera-j/llama.cpp-evox2-windows`
  - Commit: `8d37e0fdf517a3f4a97fcd9d59d22dc12b0f1c8f`
  - Tree: `40faf022565e01d22a6ce2f1e239996c6ac634a5`
  - `rules-main` 状態: clean・保護対象 `142/142` ファイル SHA-256 全一致（`SOURCE-VERIFICATION.tsv`）
- **入力検証結果**: A4（`ff6a7237...`）・A3（`51db79e9...`）・A3 独立レビュー（`b0b7090e...`）の 3 ZIP すべて外部 SHA-256・ZIP CRC・展開パス安全性・内部 `SHA256SUMS`（`24/24`, `21/21`, `14/14`）全件一致（`INPUT-VERIFICATION.tsv`）。

---

## 1. 最終判定

- **GitHub 候補保存可否**: **`READY_FOR_CANDIDATE_SAVE_WITH_CONDITIONS`**
- **Phase 1-B 移行可否**: **`READY_FOR_PHASE1_B_WITH_CONDITIONS`**
- **A5 修正の要否**: **不要**（候補保存および運用者承認後の Phase 1-B 検証へ進める水準に到達）

> 本判定はいかなる正式採用・実機操作承認・実機配置・`TOOL-PINS` 更新・GPU 計測承認も意味しない。

---

## 2. A3 指摘 5 件の独立確認結果（詳細: `A3-FINDINGS-RESOLUTION.tsv`）

| 指摘 ID | A3 重大度 | 判定 | 確認結果要旨 |
|---|---|---|---|
| **`A3-FIND-01`** | HIGH | `IMPLEMENTED_PENDING_WINDOWS_VERIFICATION` | `Get-RecordField`（`L66-88`）新設により `OrderedDictionary`/`Hashtable`/`PSCustomObject` を統一処理。`Read-TimeSyncState`・`Resolve-OverallStatus`・Entrypoint の bare `PSObject.Properties` を除去し、欠損/`$null`/型不正（`-isnot [bool]`）を `INCOMPLETE_FAIL_CLOSED` (exit 3)、`$false` を正当値、`event35=$null` を `ok_zero` 時のみ許容。`PS51-STATUS-08` が本番同等の `OrderedDictionary` を実検査。 |
| **`A3-FIND-02`** | HIGH | `IMPLEMENTED_PENDING_WINDOWS_VERIFICATION` | `MUT-02` を `L189-191` 単独一致の複数行アンカーへ修正し、代入右辺 `return` 構文エラーを解消。全 11/11 mutation の LF/CRLF 両一致数 `== 1`、置換前後非同一、`test_registry.json` 期待 ID 一致を独立検証。 |
| **`A3-FIND-03`** | MEDIUM | `RESOLVED_STATICALLY` | `test_registry.json`（28 ユニーク ID / 11 mutation）を単一参照元として新設。`OfflineTests.ps1` の 29 呼出/28 ユニーク ID（`PS51-AST-01` 2 分岐）および `TEST_SET_MISMATCH` 検出、`MutationTests.ps1` ベースライン `28` 全 ID PASS 要求、全文書・`P1B-01` 合格条件の `28/28`・`11/11` 統一を機械確認（旧 22/14 誤記 0 件）。 |
| **`A3-FIND-04`** | LOW | `IMPLEMENTED_PENDING_WINDOWS_VERIFICATION` | `(?:うるう\|閏)インジケーター?` の 5 表記一致・CP932 7 fixture 往復・`TryAssignProcessToJobObject(..., out int win32Error)` C# ラッパーおよび PS 呼出を静的確認（実機日本語 `w32tm` 出力・C# 実行は Phase 1-B 待ち）。 |
| **`A3-FIND-05`** | LOW | `DEFERRED_APPROPRIATELY` | 変更範囲限定のため意図的持越し。候補保存を阻害しない（64 KiB/削除失敗は `P1B-06` 確認、`job_*` 統一・フォールバック `Dispose` は後続保守）。 |

---

## 3. 新規指摘（計 2 件：BLOCKER 0 / HIGH 0 / MEDIUM 0 / LOW 2）

詳細: `REVIEW-FINDINGS.tsv`

1. **`A4-FIND-01`（LOW・後続保守）**: `Read-TimeSyncState` の `W32Time Stopped` 分岐（`L1784-1801`）が `status='ok_present'` を返す際に `last_sync_older_than_boot` と `event35_in_current_boot` を含まないため、A4 で厳格化した `Resolve-OverallStatus`（`L2246-2269`）では exit 2 ではなく安全側の `INCOMPLETE_FAIL_CLOSED` (exit 3) へ昇格する。`CLEAR_SNAPSHOT` 誤判定にはならず安全性劣化はない。
2. **`A4-FIND-02`（LOW・後続保守）**: `test_registry.json` 自体の重複 ID 検査および `MutationTests.ps1` 内インライン `$m.expected` と `test_registry.json` の一致検査は静的検証側で実施済みだが、PS ランタイム側では未実施（A4 実体は完全一致済み）。

---

## 4. 新規回帰・既存安全条件・検証区分

- **新規回帰**: 安全性・テスト実効性を損なう回帰は **0 件**（`A4-FIND-01` は安全側 fail-closed 昇格）。
- **既存安全条件（`SAFETY-INVARIANTS.tsv`）**: 全 10 項目（`automation` 禁止、第 1 層手動配置、固定出力先、CommandLine/CIM/`owner_account` 除外、時間/出力制限、fail-closed、M-19/GPU/公式カーソル/128 件ゲート/ライフサイクル維持）が弱体化なく維持（`ADMIN-DEPLOYMENT-PROCEDURE.md`, `SECURITY-BOUNDARY-DESIGN.md`, `TIMEOUT-AND-PROCESS-DESIGN.md` は A3 から無変更）。
- **実行済み検証（ThinkPad オフライン・PASS）**: `STATIC_ANALYSIS`（BOM・`$input`/PS7/禁止語 0 件・`PSObject.Properties` 全 5 箇所監査・11/11 mutation LF/CRLF `count==1`・28/29 テスト ID・文書整合）、`SPEC_MODEL_CHECK`（CP932 7/7・実スキーマ JSON 0/8/16 PID = `6,715 / 9,291 / 11,868 B`）、`PROTECTED_FILES`（`rules-main` clean・`142/142` 不変）。
- **未実行検証（Windows PS 5.1 / 実機待ち・PASS 未計上）**: `ACTUAL_POWERSHELL_EXECUTION`（直接テスト 28 件・mutation 11 件）、`WINDOWS_RUNTIME_VERIFICATION`（`Add-Type`/C#・Win32 Job・実 NTFS・日本語 `w32tm`・DO 実型・`P1B-00`〜`P1B-09`）。

---

## 5. 継続制約・非干渉確認

- `M-03` **OPEN** / `M-19` 原判定 **HOLD** / 正式配置 **HOLD** / GPU 検証 **HOLD** / 承認済み GPU 計測ケース **0 件** / 公式イベントカーソル **`System 75226` / `Application 49460`** / `TOOL-PINS` 未更新。
- **B01 非干渉**: B01 は本レビューおよび A4 / Phase 1-B に依存せず独立再開可能。SSH / SCP / EVO-X2 実機操作 **0 回**。
