# HIP-5B-3B-R11D-1 Windows 無害 worker 適格化

**総合 HOLD。無害 CPU 正常単発と無害 EXE／DLL の loader・内部 census は PASS。終端公開直前の lease 失効に未解決の競合があり、GPU 工程への移行不可。**

## 固定入力・現 boot・イベント

- GitHub main a111fd7d32ad23ac30c894899e129a31c4744535、tree 76b7231717e4db91ef59f39fce01cf3a322cc2ae が一致。R11C／R11C-R1 ZIP は外側 SHA-256・CRC・内部143件／49件を照合。共有元は mode 0640、group evox2-handover。
- R9 EXE（147,456 B / 7e8c7edd01d5311a84f617703a23bd56dcd2d6ef0a734baab6e897d25fc86758）および R11C EXE（162,304 B / b7f6ccbc41768f389a1b63da0bc92e1da7a051c402d373a9e1448723c9196ff5）は実機値が一致。固定 EXE／runtime の起動・再ビルド・上書き・再配置は0回。
- OS 26300.10248、boot 73110 / FILETIME 134412887985000000、LUID luid_0x00000000_0x0000d704、Radeon 8060S / driver 32.0.32029.2010、DXGI 容量は UMA 96 GiB と整合。CPU 試験 preflight では RAM/commit 余裕各16 GiB以上、更新待ち判定・競合プロセス・named event 0。
- System 72606–72608、R11C の WER 318件（312件は保存済みレポート一致、6件は Store／Edge）、今回の System 73289–73307 と Application 48119–48124 の個別処置を CPU 試験限定で承認取得。Application 48125/48126 は既存 SPP 許容条件に原文一致。切断用 run で追加検出した Application 48127–48165 の WER 39件は全件が既存照合表と種別・コード・ReportId・StorePath で一致し、別承認で CPU 試験限定の処置を取得した。Application 47474 の原発生 FILETIME は未取得。 [承認記録](evidence/operator-event-disposition.md) · [WER 追加照合](evidence/cut-new-wer-matches.json)

## 候補と限定変更

- 原本29ファイルは C:\llama-build\automation\d53r11c-r1\candidate-source。修正版29ファイルは C:\llama-build\automation\d53r11d1-c\candidate-source。全ハッシュ一致、PS5.1 AST と UTF-8 BOM 各12件、予約変数使用0、Windows Python 3.14.9 構文14件、C# 5コンパイル単位（launcher 内2型と PDH 等）を確認。
- 初回正常試行では Console.OpenStandardInput で実 SSH の ACK が見えず、lease 発行前に終了。Win32 GetStdHandle／ReadFile に限定し、同じ診断で ACK 約49 msを確認。次の承認済み試行では第2 heartbeat の File.Replace で PowerShell 5.1 がバックアップパスを拒否。NullString による置換を実機単体診断で確認し修正。第2試行は worker 未起動で HOLD、両 lock 保全と recover 前後のバイト不変を確認。明示失効 capture 5530697 から停止ラッチ13 ms。
- ThinkPad 側 driver は全体195秒、所有 SSH process group への TERM と最大5秒後の KILL、SSH 子回収を有界化。応答行待ちと EOF 後 wait の双方をローカル故障注入で確認。Windows 停止を保証するのは Windows 側 lease と監督経路。
- R10A-R2 の CPU adapter と既存 qualification_worker.py を隔離 overlay に復元した。試験用 launcher の接続先のみ CPU 専用 adapter に向け、実際の run_connection、run_pp.py qualify、Win32 launcher、native RAM、presence、イベント判定を通った。GPU host・P-MODE・既存安全閾値・製品用 execute は無変更。 [候補差分](diffs/candidate-source-r11c-r1-to-r11d-1.diff) · [配置ハッシュ](evidence/windows-candidate-final.json)

## 回帰と終端確定点

- 新終端契約22/22 PASS。旧 R11A 42/43、R11B 18/19、R11C 10/11。旧 fixture の直接 PASS を deferred candidate として受理しない項目の不一致。legacy DLL 17/17 ベースライン一致。RECOVERY-DESIGN 原本は旧 normal cleanup の期待と不一致、続く旧 recover 期待の assertion で停止。
- 22件は、最終 poll が失効を観測した場合の HOLD、公開失敗時の保全、公開後の切断と lock 解放失敗を確認する。追加故障注入で **最終 poll 5099、期限5100、公開直前5100** とし、失効後にも **PASS 公開・両 lock 解放・recover PASS** を再現。正式公開時点までの lease 拘束が未成立。時刻と公開・lock の確定順序を追加レビューする。 [故障注入](tests/commit-interval.json)

## 正常単発 PASS

承認済み r11d-normal-final は launcher が Job 内、breakaway 成功、Win32 error 0。実 SSH challenge／ACK 11回、Windows QPC 発行、約1秒の更新周期、5,000 ms の失効上限。worker PID 11812 / FILETIME 134412944920486719、起動から退出1,570 ms。退出後1,302 / 3,839 / 6,404 ms に回復3点。R1 は candidate_pass と admission_lock_deferred=true。connector は正式 PASS、launcher exit 0、presence 正常退出、両 lock 解放。recover PASS とファイル不変を確認。

管理ピーク（Private / WS / handles）は connector 18,034,688 B / 26,722,304 B / 149、R1 20,500,480 B / 28,905,472 B / 135、presence PowerShell 80,547,840 B / 102,014,976 B / 663、CPU worker 9,949,184 B / 16,355,328 B / 111。launcher 自身のメモリ時系列は未採取。GPU 観測は CPU 試験の合成入力、実 gpu-host は0起動。 [正常結果](evidence/final-runtime/connector-outcome.json) · [管理メトリクス](evidence/final-runtime/memory-peaks.json)

## 無害 loader・内部 census PASS

R11A の Windows 採取関数と report codec を再利用した無害 x64 EXE／DLL を使用。64-bit HANDLE と FILE_SHARE_READ の pin 保持中に EXE 起動・ハッシュ固定 DLL の LoadLibraryW、2回列挙で10モジュールを確認。PID 12000、Creation FILETIME 134412946599087044、QPC は 58615697050 < 58615697075 <= 58615697480 < 58615697488。sidecar SHA-256 43fe51bc8d5615d453216af398fae9a0f978ef414192b94c106abb06948c7366 は audit と一致。欠測と未確定 .tmp はそれぞれ HOLD、process handle と pin handle は解放。閉包定義だけを無害 DLL fixture 用に限定して実際の census audit を呼んだ。固定 PP-A0 EXE と GPU 用 DLL 閉包の loader 実証は後続。 [census 証跡](evidence/census-cases.json)

## 実 SSH 切断 HOLD、実切断0回

1. r11d-cut は実制御 ACK 3回の後、追加 WER 39件を安全ゲートが拒否し、worker 起動前に HOLD。関連イベントを後から個別照合・承認。元 run は正式 HOLD、両 lock 保全、読み取り専用 recover でファイル不変。
2. r11d-cut-retry の切断ガードは書込み中の journal の Windows 共有違反で切断を抑止。worker は自然終了して正常 PASS。両 lock 解放、recover PASS、元ファイル不変。明示的な FileShare.ReadWrite の読取りで競合を回避できることを独立診断で確認。
3. 承認された最後の r11d-cut-final では、共有モード修正後も watcher の開始条件が成立しなかった。復元 worker は measure マーカーの出力前に12.5秒待機する。journal は第5 ACK（6433859）前後に fixture_upload を最後に示し、measure は tick 6444398 で初めて出て、11 ms後に worker が退出した。worker 実行を誤認して切断しないガードが働いた。実 ACK は21回、Windows QPC 期限5000 msは維持。自然退出は起動から12,565 ms、回復は退出後1,669 / 4,207 / 6,766 ms。connector PASS、launcher exit 0、両 lock 解放、recover PASS、元ファイル不変。launcher・connector・R1・presence・worker の5 PID は終了後不在。

実切断から失効、停止ラッチ、所有／複製 handle 停止、退出、元回復窓内の3点、切断元の HOLD／両 lock、制御喪失後の lease 復活拒否は **実機未実証**。隔離された r11d-normal-retry と r11d-cut の HOLD／両 lock は保全。既存運用ルートには混入させていない。最終カーソル System 73307 / Application 48165。同 boot、残留なし、RAM free 25,310,298,112 B、commit 9,167,679,488 B、上限137,060,225,024 B。 [切断判定ログ](evidence/cut-final-runtime/controller.stdout) · [退出証跡](evidence/cut-final-residual.json) · [最終 admission](evidence/admission-final.json)

次回は無害 worker の待機開始を証明するマーカーを待機前に出すか、fixture_upload 後の待機区間を PID／FILETIME／未退出で明示的に拘束し、watcher のエラー本文も保存する。新規の実切断は別承認。終端公開競合の再レビューも必要。R11D-2・small-2-valid・HIP-5C は開始不可。GPU probe 0、PP-A0 演算0、GitHub push 0。 [再開手順](handover/R11D-1-NEXT.md)
