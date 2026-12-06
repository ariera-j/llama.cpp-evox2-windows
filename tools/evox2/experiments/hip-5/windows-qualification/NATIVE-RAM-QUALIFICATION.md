# B4 Native RAM 独立適格化

**PASS。** Windows 上の固定 Python 3.14.9 で、未変更の R1 `run_pp.py:ram_monitor` を独立して呼び出した。PP-A0、GPU worker、live モードの起動は0件。比較側は既存 `Evox2.Memory.psm1` の `Get-Evox2SystemMemory` を使用した。 `Monitor-Evox2RamDetail.ps1` が使用する同じ公開関数で、PS5.1 から同じ実機・同じ boot で25回取得した。 [既存 RAM 詳細](https://github.com/ariera-j/llama.cpp-evox2-windows/blob/6e0c36e2d1f9b551c07e2005adf85cdb970702c0/tools/evox2/benchmark/Monitor-Evox2RamDetail.ps1)

| 指標 | 実測 |
|---|---|
| R1 helper の有効サンプル | 25/25、監視 thread 正常終了 |
| OS page size | 4096 B。Available/CommitTotal/CommitLimit の全75値は page size で割り切れ、page 数換算を記録 |
| capture 間隔 | 256–263 ms。250 ms wait に処理・スケジューリングが加わる |
| capture から Python 側受信 | 最大1 ms |
| Python monotonic / 同プロセスの Windows QPC | 受信時刻の比較は最大0 ms（ms丸め） |
| 既存 reader 呼び出し時間 | 最大23 ms、R1 capture と最近傍 reader の観測区間との距離は最大81 ms |
| R1 と既存 reader の最大値差 | Available 9,875,456 B、CommitTotal 8,970,240 B、CommitLimit 0 B |
| 資源条件 | 全サンプルで Available と commit 余裕が各16 GiB以上 |

取得時刻が異なるため Available/CommitTotal の完全一致は判定条件としなかった。R1 の API 呼出し単体時間はフレームに記録されないため未分離。capture→受信時間と既存 reader 側の呼出し時間は個別に示した。page 数は R1 の byte 値を OS page size で割って記録した。既存 reader は GetPerformanceInfo の page count と PageSize から算出する。 [RAM 比較ペア](results/b4-comparison.json) · [公開版の再解析入力](results/ram-replay.txt) · [R1 原記録（原版）](../SOURCE-MANIFEST.tsv) · [既存 reader 原記録（原版）](../SOURCE-MANIFEST.tsv)

1秒 freshness の範囲に25件とも収まった。実際の読み取り失敗やRAM枯渇は誘発していない。取得失敗は API が0を返す ThinkPad モックで `monitor_stop` と latch を確認し、stale と監視消失は Windows 上の合成 Gate 試験で確認した。qualify のRAM/GPU値は合成。R1 の native 読み取りはこのB4で独立適格化したが、Windows の GPU/live 接続は未検証。 [失敗モック](results/native-ram-failure.mock.log) · [Windows 合成試験（原版）](../SOURCE-MANIFEST.tsv)
