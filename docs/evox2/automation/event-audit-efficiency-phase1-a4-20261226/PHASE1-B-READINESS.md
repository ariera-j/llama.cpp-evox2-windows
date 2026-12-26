# Phase 1-B 移行可否評価（`PHASE1-B-READINESS.md`）

## 1. 判定

> **`READY_FOR_PHASE1_B_WITH_CONDITIONS`**
> （注: 本レビュー自体は実機操作承認を意味しない）

## 2. 根拠
- `A3-FIND-01`（`OrderedDictionary` での時刻同期黙殺）、`A3-FIND-02`（`MUT-02` 3 箇所置換による構文エラー）、`A3-FIND-03`（28 vs 22 件数不整合）がいずれも解消され、`P1B-01` の合格条件（`28/28 PASS`, `PS51_EXPECTED_TEST_IDS_VERIFIED=28/28`, `11/11 KILLED`）と実装・`test_registry.json`・文書が完全整合した。
- 新規指摘は LOW 2 件（`A4-FIND-01`, `A4-FIND-02`）のみで、Phase 1-B 開始を妨げる BLOCKER / HIGH / MEDIUM は 0 件。

## 3. Phase 1-B 移行時の必須条件（順序厳守）
1. **運用者による明示承認**（本独立レビュー通過のみで実機実行を開始しない）。
2. **B01 との非並行確認**（B01 は本レビューおよび Phase 1-B に依存せず独立再開可能）。
3. **`P1B-00` 保護配置・実効権限・SHA-256 確認**:
   - 配布物 5 ファイル（本体 PS1・直接テスト・mutation・`offline_scenarios.json`・`test_registry.json`）の SHA-256 照合。
   - 第一候補 `C:\llama-build\admin-tools`（または代替 `C:\Program Files\Evox2\AdminTools`＋中間親 `C:\Program Files\Evox2`）、出力ルート `C:\ProgramData\Evox2\AdminPreflight`＋親 `C:\ProgramData\Evox2` の所有者・ACL・reparse・`ai`/`evox2-runner` 変更不可確認。
4. **`P1B-01` 通常権限隔離環境での事前テスト合格（最初の管理者実行より前に必須）**:
   - `PS51_DIRECT_TESTS_TOTAL=28 PASS=28 FAIL=0`
   - `PS51_EXPECTED_TEST_IDS_VERIFIED=28/28`
   - `PS51_MUTATION_TOTAL=11 KILLED=11 SURVIVED=0 INVALID_MUTATION=0 HARNESS_ERROR=0`
5. **段階的な管理者非 GPU 検証（`P1B-02`〜`P1B-09`）**:
   - `P1B-05`: 日本語 Windows 11 実機の `w32tm.exe` 出力エンコーディング・`GetOEMCP()`・`Leap Indicator` 表記および `DeliveryOptimization` 実コマンド型確認（`Function` 時は事前緩和せず停止評価）。
   - `P1B-06`: `child -> grandchild` 孫プロセス停止（残留 0 件）、Job 登録失敗と `job_assign_win32_error` 記録、`ReadStreamBoundedAsync` 64 KiB 超過/ドレイン、子一時ファイル削除失敗、16 PID 実圧縮 JSON サイズ実測。
