# HIP-5B-3B-R4

**R4-D HOLD。前回 run の残留と回復を確認できなかった。** stdin なしの最小 SSH は 0.316 秒、終了値 0、Windows 26300.10075 を返した。続く読み取り専用回復照会は 0.467 秒、終了値 0、stdout 0 bytes。開始マーカー、プロセス一覧、判定 JSON はいずれも得られなかった。複数行を外側の PowerShell -Command に渡したため、Windows 側で引数がどう解釈されたかは未確認。stderr は両接続とも OpenSSH 鍵交換警告222 bytes。 [最小接続](evidence/d1-session.json) · [回復照会の argv](evidence/d2-recovery.json) · [原 stderr](evidence/d2-recovery.stderr)

| 工程 | 判定 | 結果 |
|---|---|---|
| R4-A / B0 | PASS | 固定3 ref、R3 ZIP内31/31一致、R2 8件と R3 16件の再実行PASS |
| R4-B / C | オフラインPASS | 本文検証、厳密な親 argv・run ID・FILETIME、旧 reader の残留分類、timeout 時の部分ログ、試験子の元 handle 解放を含む19件PASS |
| R4-D | HOLD | 現 boot、前回プロセスの PID/FILETIME/PPID、RAM/commit、P-MODE、named event、lock、両イベントチャネルの判定は未成立 |
| R4-E1 / E2 / E3 | SKIP | 回復未確認。ReadLine、Python pipe、高精度 reader の Windows 対照は未実施 |
| B1b・B1c、B2～B6 | SKIP | 全体 preflight、stage、presence、GPU probe、独立 EXE は未実施 |

候補は受信前 BOOT、受信バイト数と SHA-256、PS5.1 parser、DOCS/PYTHON/子の終了マーカーを持つ。受信8秒、起動後 watchdog 55秒、git 3～4秒、Python 20秒。受信・watchdog と子プロセスの解放は Windows では未検証。初回 Add-Type 前の停滞と watchdog 発火時の孫プロセス解放も未確認。候補の送信本文、照合可能な bootstrap 平文、原ログを同梱した。 [候補 transport](evidence/readline-bootstrap-template.ps1) · [reader差分](evidence/process-reader-r3-to-r4.diff)

SSH 2件、SCP 0件、判定欠測1件、実機再試行0件。手動承認要求は共有配置1件、実機操作・GPU反復は0件。権限・ACL・認証・sandbox・WMI、監督本体、GPUコードの変更は0件。PP-A0 GPU実行・明示GPU割当・GitHub書き込みは0件。3Cへ移行していない。
