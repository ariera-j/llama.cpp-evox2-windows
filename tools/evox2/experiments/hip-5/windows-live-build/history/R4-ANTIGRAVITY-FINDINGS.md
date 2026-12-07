# Antigravity 独立調査

共有 REPORT.md を参照した。採用事項は HIP-2E-3A の1行 base64 と改行時点での受領、受信前 BOOT、本文サイズ・SHA・parser、前回残留の確認、直列実行と部分ログ保全。高精度時計を維持する。

EOF 待ちは有力仮説のまま。R3 の入力元は通常ファイル、stdout/stderr は直接ファイルへ出力していた。ローカル供給パイプの close 漏れや Python TimeoutExpired の出力取り落としは今回の経路に該当しない。リモートへの EOF 到達、認証後のセッション、PowerShell 起動・AMSI、リモート出力配信は未確定。

PowerShell ScriptBlock を Timer callback に使う案は採用しなかった。候補はマネージド C# callback で期限を設定する。PowerShell 起動・初回 Add-Type 前の期限と、watchdog 発火時のリモート孫プロセス解放は未確認。外側 timeout はリモート終了の証明に使用しない。 [共有原本](/srv/evox2-handover/REPORT.md)
