# Step 4 在席・手動・1回ずつ

Step 1〜3の数値・安全・追加DLLの承認が済むまで開始しない。旧版は既知の通常32kワークロード専用。異常入力や極小値fixtureを渡さない。計測前に運用者が更新、BITS全ユーザー、配信の最適化、転送、他負荷なしを確認。P-MODE Performance、同一boot、正常なローカルユーザー環境で行う。Task Managerを閉じ、既存の監視窓と停止手順を用意する。開始前のイベント・RAM/commit・WDDMと回復を各試行で独立確認。16 GiB床、急減、480秒、イベント・画面・ドライバ異常、転送・監視欠落、P-MODE変化で中断しログを保全。標準スクリプト単体に安全床の自動強制停止はない。監視・停止できなければHOLD。再実行は自動化しない。

C:\llama-build\automation\d5b2a で各行を別々に実施。標準 Measure-LlamaCli.ps1 を呼ぶ。試行ごとに同じ端末で子PowerShellを新規起動する。

    powershell.exe -NoProfile -File .\Invoke-PP.ps1 -Variant Old -NumericAndSafetyApproved
    powershell.exe -NoProfile -File .\Invoke-PP.ps1 -Variant Fixed -NumericAndSafetyApproved

D1 R2 ONの引数に合わせ、Qwen3.8-Flash-Next ROCmFP4 FAST v2 PLE16、入力SHA固定、実入力29557、ctx32768、batch2048、ubatch1024、seed42、MTP OFF、FA auto、KV f16、MMQ ON、dispatch記録OFF、生成上限1024。実生成長とPPを分離。条件JSON・コマンド・モデルサイズ/日時・入力SHA・runtime digest・PP eval tokensとtok/s・全ログ・メモリ最小値・温度・電力・ADLX件数・終了値を保全。D1のON 507.77/507.82 tok/sは過去参考。1組は探索のみ。判定案は同一セッションで旧新/新旧/旧新の3組、各組の新旧PP比と中央値、ばらつきを報告。中央値0.98未満、条件不一致、異常値や変動で結論不明ならHOLD。微差は別途各5回以上。2%は今回の暫定案。承認なしに連続実行しない。
