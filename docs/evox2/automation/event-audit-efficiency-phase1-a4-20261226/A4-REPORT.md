# Phase 1 A4 限定修正・オフライン検証報告書（`REPORT.md`）

- **作業 ID**: `EVENT-AUDIT-EFFICIENCY-PHASE1-A4-20261226`
- **実施日**: `2026-12-26 JST`
- **作業範囲**: A3 独立差分レビューで指摘された `A3-FIND-01`〜`A3-FIND-05` に対する ThinkPad 内オフライン限定修正・静的/モデル検証・レビュー ZIP 公開まで（EVO-X2 アクセス・SSH・SCP・Windows 実機操作・A4 独立レビュー・正式配置・GitHub push は一切実施していない）
- **判定**: **`A4_OFFLINE_FIXES_IMPLEMENTED_PENDING_INDEPENDENT_REVIEW_AND_WINDOWS_PS51`**
  - 本判定はいかなる実機実行・GitHub 保存・Phase 1-B 開始承認も意味しない。
- **基準リポジトリ (`rules-main`)**: Commit `8d37e0fdf517a3f4a97fcd9d59d22dc12b0f1c8f` / Tree `40faf022565e01d22a6ce2f1e239996c6ac634a5`（clean、保護対象 `142/142` ファイル SHA-256 全一致）
- **入力検証**: A3 実装 ZIP（`51db79e9...`）および A3 独立レビュー ZIP（`b0b7090e...`）の外部 SHA-256・ZIP CRC・展開パス安全性・内部 `SHA256SUMS`（`21/21`, `14/14`）全件一致（`INPUT-VERIFICATION.tsv`）。A1/A2/A3 原本および独立レビュー原本は一切無変更。

---

## 1. 必須 3 件 + LOW 2 件への対応状況（`REVIEW-FINDINGS-RESPONSE.tsv`）

| ID | 重大度 | 対応分類 | 主な修正内容・根拠 |
|---|---|---|---|
| **`A3-FIND-01`** | **HIGH** | 修正済み・Windows実行待ち | 型非依存ヘルパー `Get-RecordField`（L66-88）を追加し、`Read-TimeSyncState`（L1812-1819）と `Resolve-OverallStatus`（L2224-2269）が `OrderedDictionary`/`Hashtable`/`PSCustomObject` を統一処理するよう修正。キー不在・`$null`（`ok_zero` 除く）・型不正は `INCOMPLETE_FAIL_CLOSED` (exit 3)、`$false` は正常値扱い、過去 Boot 同期/Event 35 不在は `ATTENTION_REQUIRED` (exit 2)。`PS51-STATUS-08` へ `OrderedDictionary`/`Hashtable`/`PSCustomObject` 同等性および欠損/`$null`/型不正試験を追加。 |
| **`A3-FIND-02`** | **HIGH** | 修正済み・Windows実行待ち | `MUT-02` アンカーを `Test-DirectoryAclObject` 先頭（L187-189）のみへ一意一致する複数行文脈（LF/CRLF 両対応）へ修正。`Invoke-AdminPreflightMutationTests.ps1` に `Get-SubstringMatchCount` と `expected_matches=1` 厳密照合を追加（0 件または複数一致は即 `INVALID_MUTATION`）。`MUTATION-ANCHOR-VERIFICATION.tsv` で `11/11` 件の一致数 `1` を機械検証。 |
| **`A3-FIND-03`** | **MEDIUM** | 修正済み・静的確認済み | 単一参照元 `tests/fixtures/test_registry.json` を新設し、直接テスト **`28` ユニーク ID**（呼出し 29 箇所）と **`11` mutation ID** を確定。`Invoke-AdminPreflightOfflineTests.ps1` 末尾で重複・欠落・未知 ID を自動検出（`TEST_SET_MISMATCH`）。`MutationTests.ps1` ベースライン判定・`PS51-MUTHARNESS-01`・文書・`MANIFEST.json`・`P1B-01` 合格基準をすべて `28` / `11` へ統一（A1/A2/A3 履歴記述は保持）。 |
| **`A3-FIND-04`** | **LOW** | 修正済み・Windows実行待ち | `Parse-W32TmStatusOutput`（L1086）の日本語表記を `(?:うるう\|閏)インジケーター?` へ対応（fixture `jp_leap3_no_macron` + `PS51-W32TM-02` 追加）。`Initialize-NativeWin32`（L707-714）に `TryAssignProcessToJobObject(..., out int win32Error)` を追加し `Invoke-BoundedChildProcess`（L893）から呼出し。 |
| **`A3-FIND-05`** | **LOW** | 未対応・持越し | `job_*` キー一部非統一、64 KiB 出力上限実測、一時ファイル削除失敗パス実機確認、`nativeReady=false` 時タイムアウト後のフォールバック `Dispose` 競合余地は変更拡大を避け Phase 1-B または後続保守へ持ち越し。 |

---

## 2. 検証区分の厳密な分離

| 検証区分 | 状態 | 件数・内容 |
|---|---|---|
| `STATIC_ANALYSIS` | **実行済み (`7/7 PASS`)** | `A4-ST-01`〜`07`（BOM、`$`/`PS7`/禁止語、`Get-RecordField`、全 11 mutation `count==1`、28 ユニーク ID/`test_registry.json` 整合、長音なし/Job ラッパー、文書整合） |
| `SPEC_MODEL_CHECK` | **実行済み (`2/2 PASS`)** | `A4-MOD-01`（日本語 7 fixture CP932 往復）、`A4-MOD-02`（実スキーマ圧縮 JSON 0/8/16 PID = `6,715 / 9,291 / 11,868 B <= 16,384 B`） |
| `PROTECTED_FILES` | **実行済み (`1/1 PASS`)** | `A4-PROT-01`（`rules-main` clean、`142/142` ファイル SHA-256 不変、A1/A2/A3 原本無変更） |
| `ACTUAL_POWERSHELL_EXECUTION` | **未実行（Windows PS 5.1 待ち）** | PS 5.1 実パーサー・本番関数直接テスト **`28` ユニーク ID**、隔離 mutation test **`11` ケース**（PASS 未計上） |
| `WINDOWS_RUNTIME_VERIFICATION` | **未実行（Windows 実機待ち）** | `Add-Type` / Win32 P/Invoke / 実 NTFS ACL・reparse / 日本語 `w32tm.exe` / DO 実型 / `P1B-00`〜`P1B-09` |

---

## 3. 残存リスク・維持される安全条件・非干渉

- **残存リスク**: `A3-FIND-05` の 4 項目、第 1 層（運用者手動配置・ACL/reparse/SHA-256 確認）への起動前依存、ハードリンク数未検査、`Process.Start`〜Job 登録間の競合窓、Job 外 COM サービス、30 秒 `OverallTimeoutSeconds` の処理予算性（親内同期処理の強制中断不可）、実機日本語 `w32tm` エンコーディング/DO 実コマンド型未確認。
- **維持される安全条件**: `C:\llama-build\automation` 禁止、第一候補 `C:\llama-build\admin-tools` / 代替 `C:\Program Files\Evox2\AdminTools`、固定出力先 `C:\ProgramData\Evox2\AdminPreflight`、CommandLine/CIM/`owner_account` 禁止、UTF-8 BOM、`$input` 不使用、テストバイパスなし、セッション開始前 1 回・同一 Boot 30 分以内位置づけ。
- **継続制約**: `M-03` **OPEN** / `M-19` 原判定 **HOLD** / 正式配置 **HOLD** / GPU 検証 **HOLD** / 承認済み GPU 計測ケース **0 件** / 公式カーソル **`System 75226` / `Application 49460`** / **B01 非干渉**（B01 は A4 に依存せず独立再開）。
