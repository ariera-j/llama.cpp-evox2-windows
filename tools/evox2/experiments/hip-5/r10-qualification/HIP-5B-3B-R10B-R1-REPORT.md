# HIP-5B-3B-R10B-R1 限定修正・適格化

**HOLD。HIP-5C開始不可。** PDH単独読取り、GPU hostの初期化とEOF解放、無害な子の期限停止、計画量によるメモリ閾値の境界確認はPASS。承認されたP-MODE直接取得は通常権限に対するアクセス拒否でHOLD。単発GPU probe、反復probe、固定PP-A0は各0回。

## 固定入力と現boot

GitHub main `3f935bb03cc61185d324e652bee805c72b84543c`、tree `2ff591759a3b48270097efaad5462db2c832f97c` 一致。共有R10B ZIPは92,050 B・0640・SHA-256 `3cd57850cb00307619431c89ef84cc3240e200aa51649754e78906ae0b9ca066`。R10A-R2 ZIPはSHA-256 `e46f1558c7bab6a3cf7b0a9f2ee1cd1f87b18d2691aae6bb8b88c703b49c2af7`。両ZIPを作業領域に複写して展開前に外側ハッシュを照合し、CRCおよび内部36件・308件を確認した。修正の基準はR10Bのcandidate-source。既存のR2 CPU試験とR10Bのruntime 261件照合を再利用した。

読取り終了後のbootは72183。System 72387・Application 47442からの新規イベントは両方0件。空きRAM 24,226,340,864 B、commit余裕126,857,236,480 Bで各16 GiB以上。既存preflightの確認対象では競合プロセス、named event、ロック、更新待ちキーは各0件。wuauservはStopped。操作者によるP-MODE・更新の起動直前確認は、P-MODEゲートHOLDにより起動手順に入らず未取得。EXEは147,456 B、SHA-256 `7e8c7edd01d5311a84f617703a23bd56dcd2d6ef0a734baab6e897d25fc86758` と終了後も一致。 [状態](evidence/post-read-preflight.json) · [イベント](evidence/final-event-tail.jsonl)

## P-MODE直接取得　HOLD

正式ルールが認める読取りはACPI-WMI Method ID 2。コードでは入力なしの `WmiExecuteMethodW` と結果読み取り、ハンドル解放を行う。標準関数の既定経路は直接取得に失敗した場合に既設の `\Evox2\PModeProbe` を起動し、更新された結果を最大5秒待つ。ここでの5秒はタスク結果の待機時間。直接呼出しの期限は子を監督する側で3,000 msに固定した。今回の明示承認は通常権限での `Get-Evox2PModeMetadata -DirectOnly` 1回と、その成功を条件に別途承認した限定GPU試験の各観測で1回。 [正式規則](https://github.com/ariera-j/llama.cpp-evox2-windows/blob/3f935bb03cc61185d324e652bee805c72b84543c/docs/evox2/automation/PMODE-PROBE.md)

実行1回。通常権限の `WmiOpenBlock` がWin32 error 5を返し、Method 2本体に到達せず、Mode=Unknown。呼出し172 ms、監督下全体461 ms。子プロセスexit 0は失敗状態のJSONを返せたことを示し、診断全体はexit 23。PID 12860・生成FILETIME・親PIDを所有handleから記録し、signal、handle閉鎖、PID不在を確認した。自動タスク起動は0回。保存済み21:20 JSTのPerformanceは履歴として参照し、新しい観測には採用していない。

現候補は、承認済み設定と最初の新鮮なGPU hostサンプルが揃うまでprobeを開始せず、以降も各GPUサンプルにDirectOnlyの成功・Performanceを要求する。既存設計の各観測要件を満たす運用者手動確認の代替経路は確立していない。運用者の開始・終了確認だけでこの要件を満たした扱いはしない。 [実機結果](evidence/pmode.json) · [候補差分](R10B-to-R1.patch)

## PDH単独読取り　PASS

固定mainに同じGPU Dedicated／Sharedカウンターの再利用可能なnative PDH query実装は見つからなかった。GPU hostに同居する小さなC#読取りクラスで2つのワイルドカードカウンターを同じqueryに登録し、queryを再利用する。固定16 KiBバッファと各64件上限、counter type、CStatus、UTF-16終端、重複instance、負値を検査し、終了時にqueryとバッファを解放する。connectorは対象LUIDとphys_0の一意性を維持する。UTC/QPCの取得前後のbracketで時刻を確認する。

初回のPDH診断は複数のphys_0で対象LUIDを絞れず停止した。R6既設のDXGI列挙スクリプトをSHA照合して単発実行し、D3D12/HIP初期化を伴わないアダプター列挙でRadeon 8060SのLUID `luid_0x00000000_0x0000d853` を確定した。次の診断でnative PDHの時刻がローカル時刻相当のFILETIMEとして返ることを原ログで確認した。OSのタイムゾーンでUTCへ変換し、曖昧時刻・不正時刻は拒否する。既存のbracketと許容差で再確認し、採時フィールドの変更による合成幅の短縮は行っていない。

| 経路 | 実測 |
|---|---:|
| R7のGet-Counter（履歴）／GPU host全体（履歴） | 1,120 ms／2,335 ms |
| 現boot Get-Counter既定／明示 `-SampleInterval 2` | 1,153.172 ms／1,995.419 ms |
| native Add-Type／query open | 139.077 ms／2.014 ms |
| native初回／定常3回 | 3.442 ms／0.117、0.185、0.265 ms |

比較はいずれも同じLUID/phys_0。旧経路2回とnative4回はDedicated 399,491,072 B、Shared 55,787,520 B、CStatus 0で一致した。nativeの型0x00010100は単発で値を求められる64-bit raw count。Get-Counterの待ちが間隔指定に追随することを確認できたため、既定間隔が旧経路の遅延を説明する。R7の内部処理の分解は未計測。現在のreadiness試験ではAdd-Type 99 ms、query open 106 ms、EOF後exit 0、所有handle解放、PID不在。PDH比較子のPrivate/Working Set最大77,021,184/96,108,544 B、host初期化子75,112,448/93,581,312 B。 [比較ログ](evidence/final-pdh.json) · [ホスト初期化とEOF](evidence/host-ready.json) · [Get-Counterの間隔](https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.diagnostics/get-counter?view=powershell-5.1#-sampleinterval) · [PDHの収集](https://learn.microsoft.com/en-us/windows/win32/perfctrs/collecting-performance-data)

GPU合成幅1,000 ms以下、観測鮮度4,500 ms未満は候補で維持。P-MODE・boot・GPU probeを含む完成フレームは未取得。DXGI列挙とR10BのSetupAPIまでは同boot。WDDM/HIPとの同一性、gfx1151、DXGI実予算とHIP free、GPU停止後の30秒内3点回復は未確認。

## 所有handle・停止　限定試験PASS

connectorのGPU probe候補に、Popen直後の元handleでのPID・生成FILETIME・親PID取得、probe自身のPID／FILETIME照合、元handleのexit signal・exit code検証、明示閉鎖、再OpenProcessによる個体判定を追加した。再OpenProcessは不存在、異なる生成FILETIMEの再利用、同一FILETIMEのsignal済み終了オブジェクト、同一生存を区別し、不明はHOLD。診断でDXGI列挙子を閉鎖直後に再度開けた際、同一FILETIMEかつsignal済みの終了オブジェクトを実際に確認した。別の無害なsleep子は1,000 msの期限で元handleから強制停止し、1,015 msでexit 1、signal確認、handle解放、PID不在まで成立した。

初期の診断では異常終了時の複合判定が理由を隠した。signal、PID／FILETIME、exit codeの照合を個別化し、起動時に取得した親PIDを記録に残す形へ修正した。修正後の診断では時刻拒否による正常な異常終了（exit 1）、期限停止（exit 1）、成功終了（exit 0）をそれぞれ確認した。GPU probeの3,000 ms応答期限を維持し、異常時はconnectorから元handleで停止する候補。PP worker用の既存独立複製handle経路は維持した。GPU probeでの停止と回復、監督消失・同時応答不能時のGPU子停止は未実証。 [DXGI終了](evidence/r2-dxgi.json) · [期限停止](evidence/r3-deadline.json) · [異常時の解放](evidence/r3-pdh.json)

## CPU閾値とPP-A0

管理PowerShell、Python監督、connector、observerの元のメモリ上限を維持。CPU検証用のworker増分64 MiB、system commit増分512 MiBはCPU経路に残した。実GPU workerのPrivate Bytes／Working Setは各707,146,056 Bの絶対上限、system commit増分は707,146,056 Bを超えた最初の有効観測で停止する候補。WindowsがUMA割当をhost側へ課金し得るため、既存計画のdevice 504,684,960 B（pool、BLAS、runtime reserve込み）とhost 202,461,096 B（runtime reserve込み）の保守的な合計chargeを用いた。実測高水位の上限保証は未実証。開始時のRAM・commitと実行中の正式な床、およびDXGI budget−usageとHIP freeそれぞれをdevice要求量に照合する既存条件を維持した。

計画量境界とCPU／管理側の境界を対象にローカル試験PASS。変更したPythonの構文、PowerShell 5.1のparser 8件、BOMと予約変数の不使用を確認。今回の基準ソースの既存CPU試験・累積回帰は再実施していない。 [境界試験](evidence/targeted-local.txt) · [Windows parser](evidence/windows-parser.txt)

PP-A0は既存の `small-2-valid`、seed 1、T=2、E=32、1演算、51,200点を候補として保全した。演算・実効DLL・PP-A0終了と回復の結果は未取得。起動には観測ごとの新鮮なP-MODEを得る運用経路の確立と承認、実機ゲートの再確認、単発probeとGPU回復、PP-A0個別承認が順に必要。HIP-5Cの初回構成はR10Bの限定案を維持し、開始許可は0件。WindowsやDefenderの設定・権限、P-MODEタスク、固定EXEの変更、製品統合、GitHub pushは各0件。
