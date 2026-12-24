# HIP-5C-2C-E2C-2-SAVE-20261220 保存索引

- **保存日**: `2026-12-20` JST
- **候補作業ツリー**: `C:\llama-build\automation\w74` (`4a71c0f10c0c5eb44caac1bdd2b9c876bd7eee32`, tree `a033b39be1ea250c71ea20f6088928d6435887d5`)
- **確定報告書**:
  - [ROCMFP4-FAST-PLE16-HIP-5C-2C-E2C2-FINAL-20261220.md](../../../../../docs/evox2/ROCMFP4-FAST-PLE16-HIP-5C-2C-E2C2-FINAL-20261220.md)
  - [TG-HISTORY-AUDIT-1-20261220.md](../../../../../docs/evox2/TG-HISTORY-AUDIT-1-20261220.md)

## 収録ファイル

- `e2c2-runs-summary.tsv` / `e2c2-runs-summary.json`: 実行完了 17 ケース＋事前点検 HOLD `1113b-off-001` の独立再計算集計
- `b07-question-comparison.tsv`: B07 4 入力（56 問）の `score-quality.py` 採点結果と D3 各側 3 回比較
- `hold-and-operator-decisions.tsv`: HOLD 5 件＋事前点検 HOLD 1 件＋事前 HOLD 4 件の元判定・運用者判断・採用区別
- `HANDOVER-NEXT.md`: 次工程への引き継ぎ
- `launcher/`: 有人計測ランチャー（`Invoke-Attended.ps1` は `M-01-SAVE` `b5ec15ad...` → **`M-02-SAVE` で `f1aa9cc0...` に更新済み・M-01 修正維持・実機正式配置未実施**、`Read-PpEventDelta.ps1` は `afe2b126...` → **`M-02-SAVE` で `a2d3d3c9...` に更新済み・実機正式配置未実施**、**上位コントローラー候補 `Invoke-AttendedBatch.ps1` (`728bf176...`) は `M-03-SAVE` で候補保存・正式採用保留・`OPEN`**）、固定ピン JSON（`TOOL-PINS.json` 無変更）、採点スクリプト、正答キー `B07-KEYS/`、Runbook、改訂検証計画、回帰テスト（`tests/Test-M01MonitorLifecycle.ps1`, `tests/Test-M01WindowsResource.ps1`, `tests/Test-M02EventAudit.ps1`, `tests/fixtures/`, `tests/Dummy-InvokeAttended.ps1`, `tests/Test-M03AttendedBatch.ps1`）。[M-01 記録](../../../../../docs/evox2/automation/M-01-MONITOR-LIFECYCLE-20261223.md) · [M-02 記録](../../../../../docs/evox2/automation/M-02-KNOWN-BENIGN-EVENTS-20261223.md) · [M-03 記録](../../../../../docs/evox2/automation/M-03-ATTENDED-BATCH-20261224.md)
- `monitor-audit/`: 監視・監査ツール修正履歴、R1D-R1 非 GPU 回帰 `34/34 PASS` 証跡、WER 39 件比較、停止遅延サマリー
- `tg-history-audit-1/`: TG 速度目標・履歴・高速化候補調査成果物一式（`SHA256SUMS` 一致確認済み）
