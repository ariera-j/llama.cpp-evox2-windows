# Windowsローカル転送監視の独立BACKLOG

**未着手。D1の終了記録とは独立した監視改善項目。**

- D1-R2の4試行目では、Event Watchが `transfer-heartbeat.json` の読み取り時に `Permission denied` を記録し、安全停止した。直前の転送サンプルはBITS・更新とも0件。根本原因は未確定。
- 調査候補は `Watch-Transfers.ps1` の `File.Replace` と `model-events.py` の `read_bytes()` の並行動作。着手時はWindows上の非GPU試験で、両プロセスの読取り・置換のタイミングと共有モードを照合する。競合、実際のアクセス拒否、監視喪失がログで区別できるか確認する。
- 将来変更を検討する場合も、転送・更新の検出、heartbeatの鮮度とreceipt照合、読み取り失敗時の停止、回復・終了監査を維持する。

[中間結果と停止証跡の所在](r2-results/RESULTS.md)
