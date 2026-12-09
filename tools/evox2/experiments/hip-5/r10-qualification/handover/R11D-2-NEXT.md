# R11D-2 再開条件

1. レビュー ZIP の外側 SHA-256、CRC、SHA256SUMS を照合する。今回の HOLD は承認済み1 run の初回 GPU host sample での1,000 ms期限超過。read-only GPU probe と PP-A0 の起動は0回。
2. `evidence/b3-timeout-analysis.json`、`evidence/b3-runtime/repeat-probe/gpu-host.{stdout,stderr,qpc.jsonl}`、REPORT.md の時系列を用いる。P-MODE は取得できたが、タスク要求から新規結果まで約1,047 ms。既存閾値、タスク定義、P-MODE 経路は維持している。R3B 設計記録の案Bを扱う場合は別工程でレビューする。
3. 実機再開は boot・固定ピン・画面・イベント・回復条件の再確認と個別承認から。旧診断出力、CPU HOLD lock、固定 EXE は保全し、一意の診断ルートを使う。2A を通過してから DLL 実行前 pin、正式 capsule/config、run_pp.py check と 2B 1回の承認を揃える。checkpoint は履歴・計画用。
4. 正式候補は R11D-1-R1 の同一 candidate-source。2B は有界 SSH driver、外側 lease、内部 census、終端確定証跡を維持する。HIP-5C-1 は R11D-2 総合 PASS と後続の個別承認が必要。
