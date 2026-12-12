# 在席32k OFF/ON探索

固定C-3-R1統合バイナリ、Qwen3.8-Flash-Next ROCmFP4 FAST PLE16、同一32k実入力、ctx 32768、ubatch 1024、MTP OFF、seed 42。性能計測はdispatchログOFF。480秒、RAM/commitの16 GiB停止と開始時commit 110 GiBを維持する。OFFの監査・回復・無残留を確認してからONを個別承認する。各セル1回。

R7用実機配置は C:\llama-build\automation\f1r7-manual。以下の <CELL> と <SHA> は個別承認で案内された値を使用する。

1. 管理者PowerShellで転送／更新監視を開始する。出力のジョブと対象更新プロセスが0であることを確認する。

   ```powershell
   & "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy RemoteSigned -File C:\llama-build\automation\f1r7-manual\Watch-Transfers.ps1 -Cell <CELL> -ApprovalSha256 <SHA>
   ```
2. 通常権限の窓でイベント監視を開始し、WATCH出力を確認する。

   ```powershell
   & "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy RemoteSigned -File C:\llama-build\automation\f1r7-manual\Model-Cell.ps1 -Action Watch -Cell <CELL> -ApprovalSha256 <SHA>
   ```
3. 別の通常権限の窓で単発起動する。

   ```powershell
   & "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy RemoteSigned -File C:\llama-build\automation\f1r7-manual\Model-Cell.ps1 -Action Run -Cell <CELL> -ApprovalSha256 <SHA>
   ```
4. RAM/commitが16 GiBへ接近／急落、監視喪失、STOP、画面やGPU異常では手動停止。③を `-Action Stop` に替えると同じrunにSTOPが保持される。出力と停止を確認する。R6の所有Job停止も継続して動作する。
5. 終了後に転送／更新の最終サンプル、Matrix・CLI結果、標準RAM/ADLX、P-MODE、WDDM、残留、pre/launch/postおよびWatchの原判定とR7処置を照合する。未確認、停止、HOLDではONへ進まない。

管理者サンプルは5秒周期、15秒を超えたら失効。短い転送をサンプル間に見逃す可能性は残る。転送ジョブ一覧の取得失敗や更新プロセスの観測はSTOPに連携する。標準Monitor・所有Job・イベント取得と独立で、サービス状態変更やACL・実行ポリシー変更は伴わない。

監査は C:\llama-build\automation\f1r7-manual\<RUNID>、Matrix・子生ログは C:\llama-build\_logs\codex\hip-5c-2c-c4-r3-model。比較は、両セルの監査・回復後に `inspect-model.py compare <OFF子ログdir> <ON子ログdir>`。
