# HIP-5B-3B-R11D-2-R2E レビュー

## 変更と固定入力

GitHub main `a111fd7d32ad23ac30c894899e129a31c4744535`、tree `76b7231717e4db91ef59f39fce01cf3a322cc2ae` を確認した。R2D ZIPは392,416 B。外側SHA-256 `5e61823cd0c2f13d5e197f8ad3563e0fc236a652ca66b4023a7053cbf8c34fb7`、CRC、226件の内部ハッシュが一致した。SHA256SUMSを含めるとZIPエントリは227件。

候補ソースの変更は `candidate-source/live/connect.py` の `WindowsSources.once_result()` が処理するGPU probe境界に限定した。FILETIMEは正のuint64のJSON整数または既存仕様の十進文字列で受理し、PIDは正の整数を要求する。両方が所有handleと完全一致してから既存の正常退出・handle解放判定へ進む。共通FILETIMEパーサーとboot、presence、PP-A0内部census、resultの各契約は維持した。保存済みの実probeはPID 6328、FILETIME 134413056953322506。R2Dは同じ生JSONを `invalid Creation FILETIME` で拒否し、R2Eはそのまま受理した。1 tick差は拒否し、float経由では6 tickずれることを再現した。

後継PP-A0 162,304 B `b7f6ccbc41768f389a1b63da0bc92e1da7a051c402d373a9e1448723c9196ff5`、R9 147,456 B `7e8c7edd01d5311a84f617703a23bd56dcd2d6ef0a734baab6e897d25fc86758`、read-only probe 200,192 B `e7fe46edec68437704e3ef1bc58ed8dec17d88bb1e243045130703420574ca49` を照合した。

## 保存済み実応答の統合検証

R2Dのnative RAM 6点とreserved journal、GPU probe、GPU host、presence初回、P-MODE、eventsの生データを使用。実 `Tail`、`drive_loop`、`WindowsSources.poll`、`Child.response` のJSON・ID・応答期限・queue age検査、`once_result` の本人性・退出・解放結果検査、`adapters.gpu` の合成、`Connection.observation` を通過した。正式GPU frameをR1の実 `live()` に渡し、native RAM適用、Gate、環境検査を経て `Popen` の呼び出しを1回捕捉した。GPU合成幅は220 ms、budget 119,080,601,600 B、usage 158,273,536 B、HIP free 115,659,599,872 B、Dedicated 433,479,680 B、Shared 69,853,184 B。

模擬時計とキューで配信し、保存済みQPCを使用した。R2D停止後の応答についてはP-MODE id 4とeventsの生応答を使い、未記録の受信時刻を試験側で設定した。start時点に必要な2回目のpresenceは、競合とnamed eventが空という合成fixture。R1予約・Windows pin入出力、プロセス生成・ハンドルAPI、メトリクス取得は試験境界で置き換えた。取得済み所有handle結果をmockに使用し、GPU probeとworkerの実プロセスは0回。模擬startは5,478,042 ms。

R2D 40件、R2E 14件、終端12件PASS。異常FILETIME/PID、本人性不一致、欠測、時刻逸脱、非正常exit、解放異常、GPU binding・鮮度・合成幅、予算不足を検査した。GPU予算不足ではconnectorからstart候補が届いても、R1 Gateがworker spawnを拒否することを確認した。

正常finishでは最終回復点以降のGPU、P-MODE、eventsとそれらより新しいpresenceを要求し、`verify_finish` が未処理observer応答やprobe／eventsを拒否する。R2D異常停止時のP-MODE id 4は処理中で、終了監査は未成立。HOLDと両lock保全は成立した。異常時の監査改善は今回の候補差分の対象外とした。

## Windows追加検証

新規隔離stage `C:\llama-build\automation\d53r11d2r2e` の35ファイルを読み戻し、SHA-256を照合。WindowsでPython 14件、PowerShell 13件、C#のコンパイル5件を確認し、正式 `run_pp.py check` とconnector・boot pin照合がPASS。PModeTaskLimit 74。R2D無演算のpin 4,404 ms、RAM最大age 52 ms、最大採取間隔336 msと終了監査を再利用した。R2Eは保存済み応答で変更境界を検証したため、同じ無演算試験の追加起動は0回。

boot 73337、FILETIME 134413002185000000、LUID `luid_0x00000000_0x0000d831`、OS 26300.10248、System 73526を再確認した。事前のApplication 48292は既存Security-SPP条件の `allowed_info`。同bootのR2B B3-2、案B、無害worker・SSH切断、承認済みDLL閉包とプロセス内検索環境を再利用した。

## 正式small-2-valid

run ID `r11d2r2e-small-2-valid`、capsule SHA-256 `650a3beb1e5c99a0e8b9fa61b88243902268c9dcc01944b0cf4683d23e798c96`、config SHA-256 `cea5cc4b626c5c1bde40eb34a948b03a63c1291384f07081124d25c68a934327`。seed 1、T=2、E=32、1 op。device 504,684,960 B、host 202,461,096 B、charge 707,146,056 B、worker上限60秒。案B、internal-census-v1、外側SSH lease、terminal-confirmationを使用。

**総合HOLD（`unqualified event`）。** launcher 1回・exit 1、GPU probe 2回・両方exit 0・所有handle解放、PP-A0 worker 1回・exit 0（548 ms）。native RAM 14点と正式GPU frame 2点を保存した。admission再取得は実応答1,009 ms、R1 admitは6,295,246 ms、stop latchは6,296,524 ms。管理メモリの最大採取間隔は270 ms。外側leaseは停止まで更新され、最終seq 11、失効・revocationなし。

### 数値と実効DLL

workerの保存済み出力を、正式の `audit_worker_detailed` と `pp.audit` でオフライン再照合した。51,200 / 51,200点、mismatch 0、nonfinite 0、max abs 0.0232696533203125、max bound fraction 0.005754564664688727。GPU配置はROCm0。内部censusは56 modules、runtime DLL 11本と外部依存DLL 5本が承認済みパスと一致した。worker PID 6832・Creation FILETIME、validate／capture／backend teardownのQPC順序、2パス列挙を照合し、sidecar SHA-256は `09d5717f4a257f504e7c2bdb54e9182d83231d6b9c024d1c109ef93950e4ede3`。

正式runのR1は回復前のHOLDでcensus監査段階に達しなかった。従って正式 `internal_census_verified=false`、終端PinnedFileGuard再照合と一体の正式census確定は未成立。保存物のオフライン照合結果を正式PASSへ昇格していない。

### 停止、回復、終了監査

worker退出後、初回の回復候補GPUはcaptureがworker退出前のためstreak 0。続くイベント応答でApplication 48293–48319のWER 27件を既存ルールが `safety_hold` と分類した。最終読み取りはSystem 73526、Application 48331。実行後のWER 39件すべてで、R3B保存表の旧Application 47400–47438とReportId、StorePath、イベント種別、P1が一致した。内訳はLiveKernelEvent 33件、BlueScreen 5件、AppTermFailureEvent 1件。現boot前に同じレポートが存在した裏付けであり、今回 `Report.wer` 上の原発生時刻の再取得や新RecordIDの処置承認は行っていない。

回復成功0点、正式回復3点未成立。GPU host終了監査PASS。P-MODEは次のsampleが未応答の状態で監査開始条件を満たさず、EOFでexit 1。R1・launcher exit 1。worker退出を確認した。対象プロセス・named event・タスクinstanceの残留なし、terminal-confirmationなし。R2Eの両lockを保全。recover 2回の結果は同じHOLDで63ファイルの内容とidentityが一致した。固定609点、旧保全40点、R2Cの42ファイル、R2Dの50ファイルも前後で一致した。正式単発の追加起動は0回。

## HIP-5C-1

small-2-valid総合PASS条件が未成立のため開始不可。起動0回。既存の計画は `reference/HIP-5C-1-PREPARATION.md` を参照。
