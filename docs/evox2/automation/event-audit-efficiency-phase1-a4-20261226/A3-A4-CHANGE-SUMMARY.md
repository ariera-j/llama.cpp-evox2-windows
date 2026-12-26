# A3 → A4 変更サマリー（差分レビュー用ガイド: `A3-A4-CHANGE-SUMMARY.md`）

本ドキュメントは、A4 差分レビュー担当者が A3（`51db79e9...`）からの限定修正箇所を効率よく確認できるよう、変更ファイル一覧・変更関数一覧・指摘 ID 対応をまとめたものである。

---

## 1. A3 からの変更ファイル一覧（ツール・テスト・文書）

| 区分 | ファイルパス | Diff 行数 (A3→A4) | 対応指摘 ID | 主な変更概要 |
|---|---|---|---|---|
| **本番スクリプト** | `tools/evox2/admin-preflight/Invoke-Evox2AdminPreflight.ps1` | `+89 / -21` | `A3-FIND-01, 04` | `Get-RecordField` 追加、`Read-TimeSyncState`/`Resolve-OverallStatus`/Entrypoint の `OrderedDictionary`/`IDictionary` 対応、`TryAssignProcessToJobObject` C# ラッパー、`(?:うるう\|閏)インジケーター?` |
| **ツール README** | `tools/evox2/admin-preflight/README.md` | `+1 / -1` | — | Phase 1 A4 表記更新 |
| **PS5.1 直接テスト** | `tools/evox2/admin-preflight/tests/Invoke-AdminPreflightOfflineTests.ps1` | `+115 / -18` | `A3-FIND-01, 03, 04` | `test_registry.json` 照合（重複・欠落・未知 ID 検出）、`PS51-STATUS-08` 拡充（`OrderedDictionary`/`Hashtable`/`PSCustomObject`/欠損/`$null`/型不正/`ok_zero`）、`PS51-W32TM-02` 長音なし検証、`PS51-MUTHARNESS-01` 基準値 `28` 化 |
| **mutation ハーネス** | `tools/evox2/admin-preflight/tests/Invoke-AdminPreflightMutationTests.ps1` | `+77 / -33` | `A3-FIND-02, 03` | `MUT-02` 固有複数行アンカー化（`L187-189` 単独一致）、`Get-SubstringMatchCount` と `expected_matches=1` 厳密照合、`test_registry.json` 基準（`28` 直接 ID / `11` mutation ID） |
| **テスト単一参照元（新規）** | `tools/evox2/admin-preflight/tests/fixtures/test_registry.json` | 新規作成 | `A3-FIND-03` | 直接テスト `28` ユニーク ID および `11` mutation ID/期待 FAIL の単一参照元 |
| **オフライン fixture** | `tools/evox2/admin-preflight/tests/fixtures/offline_scenarios.json` | `+1 / -0` | `A3-FIND-04` | `jp_leap3_no_macron`（「うるうインジケータ: 3(未同期)」）追加 |
| **静的/モデル検証** | `tools/evox2/admin-preflight/tests/verify_admin_preflight_static.py` | `+110 / -110` | `A3-FIND-01..04` | `A4-ST-01..07`・`A4-MOD-01..02`・`A4-PROT-01` 実装（全 11 mutation アンカー `count==1`、28 ユニーク ID/29 呼出箇所照合、文書整合検査） |
| **Phase 1-B 計画** | `PHASE1-B-NON-GPU-TEST-PLAN.md` | `+10 / -9` | `A3-FIND-03` | 配布物 5 ファイル照合、`P1B-01` 合格基準を `28/28 PASS`・`PS51_EXPECTED_TEST_IDS_VERIFIED=28/28`・`11/11 KILLED` へ更新 |
| **その他引継文書** | `ADMIN-DEPLOYMENT-PROCEDURE.md`, `SECURITY-BOUNDARY-DESIGN.md`, `TIMEOUT-AND-PROCESS-DESIGN.md` | `+0 / -0` | — | A3 から無変更で継承（安全境界・30s 予算制約維持） |

> A3 からの実体変更はツール/テスト資産 `7` ファイル（うち新規 `1` ファイル）＋既存運用文書 `1` ファイル（`PHASE1-B-NON-GPU-TEST-PLAN.md`）のみ。A1/A2/A3 原本および `rules-main` 保護対象 `142` ファイルは一切無変更。

---

## 2. 本番スクリプト (`Invoke-Evox2AdminPreflight.ps1`) の変更関数一覧

| 関数名 | A4 行範囲 | 対応指摘 | 変更要点 |
|---|---|---|---|
| `Get-RecordField`（新設） | L66-88 | `A3-FIND-01` | `IDictionary`（`OrderedDictionary`/`Hashtable`）の `.Contains($Name)` と `PSObject.Properties[$Name]` を統一的に扱い、`found` と `value` を分離返却（キー不在・`$null`・`$false` を混同しない） |
| `Initialize-NativeWin32` | L707-714 | `A3-FIND-04` | C# ラッパー `TryAssignProcessToJobObject(IntPtr hJob, IntPtr hProcess, out int win32Error)` 追加 |
| `Invoke-BoundedChildProcess` | L892-894 | `A3-FIND-04` | `AssignProcessToJobObject` 直接呼出し＋PS 層 `GetLastWin32Error()` を C# ラッパー呼出しへ置換 |
| `Parse-W32TmStatusOutput` | L1086 | `A3-FIND-04` | `Leap Indicator` 日本語正規表現を `(?:うるう\|閏)インジケーター?` へ緩和（長音なし対応） |
| `Read-TimeSyncState` | L1811-1819 | `A3-FIND-01` | `$recentEvents.PSObject.Properties['time_service_35']` を `Get-RecordField` 経由へ変更 |
| `Resolve-OverallStatus` | L2224-2269 | `A3-FIND-01` | `$Checks.time_sync` の全フィールド参照を `Get-RecordField` 化（`OrderedDictionary` での黙殺解消、キー不在/`$null`/型不正を fail-closed 化、`$false` は正当値扱い、`ok_zero` 時のみ `event35_in_current_boot=$null` 許容） |
| Entrypoint (`$bootUtcArg`) | L2566-2567 | `A3-FIND-01` | `Get-RecordField -Record $bootInfo -Name 'boot_utc'` へ統一 |
