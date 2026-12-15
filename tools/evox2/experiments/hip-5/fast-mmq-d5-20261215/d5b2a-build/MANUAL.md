# D5B-2A 手動実行

通常権限 Windows PowerShell 5.1、正常な対話環境で行う。実機配置済みのファイルを使い、ZIPで上書きしない。事前に起動時点検、更新・全ユーザーBITSと配信の最適化・転送停止、競合なし、16 GiB床と監視・停止可能性を確認する。boot 75900、LUID d65a 専用。変化時は旧カーソル流用禁止、再適格化までHOLD。PowerShell実行ポリシーは変更しない。

以下は**1行ずつ**。数値試験は D-2F のローカルJob、ADLX、17変数（TEMP/TMP/LOCALAPPDATA/USERPROFILE必須）、RAM/commit入場18 GiB、停止16 GiB、60秒、事前・事後イベント監査、WDDM回復、モジュール監査を使用。イベントは実行中のリアルタイム監視ではない。各回の終了直後に $LASTEXITCODE、runs配下の証跡と CASES.md を確認。0かつ全条件合格まで次の行を実行しない。3は追加DLL要確認で、パス・SHA・発行元を運用者が確認し別記録で承認するまでHOLD。既存監査結果の書換え禁止。その他の非ゼロ、異常、監視欠落、回復不足で停止。再試行・再接続・再起動を自動化しない。

    Set-Location C:\llama-build\automation\d5b2a
    powershell.exe -NoProfile -File .\Invoke-D5B.ps1 -Action Preflight

## Step 1

    powershell.exe -NoProfile -File .\Invoke-D5B.ps1 -Action Run -RunId f1-base-001

## Step 2

    powershell.exe -NoProfile -File .\Invoke-D5B.ps1 -Action Run -RunId f1-tiny-001

## Step 3

    powershell.exe -NoProfile -File .\Invoke-D5B.ps1 -Action Run -RunId f1-tail-001
    powershell.exe -NoProfile -File .\Invoke-D5B.ps1 -Action Run -RunId f1-compact-001
    powershell.exe -NoProfile -File .\Invoke-D5B.ps1 -Action Run -RunId f1-heavy-001
    powershell.exe -NoProfile -File .\Invoke-D5B.ps1 -Action Run -RunId f1-outlier-001

停止は別窓で同じディレクトリから以下のIDを実際の実行IDに置き換える。画面異常、ドライバ障害、イベント警報、メモリ急減、監視不成立では後続禁止。

    powershell.exe -NoProfile -File .\Invoke-D5B.ps1 -Action Stop -RunId f1-base-001

Step 4 は PP.md を参照。実行済みのIDを再利用しない。
