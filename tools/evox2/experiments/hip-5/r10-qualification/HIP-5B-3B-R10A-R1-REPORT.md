# HIP-5B-3B-R10A-R1 結果

**HOLD。R10B開始不可。** Application 47376の個別処置と、従来上限に達していたSystem/Applicationの取得を完了した。別のAppTermFailureEventは原発生時刻と対象が未確認。実機CPU試験の起動ゲートは通過していない。限定修正は別領域の候補差分に保存し、ローカル回帰とWindows PowerShellパーサーで確認した。

## 入力

- GitHub main 3f935bb03cc61185d324e652bee805c72b84543c、Tree 2ff591759a3b48270097efaad5462db2c832f97c 一致。R10A ZIPは136,153 B、SHA-256と内部108件・CRCを照合。
- R9 EXEは147,456 B、SHA-256 7e8c7edd01d5311a84f617703a23bd56dcd2d6ef0a734baab6e897d25fc86758 一致。同じboot（System 72183、20:32:30 JST）。GPU/UMA/P-MODEと旧run-rootのpreflightはR10Aの同boot証跡を参照。CPU run開始直前の機器・残留・lock再照合は保留。
- R8のABI正規表現は優先候補で原因未確定。旧R8ビルド、stdin EOF待ちの旧bootstrap、外側SSH期限だけの停止、名前による一括kill、CIM/WMIによるプロセス/GPU調査は対象外。

## イベント監査と運用者処置

System 72160–72385（226件）、Application 47209–47399（191件）。R9の監査済み末尾の次から今回の固定末尾まで、全レベルのXMLを最大8件・53バッチで取得した。各バッチのID・件数・時間・XMLサイズを検査し、保存後にチャネル別連続性とXML内RecordIDを照合。欠番・重複なし。

| 分類 | 結果 |
|---|---|
| 現bootのRADAR | 47376、20:47:45.123 JST、WER 1001、P1 TiWorker.exe。対象PID不明。運用者がWindows Update画面の確認後、この1件のみ過去警告として処置を承認。boot、ReportId、XML SHA-256と応答を保存 |
| LiveKernelEvent / BlueScreen | 114件、38 ReportId。各原XMLのダンプ添付名の日付が現boot以前で、同じReportIdが各3回報告された。現bootの日付を持つダンプなし |
| AppTermFailureEvent | 47220・47274・47314は同一ReportId 6261dfe5-2eff-488d-9c53-fd1358f38323、同一添付。起動直後の再報告群に並ぶが、添付名に日付がなく対象と原発生時刻の証跡がない。原XMLのStorePathにあるReport.werの限定読取りはアクセス拒否。別件の未処置イベントとして保全 |
| その他 | Edge更新のcrashpad_log 2件はOnLogonLaunchの0x80070002。Systemには起動時のFirewall・BitLocker・サービス等の記録。固定範囲に新規Displayリセット、Resource Exhaustion、WHEA、BugCheckの該当Systemイベントなし。新規PowerShell RADARなし |

[原XML](evidence/Audit.jsonl) · [照合](evidence/audit-summary.json) · [個別処置](evidence/operator-disposition.json) · [WER限定照会](evidence/wer-appterm-metadata.json)

## 更新処理と実機メモリ

- 21:35 JST、約4秒・5サンプル。空きRAM 22.245–22.253 GiB、commit 9.513–9.517 GiB、余裕最小118.13 GiB、CPU 0.29–1.24%。サンプル内で顕著な消費増加なし。TiWorker、TrustedInstallerのプロセスは列挙範囲で不在。MoUsoCoreWorker PID 5032はPrivate約11.1 MiB、Working Set約41.1 MiBで一定。通常権限で個別のCPU時間と生成時刻を取得できなかった。
- CBSとWindows Updateの確認対象キーに再起動待ち、PackagesPending、RebootInProgressを検出せず。Windows Update COMのinstaller busyとreboot照会はアクセス拒否。運用者が画面でインストール中・再起動待ちなしを確認。KB5132057の取得開始、KB2267602成功、XboxIdentityProviderのSystem 72384/72385（21:34:49 JST、44/19）を保存。TiWorker警告と更新の因果関係は未確定。
- 初回状態照会はTrustedInstallerのサービス照会で失敗し、5サンプルまで保存した。項目別の取得失敗を保持する変更後、新規領域で監査と状態照会を完了。Windows設定、サービス状態、権限、DefenderやWindows Update設定は変更していない。

[状態](evidence/State.jsonl) · [初回のエラー](evidence/first-state/State.stderr)

## 限定修正と検証

基準は固定mainの supervisor-r1 に既存 live-adapter/changes/R1-internal.patch を適用し、固定mainの live-adapter/live と組み合わせたもの。実機へは候補PowerShell 2ファイルを構文検査用途で置いた。ランチャーの実行、製品・GPUコード・固定EXEの変更は行っていない。

- PP子とobserverのstdout/stderrは別々のpipeを別スレッドで読み、各1 MiBで保存を打ち切る。残りだけを書き、超過を通知してpipeを閉じる。監視間隔内に書き続けても保存ファイルは1 MiBを超えない。終了判定ではプロセスexit、出力回収、上限超過を独立に確認。GPU hostのReadLineは、既存presenceと同じ読み込み途中の4,096文字上限へ変更。
- 起動PowerShellはPIDとCreation FILETIMEを渡し、connectorは親PIDを保持handleで照合。connector・監督Python・observer・PP子は自己または作成時handleからPrivate Bytes、Working Set、handle数を得る。250 msを目標とし、初回値から64 MiB増加、1秒の欠測/遅延、取得失敗、同一性不明を停止へ接続。既存GetPerformanceInfoのsystem commit増分512 MiBも監視する。正式なRAM/commit床は維持。初回値より前と250 ms未満のピークは観測できない場合がある。
- 異常通知とlease/EOFは既存の監督停止・回復経路へ接続。Windows候補では、監督が所有する元worker handleをconnectorに複製し、PID・Creation FILETIME・親を照合した場合に限り、通常停止に失敗したworkerへ独立経路から停止を試みる。複製前の異常、両プロセスが同時に応答しない場合の停止保証は確認できていない。Windowsでの複製、メモリ取得と停止・回復の有効性は未実証。残留・解放不能はHOLDとlock保全。
- オフラインで既存connector/lock 41件と追加limiter 4件PASS。追加確認ではobserver両stream・無害CPU子両streamの保存上限1 MiB、子の停止・解放・不在・HOLD lock保持を確認。小さい合成入力でメモリ増加判定から監督停止への接続を確認し、欠測とcommit増加判定も確認。Windows PowerShell 5.1のparser・BOM・転送SHA照合は変更2ファイルでPASS。
- Linux無害子の正常例は171 ms、exit 0。合成観測で回復3点が成立。EOF例は停止要求からexitまで32 ms。Windows実機の無害CPU子は0回。実機での子・observerメモリ推移、停止・解放、残留不在、回復窓の結果は未成立。

[差分](changes/R10A-R1.patch) · [既存回帰](evidence/offline-connect.stderr) · [追加試験](evidence/offline-limits.stderr) · [PowerShell parser](evidence/windows-parser.json) · [正常run](evidence/offline-normal/journal.jsonl) · [EOF](evidence/offline-eof/journal.jsonl)

## 再開条件と後続順序

1. AppTermFailureEventの原発生時刻・対象を既存資料または運用者が取得済みの個別証跡で確認して処置する。47376の承認はこの別件を含まない。固定末尾からの追加イベント、更新状態、RAM・commit、P-MODE、競合、lock、残留を確認する。
2. R10A-R1のWindows非GPU試験を先に行う。既存の無害CPU子、native RAM、presence、event、修正版supervisor・出力回収・停止を用い、GPU観測だけを合成に分離する。正常終了、メモリ・出力、低い合成閾値による停止、欠測またはlease、元handleと独立停止、残留不在、30秒窓内・2.5秒以上間隔の回復3点を確認。開始前に250 ms、CPU子wall上限15秒、各stream 1 MiB、Private/WS増加64 MiB、commit増分512 MiB、欠測1秒を初期設定として固定し、既存の正式な床・期限を維持する。
3. R10Bでは現bootのLUID/BDF binding、GPU budget/usage、HIP free、鮮度、GPU回復を先に確認し、別段階で固定EXEと実効DLLを適格化する。各段階で欠測、上限逸脱、新規重大イベント、同一性・解放・回復の未確認があれば停止。HIP-5Cは別工程。

再利用したPASSはR10A静的調査と同boot preflight、R9ビルド/PE、R5 SCP＋-File、R6の有界presenceと旧boot回復、2Bの無害子・EOF停止、3A-R1オフライン回帰。R8再現・ABI恒久修正、汎用ログ管理、一般的な子孫隔離、CIM恒久対策はBACKLOG候補。
