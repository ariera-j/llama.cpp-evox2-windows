# HIP-5B-3B-R11D-2-R2C 正式単発レビュー

**総合判定 HOLD。** R2Bのobserverメモリ監視空白は解消し、Windows無演算適格化はPASS。R2Cの正式small-2-validはlauncher 1回、PP-A0 worker 0回。予約後の再取得中にRAM観測が鮮度切れとなり、worker起動前にHOLDした。HIP-5C-1は開始条件未成立。
## 1. R2B停止原因

R2Bでは最終presence採取QPC 2,379,709、P-MODE初回受理2,379,823、R1のreserved 2,384,312、停止ラッチ2,384,329。presenceの採取空白は4,620 msだった。connector自身は約258 ms間隔で採取し、外側leaseはseq 3～8で更新された。R1が実lockを取得して正式pinを確認する間、reserved前のconnectorは各observerの `healthy()` を呼ばなかった。runtimeの261ファイル、合計303,075,865 Bの照合を含む区間であり、特定ファイルやAPIの所要時間は未採取。

## 2. 限定修正

正式候補の変更は `candidate-source/live/connect.py` の1ファイル。予約待機中は既に起動したobserverの `Child.healthy()` を既存インスタンスのまま呼び、MemoryLimitのbaselineとlastを保持する。予約前は通常poll、観測送信、GPU probe、startを発行しない。外側lease喪失や監視異常ではmonitor_stopと入力EOFへ進み、通常のHOLD処理が取得済みlockを保持する。予約後に初期GPU host／P-MODEが古い場合は独立取得を1回行い、freshnessと観測元の時刻を確認する。取り直し中も管理プロセスの監視と外側lease確認を継続する。12秒の準備上限、1,000 msの欠測条件、既存のGPU・P-MODE期限と鮮度を維持した。Gateのstartは通常pollによる新規入力を要求する。

## 3. オフライン検証

案B16件とR2B追加2件、R2C追加8件の計26件PASS。別に旧終端12件PASS。新規試験は実際のdrive_loop、Child.healthy、MemoryLimitを用いて、模擬時計で4,750 msの予約前待機、最大250 ms間隔、baseline維持、予約後の古いadmission再取得、新規入力とstart、実欠測閾値、メモリ増分、observer退出、出力異常、外側lease喪失を検証した。実reserveと正式HOLD／recover経路でpin不一致時の両lock保全とworker起動拒否を確認。既知の旧fixture全件は対象外。

## 4. Windows無演算適格化

同じ正式approved()、EXE、runtime、DLL閉包、PinnedFileGuardで4,556 msのpin照合を通過。pin開始QPC 3,462,789、終了・reserved相当3,467,345。17本のguard付きファイルのidentityを再確認。監視の採取間隔はpresence最大260 ms、GPU host最大260 ms、P-MODE最大261 ms、R1子最大260 ms。初期観測が古くなったため両経路を取り直し、応答はGPU host 2 ms、P-MODE 1,031 ms。GPU probeとPP-A0の起動は各0回。両終了監査、所有handle解放、試験用両lock解放、残留なし。正式GPUのworkerとは隔離した専用ハーネスを使用した。

## 5. 管理メモリと配置

無演算時のP-MODEの最大はprivate 111,325,184 B、WS 137,482,240 B、687 handles。GPU hostは73,879,552 B、99,082,240 B、676 handles。presenceは66,277,376 B、89,862,144 B、651 handles。サンプルと実行段階別のピークは `evidence/memory-peaks.json` を参照。Windows候補30ファイルのSHA-256、Python 14件、PowerShell 13件のBOM・AST・予約変数検査、C#コンパイル5件を照合。

## 6. 既存PASSの再利用

現boot 73337、FILETIME 134413002185000000、OS 26300.10248、Radeon 8060S、LUID `luid_0x00000000_0x0000d831`、PCI 0000:c5:00.0、driver 32.0.32029.2010、UMA 96 GiB。両EXE・runtime・C++を含む固定pin609件とR2Bの旧HOLD lock10本を照合。R2BのGPUなし3点、CPU正常・実SSH切断、B3-2の同boot GPU binding・実効probe DLL・回復を再利用した。新規VSS情報2件（Application 48287、48288）は個別処置承認済み。無演算の前後はSystem 73526／Application 48288、差分0件。

## 7. small-2-valid正式単発

運用者は画面を再確認し、新capsule SHA-256 `0dfd55a97805fb7cbe3d084032ec31e22bda6b42f20d221197b254f865358257` の実行を1回承認。seed 1、T=2、E=32、1 op、device 504,684,960 B、host 202,461,096 B、charge 707,146,056 B、60秒、PModeTaskLimit 74。正式run_pp.py checkとboot・connector pin照合はPASS。launcherは1回起動しexit 1、GPU probeとPP-A0 workerは0回。位置・条件の異なるR2BのHOLD判定を維持した。

正式R1はQPC 4,511,809でreservedを記録。native RAMは4,511,818から稼働し、以後約252–255 ms間隔で5点を保存した。connectorは予約後のGPU host／P-MODE再取得を4,511,823に要求し、P-MODEを1,028 msで受信、4,512,852に受理した。追加した同期再取得が終わるまでRAMのtail処理を待たせたため、先頭のRAM観測は再取得受理時点ですでに1,034 ms経過していた。停止ラッチは4,512,865で、同観測から1,047 ms、理由は `invalid ram capture`。既存の1,000 ms鮮度条件が作動した。無演算ハーネスではnative RAMのtailを供給しておらず、この組み合わせを検出できなかった。

正式run中のメモリ採取の最大間隔はpresence 260 ms、GPU host 268 ms、P-MODE 350 ms、R1 260 ms。P-MODEのピークはprivate 112,648,192 B、WS 138,723,328 B、689 handles。全体値は `evidence/memory-peaks.json` を参照。

## 8. 数値、実効DLL、内部census

固定DLL閉包と検索環境を継承し、正式checkと正式R1のpin通過を確認。workerのbind・phase記録がなく、worker stdout／stderrは空。全51,200点の数値比較、実効DLL閉包、内部census、worker QPC境界は未採取。

## 9. 回復、終了監査、終端、lock

R1はworker起動前のmonitor_failでHOLD、回復0点。GPU hostとP-MODEの終了監査は双方成立し、全observer・R1は退出、所有handle解放を確認。terminal-confirmationは発行されず、当該runの両lockを保全した。recoverを2回実行し、同一HOLDと42ファイルの内容・identity不変を確認。前後イベント差分0件、タスクReady・0 instance、named event・競合・対象残留なし。実行後に固定pin609件と旧HOLD lock10本の内容・identityを再照合した。

## 10. 未実証事項と再開条件

同期再取得とnative RAM tailを並行処理する接続が未成立。次工程では、予約後の更新待ち中にもnative RAMのtailを処理して既存の鮮度・単調性を維持し、GPU probeとstartを新鮮なadmission成立まで保留する。正式pin確認に続きnative RAMの実フレームを通し、再取得が1,000 msを超える条件を無演算で確認する。R2Cの正式HOLDと両lockを保全し、次回は新しい隔離run-rootと別途の単発承認を使用する。

## 11. HIP-5C-1

開始条件未成立、実行0回。割当参考とcold／steady／検証replayの区分は `reference/HIP-5C-1-PREPARATION.md` を参照。
