# 操作記録

SSH 15回、SCP 11回、コンパイル1回、再コンパイル0回、SSHタイムアウト0回。事前確認の再実施はpreflight 2回と、運用者のイベント判断後の回復再確認1回。承認はイベント処置の運用者確認1回、共有配置のsandbox承認1回。Windows操作の手動sandbox承認は0回。

- SSH冒頭2回で実機AGENT-RULES、固定GitHub 3 ref、同じmainのランブックとWINDOWS-HANDOFFを読取り。
- R8 ZIPをworkspaceにコピーし、外側SHA-256を照合。workspace内で展開し、内側233項目を検証。
- d53r9a、d53r9b、d53r9cの各8ファイルをSCPし、転送前後SHA-256を照合。固定 -File phase.ps1 Preflight を順に実行。最初の2回のPID番号によるHOLDを保存。
- d53r9cで固定 -File recovery.ps1 を実行。Application 47202のHOLDを回収。運用者判断後に、ビルド入力と回復再確認用の計18ファイルをSCPし、SHA-256を照合。
- 固定 -File recovery-cleared.ps1 で回復と新規イベントを確認し、固定 -File build.ps1 でWindows x64独立EXEを1回ビルド。Buildの原ログとEXEをSCP回収。
- ローカルで objdump -f と objdump -p を使用し、Windows dumpbinの結果と照合。実機・回収EXEのサイズとSHA-256を照合した。
- 個別argv、時刻、終了値、stdout/stderrは evidence/ に保存。SSH/SCPは -F /dev/null、BatchMode=yes、ControlMaster=no、ControlPath=none、StrictHostKeyChecking=yes。固定スクリプトはPowerShell 5.1 parser、単一UTF-8 BOM、予約変数不使用。
