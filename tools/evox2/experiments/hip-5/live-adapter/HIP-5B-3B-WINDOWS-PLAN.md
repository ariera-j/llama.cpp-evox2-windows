# HIP-5B-3B Windows 適格化計画

本書の実機試験は未実行。各手順を実機担当者の承認範囲に固定し、run ID と絶対 stage を新規作成する。過去の HOLD lock、実験、常用環境は保全する。

| 手順 | 作業と判定 |
|---|---|
| B1 stage・環境 | 元 ZIP と内側 SHA256SUMS、指定3 SHA、R1と監査修正済み I/O、PowerShell 5.1・64 bit Python・SDK/VC・boot・Driver・gfx1151・UMA条件・P-MODE・OS RAM/commit・競合・両チャネル cursor を確認。PowerShell parser を `System.Management.Automation.Language.Parser.ParseFile` で検査。固定 P-MODE Method 2 と既存保護タスクの読取りのみ |
| B2 常駐 presence | `Observe-PpPresence.ps1` を1回 `-File` 起動。stdin に `{"id":1,"op":"configure","events":[]}`、続けて連番の `sample` を1件ずつ送る。同一 QPC 軸で観測前後、送信・受信、duration、age、interval の min/p50/p95/max と欠測を保存。250 ms予定間隔と1秒 freshness を別々に判定。短命 CPU fixture・承認済み名の同名別 PID・試験 named event の有無・アクセス不能・timeout・EOFを分けて確認し、owned handle の exit と非残留を確認 |
| B3 GPU read-only と binding | R4-R4 `GPU-REQUALIFICATION.md` の現boot経路で DXGI LUID、WDDM address/physical count、SetupAPI BDF、HIP BDF、PDH phys_0、D3D12 node 1を介して同一adapterを確定。probe EXE と3依存DLLの pin・実効パスを照合し、まず Phase 1 を単発。boot、P-MODE、イベント、RAM・commit・WDDM の前後を保存。反復読取りは別の明示承認後に無workerで回数と時間を固定し、合成集約の1,000 msとfreshness、観測コスト、probe解放を実測。原本と突合した boot qualification を作る |
| B4 観測接続・無害な子 | 既存 R1 `qualify_driver.py` で固定CPU子の正常・EOFを再現し、独立B4 native RAM reader を同じbootで再適格化。次に専用の隔離テストハーネスで常駐 presence・イベントを固定CPU子と並行接続。B3で許可された場合だけ GPU read-only source を追加し、実 frame・子所有権・lease・故障停止・postflight tailを照合。Windows の `qualify` は native RAM thread 非起動なので、B4 harnessで同じ `ram_monitor` を独立起動する場合はテストモードに限定して実測と証跡を明記する。B4の結果だけで実workerのmodule証跡や production live を適格化しない |
| B5 runtime・ABI | 通常h3n DLL 11・data 250のサイズ/ハッシュ、固定ヘッダ3・import lib 2、CRT・PP-A0要求API、import/export と遅延 import、検索経路、固定argvを `WINDOWS-HANDOFF.md` と `r1/pp-a0/h3n-expected-runtime.tsv` に照合。実効module必須閉包を確定。GPUを呼ばない無害な独立fixtureでmodule census、同名別PIDと短命時の欠測を別々に試験。workerのDLL censusが短命のため成立しない場合は設計書の変更案をレビューに戻す |
| B6 独立 EXE | Windows-HANDOFF の `-###` → argv・SDK・リンクpin確認 → 承認済み独立EXEコンパイル → PE/x64・imports/dependents、サイズ/SHA。アーティファクトとログを新規stageで保全。承認済みcapsuleが揃えば R1 `check` で検査。ビルド完了はGPU検証の許可と独立 |

### GPU 読取り承認前の非GPU確認

1. 承認済みの新規隔離rootへこのZIPを配置し、ハッシュとpatchを照合する。Python 3.14で `python -B -m unittest discover -v -s tests` を実行する。故障注入は合成RAM、模擬同期点、無害なCPU子のみ。 `python -B r1/qualify_driver.py <未使用の絶対出力先>` は正常終了、EOF HOLD、PID解放を再確認する。R1の `recover` は読取り操作。
2. 競合試験では同一rootに別IDを試し、接続lockがobserver起動前にあり、R1終了後も最後のobserverを回収するまでは新規起動が拒否されることを確認する。正常時は `outcome.json` 保存後のlock解除、異常時は両lockの状態と `lock-release-hold.json` の有無を記録する。既存HOLDを自動解除しない。
3. B4の独立RAM監視と併せ、隔離された非GPU検証経路で `finish_deferred`、`native_ram_closed`、`recovery_closed`、rawのsequence・captureを照合する。開始・終了寿命、native RAMの実周期、最後のpresenceの順序、100 ms同期上限を別々に記録する。Linux側のテストにおけるAPI結果や競合順序はモックであり、WindowsでのGetPerformanceInfo競合実測はこの工程に残る。タイムアウト、欠番、cleanup不明はHOLD。
4. B2の常駐presence周期、B3のGPU probe負荷・現boot binding、B5の実効DLLとB6のbuild/ABIは適格化前。GPU probeの1.4秒反復、1,000 ms集約幅は設計値としてWindowsで確認する。

### GPU API の範囲と停止

B3で許可する候補は既存 read-only probe に含まれる DXGI Factory/LUID/LOCAL QueryVideoMemoryInfo、D3D12CreateDevice/GetNodeCount、HIP runtime/device/BDF/hipMemGetInfo および別の WDDM/SetupAPI/PDH 読取り。D3D12 device と HIP の初期化・context作成や内部メモリ確保は起こり得る。明示 GPU buffer 割当・GPU演算・限定割当probe・推論・モデルロード・backend-opはB3/B4の範囲外。probeを繰り返す前に実測し、許可がなければ既存EXEを単発読取りの範囲に限定する。

boot変化、P-MODE不一致、複数adapterや照合不能、読み取り拒否、ソース時刻・monitor欠落、GPU側異常、予期しないDLL、終了未確認、新規重大/未分類イベント、4 GiB安全床、開始前のRAM/commit不足は中断してHOLD。観測オーバーヘッドが観測条件を壊す場合も同様に止める。原ログ、終了と残留の証跡を保全し手動レビューへ戻す。自動再接続や再実行は行わない。

### HIP-5B-3C で別承認する最初の数値候補

`verify small-valid 2 32 2048 0 1 0 0 0 2147483648 2147483648`

T=2、E=32、1 op、全51,200出力点。静的ビルドからの移行条件は現在のboot、live観測、実効module evidence、回復・停止条件の事前レビュー。3A・3Bの手順にはこのコマンドの実行を含めない。

[PP-A0 Windows handoff](https://github.com/ariera-j/llama.cpp-evox2-windows/blob/3a49cad66f5e74b0e0199a852da879e1cff8504e/tools/evox2/experiments/hip-5/pp-a0-offline/WINDOWS-HANDOFF.md) · [現boot GPU 再適格化](https://github.com/ariera-j/llama.cpp-evox2-windows/blob/3a49cad66f5e74b0e0199a852da879e1cff8504e/tools/evox2/experiments/hip-i3/audit/r4-r4/GPU-REQUALIFICATION.md)
