# 次工程への引き継ぎ（2026-12-20 バックログ棚卸し・権限監査保存後）

## 1. 確定事項（2026-12-20）

- **A〜D 群優先順位**: 運用者承認済み（[BENCHMARK-MONITORING-BACKLOG-AUDIT-20261220.md](../BENCHMARK-MONITORING-BACKLOG-AUDIT-20261220.md)）。**個々のツール実装はまだ未承認・未実施**。
- **Antigravity 権限設定（案 A）**: `read_file(/srv/evox2-handover)` 追加により、読み取り・検査・コピー・ワークスペース展開が手動承認 0 回、サンドボックス内は `ro` 拒否、サンドボックス外書き込みは手動承認維持（[ANTIGRAVITY-PERMISSION-AUDIT-2-20261220.md](../automation/ANTIGRAVITY-PERMISSION-AUDIT-2-20261220.md)）。
- **製品・高速化方針**: FAST PP MMQ 製品統合承認（既定 OFF 維持）、TG direct dot 未統合・未承認（OFF 維持）、常用版無変更。

## 2. 暫定開発スケジュール

- **12/21（月）**: Qwen4 の基本比較計測を優先（upstream プレビルド版と r6 手動計測用スクリプトを使用）。
- **12/22（火）以降**: `M-19` は初期対策完了・`CLOSED`（[M-19 記録](../automation/M-19-INVESTIGATION-SAFETY-20261222.md)）。**`M-01` は修正採用・非 GPU 検証完了で `CLOSED`**（[M-01 記録](../automation/M-01-MONITOR-LIFECYCLE-20261223.md)、正式ランチャー・監視ツールの実機配置・有効化・GPU 実測は未実施）。次工程は **`M-02` -> `M-03` -> 累積検証（配置・有効化・GPU 実測）** の順序で、個別承認のうえ実施する。
  - `M-19`（`CLOSED` / 初期対策完了）: 独立診断ツール（スキーマ 2）と運用規則を正式採用。PID `7448` 根因・保護プロセス同一性取得制限・有人検証・短命プロセス見落とし・正式ランチャー統合は残存課題として追跡。
  - `M-01`（`CLOSED` / 修正採用・非 GPU 検証完了）: 保持ハンドルと完了証跡を照合する新終了ライフサイクル修正を保存（`M-01-A` 54/28 件・`M-01-B` D1〜D7 PASS）。正式配置・有効化・`TOOL-PINS` 更新・有人正式 Run・実 ADLX/WDDM GPU 計測・EventAudit/回復確認・監視 heartbeat 対策（対象外）は未完了。
  - `M-02`（`OPEN` / 次工程）: `SecurityCenter ID 15` / `edgeupdate ID 0` の厳密 XML 限定追加（プロバイダー単位の広範な除外や過去 HOLD の再分類を行わない）。
  - `M-03`（`OPEN`）: r6 `Invoke-BenchmarkMatrix.ps1` を参考にした上位コントローラー最小版（安全確認・監査・停止条件省略なし、安全性確認済み範囲を明示）。
- **12/27〜1/4**: 開発休止予定。その前に安全な開発チェックポイントを確保する。
- **並行・後続**: MMQ と TG direct dot の共存検証を優先。TG 目標未達時の追加高速化は実測に基づき判断。MTP ON 時の PP 低下調査を課題として保持。Qwen4 対応 upstream の早期常用化を考慮し、全高速化候補の完了を移植開始の必須条件としない。

## 3. 実機・権限上の注意事項

- 前回最終観測カーソル（`System 78669 / Application 53461 / Boot FILETIME 134422094525000000 / LUID d7d0`）は過去記録であり、次回実機作業時に必ず再取得・再確認すること。
- Antigravity コマンド運用: bash ダブルクォート内にバッククォートを書かない。SCP とローカル `sha256sum` は別ツール呼び出しに分離。`/srv/evox2-handover` の読み取りはサンドボックス内、書き込み公開は手動承認（実公開手順は再検証未実施）。
