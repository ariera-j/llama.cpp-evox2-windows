# B0 実行計画

固定 SSH 設定は `-F /dev/null -o BatchMode=yes -o ControlMaster=no -o ControlPath=none -o StrictHostKeyChecking=yes`。接続前に stage の依存閉包を照合。B1 は既存の P-MODE 読み取りと RAM/API、イベントおよび競合を読む。16 GiB RAM/commit、Performance、イベント読取、競合なし、boot を確認してから新規短名 stage を作成し、SHA-256 を比較する。

実行順は B1 preflight、stage 転送・検証、B2 collector 構文解析と qualify_driver 1 回（正常1、EOF1）、B3 R1 replay 22 件と補助 Gate/無害子 12 件、B4 RAM native 25 サンプルと既存 reader 比較、B5 イベント/存在観測、B6 回収。個別段階は終了コード・解放・保全ログ・必要な事後 RAM/commit・boot・P-MODE・イベントを確認してから進む。B4 の独立 RAM thread 以外は合成メモリ値で fault を試験する。GPU live、モデル、ビルドは起動しない。認証・ホスト鍵失敗、予定外の異常、回復不能、証跡欠測で後続実機操作を止める。

固定実行の Python は `<固定 Python 3.14.9> -B`。B2 は `qualify_driver.py <新規出力ルート>`、B3 は `test_recovery_r1.py <新規CSV>` と `qualify_windows.py gate`。B4 は `qualify_windows.py ram`。Windows 構文・collector 呼出しは Windows PowerShell 5.1 を使用する。
