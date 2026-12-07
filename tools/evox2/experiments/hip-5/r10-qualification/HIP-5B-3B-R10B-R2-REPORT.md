# HIP-5B-3B-R10B-R2 実機適格化

**総合判定HOLD。HIP-5C開始不可。** 既設PModeProbeタスクの取得、boot・P-MODE・native PDHを含むGPU host単独診断、単発GPU probeと回復はPASS。PP-A0の監督が必要とする連続観測のB3-2はHOLD。PP-A0実行0回。

## 固定入力と承認

GitHub main `3f935bb03cc61185d324e652bee805c72b84543c`、Tree `2ff591759a3b48270097efaad5462db2c832f97c` を照合。R10B-R1 ZIPは139,476 B、0640、SHA-256 `fcaae7238e7974f6c82a427b1d84c09d37c346e79645ea57175b44665113328d`。作業領域へ複写し外側SHA-256、ZIP CRC、内部119件を照合した。修正基準はそのcandidate-source。R9固定EXEは実機で147,456 B、SHA-256 `7e8c7edd01d5311a84f617703a23bd56dcd2d6ef0a734baab6e897d25fc86758` と一致。

既設タスクの単独取得と限定反復は依頼本文で許可。運用者が実機画面でPerformanceとWindows Updateインストール・再起動待ちなしを確認し、GPU単発とB3-2（最大3回）の起動を個別承認した。初回B3-2の停止後、Ready待ち修正とGPUなし3点の通過を条件に、B3-2の新規runを1回だけ承認された。承認された試行の範囲内で実施した。

## 既設PModeProbeタスク　PASS

Task Scheduler COMで `\Evox2\PModeProbe`、Action、保護済みReaderと隣接Common、ai／Interactive／Highest、トリガー0、IgnoreNew、evox2-runnerの読み取り・実行ACE `0x1200a9`、Ready・稼働インスタンス0を照合。Actionの固定引数は保護済みReaderと `C:\ProgramData\Evox2\PMode\state.json` に一致した。実機Readerは現在のmainより前の保護済み版であり、実ファイルのハッシュを取得し、ReaderのDirectOnlyとCommonのMethod ID 2の読取りを照合した。初回auditで想定した現行libの補助モジュールは保護コピーにはなく、保護版Commonがその依存を持たないことを確認した。

通常の `Get-Evox2PModeMetadata` を再利用し、作業領域のコピーでQPC採時、起動直前のReady／0インスタンス／IgnoreNew照合を追加。標準のファイル更新・CapturedAt・Method 2の検証を維持した。単発成功時にだけ定常取得を2回、直列、1.1秒以上の間隔で確認。1要求につきmodule待ち5秒、所有handleで監督するcaller上限7.5秒、終了状態の追加待ち600 msに固定した。

| 試行 | 直接取得終了まで | 直接失敗からタスク要求 | タスク要求から新規結果受理 | 全体 |
|---|---:|---:|---:|---:|
| 単発 | 119.364 ms | 17.151 ms | 575.439 ms | 715.693 ms |
| 定常1 | 2.472 ms | 3.398 ms | 438.045 ms | 444.086 ms |
| 定常2 | 0.643 ms | 2.877 ms | 445.048 ms | 448.661 ms |

3回とも直接WMIのOpenはerror 5。タスク経由は `ProbeSucceeded=True`、`Transport=ScheduledTask`、`MethodId=2`、`Elevated=True`、`Mode=Performance`、`RawValue=1`。取得時刻とstate.json更新日時が今回の要求以降であることをUTC/QPC bracketで照合。各回終了時はReady、0インスタンス、最終結果0。単独診断PowerShellのPrivate／Working Set最大94,302,208／117,137,408 B。UTC/QPC原本を収録した。 [事前照合](evidence/audit.json) · [取得3点](evidence/sample.json)

## GPU hostと単発GPU probe　PASS

GPU hostに有界なタスク経路を接続し、同じ観測内で新鮮なPerformanceを要求した。既存native PDHと監督・出力上限を維持。最初のhostサンプルはR1に同梱していたOsStartupモジュールが `-NoCim` を受け付けず、タスクやGPUを起動する前に停止した。R6で使用したKernel-General/12のStartTimeを直接読む経路に限定修正し、boot recordとFILETIMEを観測前後で照合した。再診断のhost幅は887／535／621 ms、要求からのageは892／538／622 ms。boot、LUID、phys_0のDedicated／Shared、P-MODE、UTC/QPCを照合した。

boot 72183、FILETIME 134411167505000000。DXGI LUID `luid_0x00000000_0x0000d853`、Radeon 8060S・UMA 96 GiB、WDDM物理adapter数1。SetupAPIとWDDMのPCI 197/0/0、HIP `0000:c5:00.0`、gfx1151、D3D12 node 1が一致した。固定probeと依存3 DLL、WDDM補助EXEを既存ピンに再照合し、probe報告の実効モジュールと検証済みのパス集合を照合した。

単発のGPU合成幅572 ms、受理時age 578 ms。DXGI LOCAL予算119,080,601,600 B、probe内使用158,273,536 B、HIP free 115,659,599,872 B。両予算指標とも最小fixtureのdevice計画504,684,960 Bを満たした。PID 632、生成FILETIME 134411254330913372、親2420。元handleのsignalとexit 0、handle閉鎖を確認。直後に同一FILETIMEで開けたオブジェクトはsignal済みで、事後監査で残留なし。GPU hostもexit 0、handle解放、残留なし。強制停止0。GPU host Private／Working Set最大116,408,320／140,509,184 B。既存のコールド起動制限および定常増分の停止ラッチは発火していない。

終了から3,116／6,217／9,332 msで回復3点成立。Dedicated／Sharedは各405,712,896／66,650,112 Bで3点一致し、基準+128 MiB以内。各点の空きRAM 24.02 GB以上、commit余裕126.67 GB以上。probe後のイベント差分0件。 [GPU host](evidence/host2-task.json) · [単発原本](evidence/single-probe.json) · [事後状態](evidence/post-probe-preflight.json)

## B3-2限定反復　HOLD

1. 初回の1点目は合成幅592 ms、age 598 ms。2回目のGPU probeは実際に起動し、exit 0と所有handle解放を確認。P-MODEの新規結果もPerformance・鮮度検証成功だったが、スケジューラ側が0インスタンス／Runningを返した瞬間にhostが停止した。3回目を起動せずHOLD。GPU hostとpresenceを解放し、残留・新規イベントは0件。回復3点はこの反復では未成立。 [反復結果](evidence/repeat-probe.json) · [停止理由](evidence/d53r10br2-621b/candidate-source/repeat-probe/gpu-host.stderr)
2. 0インスタンスだけで終了待ちを抜けていた条件を修正し、Readyと0インスタンスの両方を最大600 ms待つ。GPUなし再診断はage 871／541／557 msで3点成立した。終了待ち時間もhostの観測幅に含めた。 [修正後のGPUなし診断](evidence/readywait-host.json)
3. 再承認された反復は、初期のGPU hostフレームが `unsolicited or delayed response` で拒否され、GPU起動0回で停止した。生フレームのcapture〜endは995 ms。うちP-MODE取得720.789 ms、タスクReady確認18.719 ms、PDH区間3 ms。1,000 msの要求・受信条件または既存の配送age条件に安定して収まる証跡がなく、実効の応答拒否をHOLDとした。拒否の個別分岐を特定する発行／受信QPCの組は未保存。上限を緩めず、再試行は行わなかった。 [再試験](evidence/repeat2-probe.json) · [GPU host生フレーム](evidence/repeat2-child/repeat-probe/gpu-host.stdout)

全体のGPU probe起動は3回（単発1、初回反復2、再試験0）。最終PModeProbeはReady、インスタンス0、最終結果0、state一時ファイル0。確認対象のGPU probe・PP-A0・PowerShell・Python残留は0。最後にSystem 72389／Application 47443。直前のSystem 72388/72389はIsolatedUserModeのSecure Trustlet起動成功（レベル4、STATUS_SUCCESS）で、運用者が2件だけ情報イベントとして個別処置を承認した。閉鎖時Application 47443は既存規則に一致するSecurity-SPP 16394でallowed_info。未処置重大イベントなし。 [最終タスク状態](evidence/final-task-state.json) · [閉鎖イベント](evidence/final-event-messages.json)

## PP-A0・HIP-5Cと残作業

PP-A0の `small-2-valid`（seed 1、T=2、E=32、1演算、device 504,684,960 B／host 202,461,096 B、51,200点）は未起動。実効DLL、数値、終了コード、演算後回復は未取得。R10B-R1のCPU/GPU閾値分離、charge 707,146,056 BとR10A-R2の無害CPU停止・回復をそのまま再利用。変更はP-MODE診断・GPU host・単発／反復の限定診断。PP-A0用connectorへの配線は、B3-2の必要条件が揃わず未適用。設定を通過するためのcapsuleや実行承認は作成していない。

最小の残作業は、同一QPC上でhostの要求発行・受信とboot前後、P-MODE待ちを記録し、既存の1,000 ms合成幅と4,500 ms未満の鮮度を連続して満たす経路を確立すること。通常権限で既知の直接エラーを毎回待つコストを除けるか、正式タスクの検証を保ったまま限定して確認する余地がある。標準ベンチのP-MODEは開始・終了時確認で、PP-A0監督は各GPU観測に新鮮なPerformanceを結び付ける追加設計。後者の頻度・期限を変更する場合は個別判断が必要。B3-2成立後にPP-A0を別途承認する。HIP-5C、EXE再ビルド・再配置、タスクや保護ファイルやWindows設定・権限の変更、製品統合、GitHub pushは各0件。 [正式P-MODE運用](https://github.com/ariera-j/llama.cpp-evox2-windows/blob/3f935bb03cc61185d324e652bee805c72b84543c/docs/evox2/automation/PMODE-PROBE.md) · [PP-A0実機計画](https://github.com/ariera-j/llama.cpp-evox2-windows/blob/3f935bb03cc61185d324e652bee805c72b84543c/tools/evox2/experiments/hip-5/live-adapter/HIP-5B-3B-WINDOWS-PLAN.md)
