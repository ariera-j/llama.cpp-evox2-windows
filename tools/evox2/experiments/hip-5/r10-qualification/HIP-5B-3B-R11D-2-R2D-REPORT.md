# HIP-5B-3B-R11D-2-R2D レビュー

## 固定入力と変更

GitHub main `a111fd7d32ad23ac30c894899e129a31c4744535`、tree `76b7231717e4db91ef59f39fce01cf3a322cc2ae` をリモートで照合した。R2C ZIPは321,038 B、外側SHA-256 `15f7837847359e64aed31ef6a623e3cdc79214da3156ae36d7784e71cf1e5075`。CRCと180点のpayloadハッシュが一致した。SHA256SUMSを含む中央ディレクトリエントリは181件。controllerの共有マウント上では入力ZIPのgroupが `nogroup` と表示された。

候補ソースの変更は `candidate-source/live/connect.py` の1ファイル。予約後のadmission再取得中も、通常ループと同じTailインスタンスでRAMフレームを順に検査し、R1 journalを読み進める。capture時刻はnative producerの値を使用し、鮮度1,000 ms、単調性、R1のnative sequence検査を維持した。再取得中の初回欠測はreservedから、以後の欠測は直前captureから計測する。RAMとcommitに既存4 GiB安全床を適用する。R1の開始時安全床と予算条件は従来どおり。通常pollとprobe起動は新鮮なGPU host・P-MODE admissionの成立後に進む。

12秒準備上限、個別応答期限、外側SSH lease、管理メモリ監視、正式pin、PinnedFileGuard、終端契約を使用した。後継EXE 162,304 B `b7f6ccbc41768f389a1b63da0bc92e1da7a051c402d373a9e1448723c9196ff5`、R9 EXE 147,456 B `7e8c7edd01d5311a84f617703a23bd56dcd2d6ef0a734baab6e897d25fc86758`。

## オフライン再現

実drive_loop、Connection.observation、ファイルTailを使い、準備4,600 ms、native RAM相当250 ms間隔、P-MODE応答1,250 msを再現した。R2Cは先頭RAMのage 1,250 msで `invalid ram capture`、probe・start前にHOLD。R2Dは6点を順次受理し、admission成立後に通常poll、lease、startの順で進んだ。模擬時計上の受理ageは各0 ms。重複・逆順・古いcapture、native sequence重複、欠測、RAM／commit床、再取得中のR1 stop、外側lease失効、observer異常、P-MODEと準備期限を検証した。既存26件とR2D 14件、終端回帰12件がPASS。

## Windows無演算

新規隔離stage `C:\llama-build\automation\d53r11d2r2d\formal-pin-only` でPASS。隔離stageの40ファイルをWindowsから読み戻し、SHA-256を照合した。正式R1 `live()` がreserve、正式pin、native RAM、journal、Gateへの入力を処理した。pin 4,404 ms、17本のguard付きファイルは終了時に再照合。P-MODE実応答は1,039 ms、ハーネスで70 ms保持して1,109 ms時点で受理した。元の受信時刻・captureは保存し、正式候補とWindows設定の期限は維持した。

| sequence | capture（ms） | 処理（ms） | age（ms） |
| --- | ---: | ---: | ---: |
| 1 | 5330581 | 5330633 | 52 |
| 2 | 5330839 | 5330885 | 46 |
| 3 | 5331095 | 5331138 | 43 |
| 4 | 5331346 | 5331389 | 43 |
| 5 | 5331598 | 5331642 | 44 |

実pollのGPU probe起動点をハーネスで捕捉し、R1へのEOFで停止した。R1のstart入力とworker spawnもハーネスで拒否した。GPU probe・PP-A0 workerは各0回。外側SSH lease、GPU実観測、正式start許可、正式terminal-confirmationは正式単発の経路で確認する。無演算の最大採取間隔はpresence 259 ms、GPU host 267 ms、P-MODE 336 ms、R1子262 ms、connector263 ms、R1内部256 ms。両observerの終了監査、R1とobserverの退出、所有handle解放、試験用両lock解放、対象残留なし。

boot RecordID 73337、FILETIME 134413002185000000、LUID `luid_0x00000000_0x0000d831`、OS 26300.10248。Application 48289／48290は既存条件でSecurity-SPPの `allowed_info`、System 73526。固定609点、旧保全の40点（lock 10本を含む）、R2Cの正式HOLD 42ファイル（両lockを含む）を無演算前後で照合し、内容とidentityが一致した。同bootのR2B B3-2、案B観測構成、承認済みDLL閉包と検索環境を再利用した。

## 正式small-2-valid

`run_pp.py check` とboot・connector pin照合はPASS。新capsule SHA-256 `c01815ecfec962bbbd3cd99b965d5b2d94670d717e31026e5792a2c8323d8f1a`。seed 1、T=2、E=32、1 op、device 504,684,960 B、host 202,461,096 B、charge 707,146,056 B、60秒、PModeTaskLimit 74。internal-census-v1、外側SSH lease、terminal-confirmationを使用。

判定は **HOLD**。launcher 1回、退出コード1。GPU probe 1回、PP-A0 worker 0回。reserved 5,475,901 ms、native RAM先頭capture 5,475,911 ms、GPU host／P-MODE再取得要求 5,475,916 ms。P-MODE実応答1,034 ms、connector受理5,476,961 ms、GPU probe起動点5,476,972 ms。R2CのRAM停止は再現せず、native RAMは6点連続で記録され、その後 `invalid Creation FILETIME` を5,477,206 msにラッチした。正式候補にはフレームごとのconnector処理時刻を追加していないため、正式runの各ageは未採取。Windows無演算の5点には個別ageがある。

正式経路の `WindowsSources.once_result()` はGPU probeの自己申告Creation FILETIMEに文字列を要求する。実probe応答はJSON整数 `134413056953322506`。実probeのPID 6328とFILETIMEは所有handleの値に一致した。実応答を使ったオフライン再投入でも同じ拒否を確認した。既存B3-2の `diagnostic/single-probe.py` は所有handleとの照合時に整数と文字列の双方を扱う。今回の正式候補差分はこの処理を変更していない。

GPU probeはexit 0、所有handle解放。生出力ではPCI `0000:c5:00.0`、DXGI budget 119,080,601,600 B、HIP free 115,659,599,872 B。正式GPU観測への受理は本人性検査で停止した。正式runの最大採取間隔はpresence 260 ms、GPU host 270 ms、P-MODE 261 ms、R1子260 ms、connector 261 ms。outer leaseは停止時まで更新され、最終seq 10、失効・revocationなし。

GPU host終了監査は成立。P-MODEの追加sample（id 4）が処理中の停止で、shutdown auditが成立せず、observerはEOFでexit 1。R1はexit 1、presenceはexit 0、GPU hostはexit 0。回復0点、terminal-confirmationなし。正式runの両lockを保全した。recover 2回は同一HOLD、50ファイルの内容・identity不変。対象残留、named event、タスクinstanceなし。System 73526、Application 48291。正式run中の追加差分はApplication 48291のSecurity-SPP 16394情報1件で、既存 `allowed_info` に一致した。固定609点、旧保全40点、R2C正式HOLD 42ファイルの内容・identityは正式run後も一致した。

## 未実証とHIP-5C-1

正式start以降のworker実行、全51,200点の数値照合、内部DLL census・実効閉包、回復3点、終端確定およびPASS時の両lock解放は未実証。承認済みR2D単発は消費済み。HIP-5C-1はsmall-2-valid総合PASS条件が未成立のため開始不可。起動0回。
