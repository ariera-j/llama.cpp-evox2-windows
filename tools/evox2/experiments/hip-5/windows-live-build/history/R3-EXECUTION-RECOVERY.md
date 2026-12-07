# R3 実行情報

実際の SSH argv は会話内の実行コマンドから復元した。GNU timeout 65s で SSH を起動し、リモートは Console.In.ReadToEnd を使った。stdin は診断／高精度の固定ファイルをシェルの入力リダイレクトで供給。stdout/stderr は別の通常ファイルへ直接保存した。追加のローカル供給パイプは存在せず、sshd から PowerShell に EOF が渡ったかは未記録。Python TimeoutExpired はこの経路にない。

| run | ローカル stdin mtime UTC | exit 記録 mtime UTC | stdout | stderr | exit |
|---|---|---|---:|---:|---:|
| 診断 | 11:04:29.942058835 | 11:04:34.465247478 | 32,984 B | 222 B | 23 |
| 高精度 | 11:04:52.743959001 | 11:05:57.757560639 | 0 B | 222 B | 124 |

日付は2026-12-06。mtime は実行前後の代用値。当時の厳密な UTC 開始・終了時刻は未計時。今回取得の SSH バナーは OpenSSH_10.2p1 Ubuntu-2ubuntu3.8 / OpenSSL 3.5.5。R3 当時のバナー記録はない。

診断と高精度の R3 wire 差分は GATE_CLOCK と第2本文 SHA の2行。高精度 run は第1本文の PARSED_ASCII_BODY も未受信。停滞箇所を特定する証拠は得られていない。 [復元 argv](evidence/r3-recovered-argv.json) · [送信差分](evidence/r3-on-wire.diff) · [ファイル時刻](evidence/r3-local-file-times.tsv)
