# HIP-5B-3B-R3

**B1a-2 HOLD。低精度時計による同一性判定失敗を実機で再現した。** 確認後に PP-A0 専用 reader を高精度時計へ切り替えた。別 run は外側 SSH の65秒制限で終了値124、stdout 0 bytes。実機側の開始、判定、解放が未確認のため、全体 preflight・stage には進んでいない。

## 実測

| 採取値 | FILETIME |
|---|---:|
| contrast 開始 GetSystemTimeAsFileTime | 134410286729360402 |
| contrast 開始 GetSystemTimePreciseAsFileTime | 134410286729504798 |
| 試験子 Creation FILETIME | 134410286729467317 |

試験子の Creation FILETIME は低精度時計より 106,915 × 100 ns 後、高精度時計より 37,481 × 100 ns 前。診断 run で失敗した比較は低精度時計との比較1件。元と再 open の PID 10160・Creation FILETIME は同値、親 PID 14976、実行ファイル、固定 argv、保持 handle の最終再確認も一致。終了値0、元 handle による終了確認・閉鎖、終了後 snapshot で不在を確認した。R2 には比較値が残っていないため、R3 の再現により同じ機序を実証した範囲で評価する。 [診断 JSON](evidence/diagnostic-decision.json) · [時刻比較](evidence/clock-comparison.tsv)

Native の baseline、contrast、post は 9.3177 ms、7.3367 ms、7.9190 ms。試験子 wait は 3,013.3827 ms。時計の比較値は整数 FILETIME、順序と所要時間は monotonic/QPC ベース。許容幅を設けず、時刻逆行、未来の Creation FILETIME、PID/PPID 不一致、アクセス不能、snapshot 変化は HOLD。コマンドライン全体の記録は行っていない。 [Microsoft の UTC 時計 API](https://learn.microsoft.com/en-us/windows/win32/api/sysinfoapi/nf-sysinfoapi-getsystemtimepreciseasfiletime) · [Microsoft の QPC と UTC 時計の使い分け](https://learn.microsoft.com/en-us/windows/win32/sysinfo/acquiring-high-resolution-time-stamps)

## 判定

| 工程 | 判定 | 根拠 |
|---|---|---|
| B0 | PASS・再利用 | R2 の ZIP、SHA256SUMS、内部22/22、固定3 ref、以前の実行入力同一性。76 PASS / 1 SKIP、接続41、補助12を再利用。R2 の8件、R3 の16件（診断と最終版で各16件）をオフライン再実行 |
| B1a-1 | PASS・R2再利用 | 現在の Radeon、driver、UMA を確認した成功済み読取り経路を維持。R3 での新規 GPU/UMA 測定なし |
| B1a-2 診断 | HOLD・原因再現 | 低精度時計による拒否、試験子の終了と解放を実証 |
| B1a-2 高精度 | HOLD | SSH が65秒でタイムアウト。PowerShell parser、実機上の開始・判定と解放は未確認 |
| B1b・B1c | SKIP | 全体 preflight 候補を保全。実機での適格化と stage 転送は未実施 |
| B2～B6 | SKIP | 常駐 presence、GPU read-only probe、接続適格化、runtime/ABI、独立 EXE は未実施 |

実機 SSH 2件、SCP 0件。診断後の時計選択変更による別条件 run は1件。同一条件の自動再試行・タイムアウト後の再接続は0件。実機操作または GPU 反復の手動承認要求は0件、共有配置1件。監督共通コード・GPU読取り経路・設定・権限変更、PP-A0 GPU 演算、明示割当、GitHub 書き込みは各0件。3C へ移行していない。 [原 SSH ログと手順](COMMANDS.md)

再開時は高精度確認 run の残留状態と SSH の状況を運用者判断で確認してから、当候補の Windows 判定を確定する。全体 preflight と後続 stage の条件はその後に判定する。
