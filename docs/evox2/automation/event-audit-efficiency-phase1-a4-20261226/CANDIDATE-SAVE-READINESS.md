# GitHub 候補保存可否評価（`CANDIDATE-SAVE-READINESS.md`）

## 1. 判定

> **`READY_FOR_CANDIDATE_SAVE_WITH_CONDITIONS`**

## 2. 根拠
- A3 独立レビューの必須是正 3 件（`A3-FIND-01` HIGH, `A3-FIND-02` HIGH, `A3-FIND-03` MEDIUM）および `A3-FIND-04`（LOW）がすべて限定差分で適切に修正された。
- 新規指摘は **BLOCKER 0 / HIGH 0 / MEDIUM 0 / LOW 2**（`A4-FIND-01`, `A4-FIND-02`）のみであり、いずれも安全性劣化や誤った `CLEAR_SNAPSHOT` に繋がらず、**不必要な A5 修正工程は不要**と判断する。
- 持越し課題 `A3-FIND-05`（`job_*` キー一部非統一、64 KiB/削除失敗の実機未検証、`nativeReady=false` フォールバック `Dispose` 余地）は候補保存を妨げるものではない。

## 3. 候補保存時の必須条件
1. **未正式採用・HOLD 付き候補**として保存すること（正式採用・実機配置・`TOOL-PINS` 更新・GPU 計測承認を意味しない）。
2. 保存文書・コミット記録に、ThinkPad オフライン検証済み範囲（`STATIC_ANALYSIS`, `SPEC_MODEL_CHECK`, `PROTECTED_FILES`）と未実行範囲（`ACTUAL_POWERSHELL_EXECUTION` 28/11 件、`WINDOWS_RUNTIME_VERIFICATION` `P1B-00`〜`P1B-09`）、および既知残存課題（`A3-FIND-05`, `A4-FIND-01`, `A4-FIND-02`）を明記すること。
3. 既存保護資産 `142/142`・`M-01`〜`M-03` A1/B01・公式イベントカーソル（`System 75226` / `Application 49460`）を変更しないこと。
