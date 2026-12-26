# 次工程引継ぎ（`EVENT-AUDIT-EFFICIENCY-PHASE1-A4-SAVE-20261226` 完了後）

> **2026-12-26 年末方針追補**: 2026-12-27 からの長期不在後の年明け再開では、**B01 の即時再開より A4 Phase 1-B を優先**する（順序: ①長期停止後の実機再点検 → ②A4 Phase 1-B → ③イベント監査効率化 → ④B01 再開）。既存の Phase 1-B 計画（`P1B-00〜P1B-09`）・残存課題・承認条件・B01 非並行条件は変更しない。[B01 年末保存](../m01-m03-cumulative-b01-year-end-save-20261226/README.md) · [年明け再開用 HANDOVER](../m01-m03-cumulative-b01-year-end-save-20261226/HANDOVER-NEXT.md)

- **記録日**: `2026-12-26 JST`
- **本工程の状態**: A4 実装候補・設計文書・検証証跡・独立レビュー結果の GitHub `main` 保存工程（**Phase 1-B・正式採用・実機配置には自動移行しない**）。

---

## 1. 保存後の固定ステータス

- **A4**: レビュー済み・**未正式採用候補**（[`tools/evox2/admin-preflight/`](../../../tools/evox2/admin-preflight/README.md)）
- **独立レビュー判定**: `READY_FOR_CANDIDATE_SAVE_WITH_CONDITIONS` / `READY_FOR_PHASE1_B_WITH_CONDITIONS`（BLOCKER 0 / HIGH 0 / MEDIUM 0 / LOW 2、候補保存前必須修正 0 件、A5 現時点不要）
- **Phase 1-B**: **未実施、運用者承認待ち**
- **管理者実行**: **未承認**
- **正式配置**: **HOLD**
- **GPU 検証**: **HOLD**
- **承認済み GPU 計測ケース**: **0 件**
- **`M-03`**: **OPEN** / **`M-19` 原判定**: **HOLD**
- **公式イベントカーソル**: **`System 75226` / `Application 49460`**（未更新）
- **`TOOL-PINS`**: **未更新**

---

## 2. Phase 1-B の次回再開条件（順序厳守）

1. **運用者の明示承認**
2. **B01 との非並行確認**（B01 は A4 / Phase 1-B に依存せず独立実施可能）
3. **`P1B-00` の保護配置・実効権限・SHA-256 確認**:
   - GitHub から取得したスクリプトを運用者が手動で保護配置先に配置（本保存工程では未配置）。
   - 第一候補: `C:\llama-build\admin-tools`（実機 ACL と祖先の安全性が確認できない場合は採用しない）。
   - 代替配置先: `C:\Program Files\Evox2\AdminTools`（中間親 `C:\Program Files\Evox2` を含む確認必須）。
   - 出力ルート: `C:\ProgramData\Evox2\AdminPreflight`（親 `C:\ProgramData\Evox2` を含む確認必須）。
   - 配布物 5 ファイルの SHA-256 照合、`ai`/`evox2-runner` からの変更不可確認。
4. **`P1B-01` の通常権限隔離テスト合格**（最初の管理者実行より前に必須）:
   - `PS51_DIRECT_TESTS_TOTAL=28 PASS=28 FAIL=0`
   - `PS51_EXPECTED_TEST_IDS_VERIFIED=28/28`
   - `PS51_MUTATION_TOTAL=11 KILLED=11 SURVIVED=0 INVALID_MUTATION=0 HARNESS_ERROR=0`
5. **段階的な管理者非 GPU 検証（`P1B-02`〜`P1B-09`）**:
   - 日本語 `w32tm.exe` 実出力と文字コード、DO 実コマンド型、`stdout`/`stderr` 64 KiB 超過・ドレイン、一時ファイル削除失敗、子・孫プロセス停止と残留確認、Job Object 登録失敗記録を確認。

---

## 3. 未検証事項・残存課題（削除禁止）

### 未実行検証（Windows PS 5.1 / 実機待ち）
- Windows PS 5.1 本番関数直接テスト `28` 件
- mutation test `11` 件
- `Add-Type` / C#
- Win32 Job Object
- 実 NTFS ACL / reparse
- 日本語 `w32tm`
- DO 実コマンド型

### 正式採用前または後続保守で対応
- `A3-FIND-05` の残存項目
- `A4-FIND-01`: `W32Time Stopped` 時の安全側 `exit 3` 昇格
- `A4-FIND-02`: `test_registry.json` の PS ランタイム自己重複検査

### 設計上の残存制約
- 起動前保護は運用者の手動配置・ACL/reparse/SHA-256 確認に依存
- ハードリンク数未検査
- `Process.Start`〜Job 登録間の競合窓
- Job 外 COM サービス
- Job 登録失敗時の孫プロセス残留可能性
- `OverallTimeoutSeconds` は処理予算であり、親プロセス内同期処理の厳密なハードタイムアウトではない
