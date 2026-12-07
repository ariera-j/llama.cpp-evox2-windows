# 運用者の残留解放記録

情報源は運用者が R5 依頼に記載したローカル PowerShell 照会。時刻は2026-12-06 20:04:54 JST、各 SessionId 0。

| PID | プロセス | PPID |
|---:|---|---:|
| 9336 | cmd.exe | 3160 |
| 18256 | conhost.exe | 9336 |
| 3572 | powershell.exe | 9336 |

3572 の起動 argv は旧 R3 の Console.In.ReadToEnd 方式と一致。管理者が PID 3572 だけを停止し、その後3 PID は Get-Process で0件。運用者による確認時、通常ユーザーは一部 StartTime および CommandLine を取得できなかった。今回の runner は管理者への切替・プロセス停止・権限変更を実施していない。

R5 Recovery は現在の boot 71899 で旧3 PID の不在に加え、RAM/commit、P-MODE、調査対象 lock、named event、イベントと非 CIM interpreter census を照合した。 [運用開始時の判定](evidence/Recovery/decision.json)
