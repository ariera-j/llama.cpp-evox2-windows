# R11D-2-R1 再開

1. ZIP の外側 SHA-256、CRC、内部 SHA256SUMS を検証する。実機の前回 R11D-2 出力と今回の GPU なし診断は別 root に保全済み。正式候補は C:\llama-build\automation\d53r11d1r1\candidate-source。
2. 今回の GPU なし host-task は初回で HOLD。evidence/host-timing.json、host-task.json と host-task/gpu-host.qpc.jsonl を確認する。終了時固定監査は未成立、所有 handle 解放、対象 PID 不在、タスク Ready／0 instance／result 0 を確認した。
3. 既存 GPU 観測設計の案Bを別工程でレビューする。P-MODE 独立鮮度・失効時の停止、実行許可・回復窓への適用、終了時固定監査を定義して承認を得る。1,000 ms 条件を維持する。条件不成立のまま B3-2 と PP-A0 を開始しない。
4. 新条件での診断と B3-2 の個別承認を受け、2A 通過後に small-2-valid の正式 pin、capsule/config、run_pp.py check、単発承認をそろえる。HIP-5C-1 は総合 PASS 後の別工程。
