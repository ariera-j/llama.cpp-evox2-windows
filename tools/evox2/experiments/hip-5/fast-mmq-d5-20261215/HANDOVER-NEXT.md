# 次工程引継書：D5C MTP ON 検証（2026-12-16 以降）

## 1. 次の開始工程

- **工程名**: `D5C`（`MTP ON` 検証、`MODEL-VALIDATION-PLAN.md` Gate 3 参照）
- **使用ビルド・worktree（新規ビルド原則不要）**:
  - 固定コミット: `b77fb184453124bb4e0d7173417548b0d70f928f` (`experiment/hip-5c-2c-d5b-tiny-fix-20261215`)
  - 固定 worktree: `C:\llama-build\automation\w72`
  - 固定 runtime: `C:\llama-build\automation\w72\build-r-d5b2\bin\Release` (`b12708`, `BuildIdentity=Verified`, 既存 `w72` runtime を再照合して使用)

## 2. D5C 計測計画（開始時に引数・入力・モデル・反復回数・判定基準を固定）

- **基本条件**: 64k コンテキスト、**`MTP ON`**、`DraftMax=2`、**`FAST MMQ OFF / ON` 比較**
- **記録・確認項目**:
  - `PP` / `TG`（tok/s）、実生成トークン数、`draft acceptance`
  - **`T=2〜3` の MTP 検証ステップで従来 fallback が維持されること**
  - **prefill 側の `FAST MMQ` dispatch が動作すること**
  - **`draft acceptance` 低下が既存許容基準 `2 percentage points` 以内であること**
  - 生成品質、RAM / commit、ADLX、終了後回復
  - 必要に応じた反復計測

## 3. 開始時の実機確認（今日の値を流用しない）

- 新しい boot 情報（`LastBootUpTime` / `Boot RecordID`）、LUID、System/Application 最新イベントカーソル、Windows Update・BITS・Delivery Optimization 転送状況を開始時に新規取得する。
- **未解決・保留事項**:
  - `D5B-2B` 追加 System32 DLL（`f1-base-001` 26 件、他 6 試行各 25 件、`D-2F` 承認済み 26 件とパス・SHA-256 完全一致）は `PENDING_OPERATOR_REVIEW` のまま保全済み。運用者の明示承認後に別ファイルへ記録する（[DLL-APPROVAL-STATUS.md](d5b2b-gpu-regression/DLL-APPROVAL-STATUS.md)）。
  - FAST MMQ 正式採用は **HOLD（既定 OFF）**。`MH-Hard` 再現的退行 4 件は未解消、`teacher-forced logits` 比較は保留、修正版 `b77fb184` での PPL 全体再計測は未実施。
  - `D5C` 完了後は `F-A01` 修正の製品移植候補（`E-2`）への適用、製品ビルド、累積回帰を予定し、その後 `HIP-6` として TG 直接 dot 統合と 32k/64k/128k/256k 性能比較を予定する。
