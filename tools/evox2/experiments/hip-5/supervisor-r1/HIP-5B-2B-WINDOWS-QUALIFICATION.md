# HIP-5B-2B Windows 適格化手順（未実行）

別承認を得た場合に実施する。対象は非 GPU の無害な子プロセスと読取り監視の適格化。PP-A0 GPU worker、HIP runtime の演算、GPU alloc、モデル実行、OOM の誘発、サービス・設定の変更はこの手順に含めない。

1. 新規 stage と検証ログを用意し、ZIP、SHA256SUMS、固定ソース、Python 実体と各スクリプトを照合。PowerShell 5.1 で `Read-PpEventDelta.ps1` を構文解析し、UTF-8 単一 BOM・予約変数を検査。連携ラッパーに Start-Process を使う場合は .Handle を起動直後に保持し ExitCode を照合する。
2. Windows 上の同じ Python で `python -B qualify_driver.py <未使用のローカル出力ルート>` を実行する。固定無害 worker の正常終了・stdout/stderr、Creation FILETIME/親 PID、切断相当の pipe EOF、所有された子だけの停止と PID 解放、HOLD lock を確認。次の試験には新しい出力ルートを用意する。
3. 無害 worker と合成データで 4 GiB 丁度/未満、stale、監視消失、期限、同名別 PID、PPID 不一致、短命、named event 残留、回復不能を再検証。Windows の最初の捕捉から latch、要求、元の handle signaled、残留ゼロの時刻を保存する。想定外の exit/欠測/未確認があれば HOLD の記録を維持する。物理 RAM を圧迫する負荷は不要。
4. `GetPerformanceInfo` の読み取りだけを既存 RAM 詳細の同時刻証跡と突合し、250 ms の実サンプル間隔、欠測時の1秒判定、QPC capture、page-size と単位を確認する。DXGI/HIP free はこの工程の無害試験では合成値を用いる。qualified live provider の LUID/BDF、budget/hip_free、module capture を PP に接続する試験は別の承認に残す。
5. System/Application の現カーソルを読み、無害な範囲で `Read-PpEventDelta.ps1 -SystemBefore <id> -ApplicationBefore <id>` の空差分または有限の既存差分を監査する。意図的なロール、イベント注入、更新起動は合成 replay で試験。EN/JA、raw XML の保存、QPC と Python capture clock の関係、provider 固有の metadata 欠落と HOLD を記録する。
6. 現 boot/P-MODE の読取確認、回復観測、監督/子の残留と named event 状態、pin・argv チェック、ログ再取得を確認。新規 run 数と試験条件を明示する。非 GPU 適格化の完了後も PP-A0 実機ビルドや GPU 実行は別承認に残す。

[監督契約](SUPERVISOR-DESIGN.md) · [未適格項目](BACKLOG-DELTA.md)

`Read-PpPresence.ps1` は無害な資格試験の対象名と監督側の名前付き event を指定して、live event の残留と存在確認不能を区別できることを検証する。実際の hold 解除や競合プロセスの終了は試験に含めない。

## R1 の回復故障注入

無害な worker の解放後、合成値で3連続回復を作ってから、250 ms 後の RAM 3 GiB／4 GiB ちょうど／16 GiB 未満、commit 余裕不足、GPU Dedicated/Shared の増加、競合 PID、named event 残留を順に再現する。finish 拒否または HOLD、解放済み worker の非再停止、最初の停止理由の保全を確認する。異常後の presence 未到着、古いままの presence、presence/イベントの欠測、途中の streak reset、新しい3連続による回復、安全ラッチ後に正常値を投入しても HOLD が続くことも確認する。正常回復と Defender 相関済み性能外乱の対照を保つ。 `recovery_closed` が worker audit より前に保存され、後着フレームで変更されないことを照合する。 [R1 故障注入](results/recovery-r1.csv)

qualify_driver.py は合成 RAM/GPU 観測を使う。Windows native RAM は独立した非 GPU 試験で GetPerformanceInfo の実観測、単位、鮮度、取得不能時の扱いを確認する。GPU 観測プロデューサーおよび実効 DLL 観測との接続は別承認に残す。
