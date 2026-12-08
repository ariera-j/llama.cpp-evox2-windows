# HIP-5B-3B-R10B-R4-AUDIT

## 入力と再開位置

- 固定 main `36183c2d5f2a368735282699fd9947bc354f57f4`、tree `a578136729691cd46feee96705f27ceb93dd08f5` は R4 の REPORT.md:15 と evidence/tree.txt:1 で照合。GitHub／実機の現在値は未照会。調査に使った既存の r10a-main は先行版の設計・障害記録の参照用。
- `../hip-5b-3b-r10b-r4-20261208/HIP-5B-3B-R10B-R4-REVIEW-20261208.zip` のローカル原本を使用。188,297 B、SHA-256 `ad0a7ca9c24b11c8994d224ff6074b8cc674b46fd52ea4707823e8d010ceef71`、CRC と内部72件の SHA-256、および既存の展開済み72件の内容が一致。新規抽出・共有先アクセスは不要だった。
- 以下で「R4」は上記ディレクトリの `verified-review/`。「R3B資料」は同ディレクトリの `input/verified/`。パスの末尾の数字は行番号。調査進捗は各節末尾に記録する。週次残量の開始値は運用者申告の約4%。

## 調査1　安全条件の由来

| 区分 | 条件と根拠 |
| --- | --- |
| 正式規則 | 切断、異常終了、重大イベント、持続的な回復不良、P-MODE変化で後続を停止しログを保全。自動再試行・再接続・再起動なし。無人は1セルずつ投入し、SSH終了、結果、対象・監視終了、RAM/commit/GPUの回復、P-MODEと新規イベントを各回確認。ここでの切断規則は後続セルを起動しない運用上の保証。現在の子の停止は個別監督契約による。R4 evidence/RUNBOOK.md:97–107,116、BENCHMARK-RULES.md:80、KNOWN-ISSUES.md:111。 |
| 正式規則 | 中断時は状態ログとPID・開始時刻を照合し再開は運用者判断。自動再接続なし。両イベントチャネルで RecordID 差分を採り、読取不能・カーソル巻戻りは安全確認失敗。古いWERの再登録は発生時刻を区別し、必要時のみ運用者が既存の読取専用手順で補完。R3B資料 evidence/AGENT-RULES.md:19,25,29、R4 evidence/RUNBOOK.md:101–105、EVOX2-ENVIRONMENT.md:22–26。 |
| PP-A0設計・実装契約 | R1のlease（更新1秒、expiry 5秒）、worker期限、4 GiB安全床、元handle停止。connectorによる照合済み複製handle停止は補完経路。worker終了後の30秒窓に2.5秒以上離れた3連続点、空き物理RAM・commit余裕各16 GiB以上、同一GPUのDedicated/Shared各baseline +128 MiB以内、P-MODE・boot、残留・named eventと両チャネルの監査。異常時はHOLD・証跡とlockを保全。先行版 r10a-main/tools/evox2/experiments/hip-5/pp-a0-offline/HIP-5B-2-TOOL-REQUIREMENTS.md:9–12,28,32、hip-5b-3a-r1-20261206/review/LIVE-ADAPTER-DESIGN.md:26–42、R4 evidence/HIP-5B-3B-WINDOWS-PLAN.md:16–25。 |
| 運用者立会い | 手動再接続で同じrunの両outcome・lock・終了と残留・回復・イベント差分を照合し、欠落証跡を読取専用で補完できる。元の時刻窓の欠測は残す。立会いでも現行PP-A0の安全条件を適用。P-MODEを開始・終了だけに縮小する別の設計案には個別の例外承認が必要。R4 REPORT.md:33–38、先行版 HIP-5B-2-TOOL-REQUIREMENTS.md:12、R3B資料 evidence/ROCMFP4-FAST-PLE16-HIP-5B-3-R10-GPU-OBSERVATION-DESIGN-20261207.md:70–84,103。 |
| R4固有の事前試験条件 | Codexや接続が失われても、追加操作なしでWindows側が停止後の正式回復観測と証跡保存まで進む経路を無害workerと実切断で先に実証する。R4のHOLDはこの経路が確認できなかったことと、独立した実効DLLゲートによる。無人運用一般に「切断した同一runの回復証跡を自動完結」と定める条項は、上記の正式規則の参照箇所には見当たらない。R4 REPORT.md:3–9,33–40、checkpoint/COMMANDS.md:3。 |

**保存済み**　調査1。**未完了**　調査2の故障別コード照合、調査3のcensus、調査4の試験計画。

## 調査2　制御EOF・停止・回復

以下のソースは R4 の `candidate-source/` 相対。停止と解放確認は生存した監督または取得済みの所有handleに依存する。

| 故障 | 停止・回復・保存・lock | 証拠の範囲 |
| --- | --- | --- |
| 外側SSH切断 | PowerShellは固定Pythonのconnectorを同期呼出しし、connectorはその親PID／生成時刻・生存を監視する。SSHの喪失自体を通知する独立経路は確認できない。親だけ終了しconnectorが生存すれば監視例外から停止要求・EOFへ進む。connectorが消失すれば次々行の経路。Windows側のプロセスも全滅すれば未保存結果の生成はできない。live/Invoke-PpConnection.ps1:13–27、live/connect.py:440–449,491–504,623–644、r1/run_limits.py:124–159。 | Windows SSH切断で各プロセス・pipe・回復と保存がどうなるか未実証。R4 REPORT.md:7–8。 |
| connector–R1制御EOF | R1 stdin readerが終了を通知。Gateはstopをラッチし、runningなら元handleで停止・退出確認を試みる（確認期限5秒）。退出でpostへ移るが、持続EOFでHOLDへ直行。EOFをqueueできない場合もrunningのlease期限は別系統。正常に後始末できた場合はraw・journal・R1 outcomeと、生存connectorによる接続outcomeを保全。異常時は取得済みlockを保持。r1/run_pp.py:347–365,491–517,583–639、r1/supervisor.py:82–121,195–202、live/transport.py:116–130,263–269、live/connect.py:553–619。 | R4 evidence/control-eof-recovery-check.json:2–22 は合成状態遷移。exit 1、stop→exit 1 ms、回復0点、HOLD。Windows実時間・強制停止・SSH寿命を示す値ではない。 |
| connector消失 | R1が生存しpipeが閉じればEOF、閉鎖検知が遅れてもlease/freshness/wallで停止を試みる。外部presence/GPU/eventとfinishの供給を失うのでnative RAM単体では正式postflight不可。R1結果はその後始末が動けば保存。connector outcome・observer解放／終了時監査は保証されず、取得済み接続lockは残る。r1/run_pp.py:368–395,493–517,583–639、live/connect.py:462–488,587–619。 | 保存済みのEOFモデルとCPU停止試験は部分証跡。connectorプロセス消失を通したWindowsの回収は未確認。 |
| supervisor消失 | connectorが生存し照合済み複製handleを既に保有していれば、workerの停止・signal確認が可能。終端からjournalを追加取得する処理は見当たらず、複製取得前に失えばこの経路は使えない。R1 postflightやR1 outcomeの生成は保証されず、connectorは異常・cleanupを可能な範囲で保存し接続lockを保持。live/connect.py:440–457,553–619、r1/run_limits.py:162–205。 | R10A-R2 review/REPORT.md:24–33 で5.5秒の監督遅延・欠測に対する複製handle停止と別工程の回復を実証。監督の消失そのもの、複製前の消失、GPU workerの強制停止は未実証。 |
| GPU host等observer消失 | producer EOF/異常、要求タイムアウト、鮮度切れを検知し、connectorは可能ならmonitor_stop送信後にstdinを閉じる。R1も鮮度を監視。必要観測を失うので正式回復は保証されない。生存connectorは所有observerを有界に回収し、GPU host終了時監査欠落は接続HOLD。R1が先に正常終了していた場合はadmission lockが既に解除済みでも接続lockが残る。live/transport.py:83–114,209–251,305–323、live/connect.py:284–345,373–421,483–504,594–619、r1/run_pp.py:634–638。 | R3Bの正常GPU host監査・回復とR10A-R2のCPU故障試験を再利用可。R4最終配線での実GPU host消失・回復は未実証。 |

`recover` はR1 outcomeの読取りのみ。欠落時は `in_progress_or_unconfirmed`、終了コード0自体は回復確認を意味しない。接続outcome、`lock-release-hold.json`、両lock、journal、PID／Creation FILETIME、残留・RAM/commit/GPU、P-MODE／タスク、bootと両イベントカーソルを別途照合する。補完は時刻付きの別記録とし、元runの30秒窓の欠測、HOLD、lockを保持する。r1/run_pp.py:652–658、live/connect.py:594–619、R4 REPORT.md:38。

| 設計候補 | 採否 |
| --- | --- |
| A　Windows側で単発監督を独立 | R4の自動回復要件を維持する場合の土台。最小の検討対象は既存の通常権限のWindowsセッション内で固定のPowerShell入口とconnectorを一緒に生存させ、ローカルファイルに保存する単発構成。親監視は維持する。承認された外側SSHが実行の制御を担う場合、切断を有界に止める通知または失効経路が別途必要。SSHから起動して切り離すだけでは親・pipe寿命も停止も証明できない。切断を停止ラッチへ渡したのち、観測経路を生かす設計をBと組み合わせる。SSHが単なる閲覧経路のWindowsローカル立会い起動は構成案として明示し、現行の実切断ゲートを満たす扱いは事前レビューで判断する。 |
| B　停止/HOLDと有界postflightを分ける | 局所変更候補。stopラッチを不可逆にし新規start禁止のまま、元の回復窓・鮮度・閾値で利用できる観測を保存する。現行はstop_latch受信自体でdriveを抜け、R1は持続EOFでHOLDになる。真の制御EOFで外部観測を再注入できない場合は、残っている観測源の別証跡と欠測を記録し、正式回復として数えない。停止通知を生きた観測pipeに乗せられる場合は、正式観測と終了監査をHOLDのまま閉じる設計に絞る。B単独でconnectorや必須observerの消失は解消しない。 |
| C　立会いで手動再接続 | 正式規則に沿う最小の補完。既存の安全停止とHOLD保全を前提とし、上記の確認を読み取り専用で行う。自動の30秒内回復を代替できない。R4固有の自動完結要件を維持するならC単独で実機へ進めない。立会い限定の試験条件に変更する場合は、事前に運用者が明示判断する。 |

**選定**　現行R4条件ではAを単発の起動・ログ寿命に限定し、切断時の停止通知とBの有界postflightを必要最小限だけ組み合わせる。Cは元runのHOLDを維持した事後確認に用いる。新規サービス・管理者権限・新規タスクなしを初期設計範囲とする。停止条件の緩和、切断HOLDのPASS化、回復省略、自動再接続・再実行は採用不可。GPU観測の既承認「案A」と本節Aは別の判断。

**保存済み**　調査1–2。**未完了**　調査3のcensus、調査4の試験計画。

## 調査3　実効DLL採取

### 観測窓と同一性

- connectorは `worker_bound` 後から1要求ずつ発行し、次回予定を発行ループ時刻 +50 msとする。validateを監督が読んでjournalへ書き、connectorがその行を読むと下限tickが確定する。必要集合が揃い、snapshot開始時刻がそのtick以上の最初の1件だけを送る。50 msは要求間隔の目標。前回要求の応答待ち（期限900 ms）、キュー滞留制限250 ms、約10 msのループsleep、stdout→R1→journal→connectorの遅延、PowerShell列挙とスケジューリングを含めた実間隔は未測定。R4 candidate-source/live/connect.py:66–74,284–308,450–476,490、live/transport.py:14,202–261、r1/run_pp.py:398–406,552–571。
- 有効な設計上の窓はvalidate以降・teardown前。固定R9の今回のverifyはdispatch終了後にvalidateをflushし、readback・CPU照合を経てteardownへ進む。待合せはない。内部窓の全幅を外側で使えるわけではなく、列挙を始めても終了前に完了する必要がある。さらに現行採否には明示的なteardown上限がなく、PIDが生きたfile_output期間の採取を排除できない。journalでworker_exitを見てから同じループで未処理のmodule応答を拾う前に欠測で止まる経路もある。生存確認とteardown前を別々に検証する。workerのマーカーUTCは監督受信時QPCと同一境界にはできない。R9 review/stage/pp-source/gpu.cpp:102–104,244–286、R4 candidate-source/r1/supervisor.py:185–193、live/connect.py:66–74,294–308,450–476。
- PowerShellは指定PIDを取得しhandleを保持して、プロセス名とCreation FILETIMEを要求と照合。Module FileNameを列挙し、その後HasExitedを確認してDisposeする。Python側もPID、10進文字列のFILETIME、bind以降のcaptureと捕捉区間を照合。最後にR1が所有handleに紐づくidentityとworker結果を監査。別PID、再利用PID、同名別個体での代用不可。R4 candidate-source/live/Observe-PpPresence.ps1:67–87,111–117、live/adapters.py:16–19,35–38,98–118、r1/run_pp.py:409–427。
- `missing`、worker退出時の未採取、異なるidentity・パス、異常応答はHOLD。妥当なsnapshotで必須集合未達の場合は続く要求で再確認し、完備前に終了すればHOLD。静的な配置・ハッシュの一致では実効採取を置き換えられない。R4 candidate-source/live/connect.py:66–74,284–308,491–498、live/adapters.py:98–118、r1/run_pp.py:409–427。

### 必須閉包と現行ゲートの差

- 現行 `CORE` は ggml.dll、ggml-base.dll、ggml-hip.dll、amdhip64_7.dll、hipblas.dll、rocblas.dll。 `required_modules` はh3nマニフェストのDLL 11件だけから設定できる。R9はggml-hip.dllの実際のパスを自身でも照合する。保存済み依存から、残る amd_comgr.dll、rocm_kpack.dll（amdhip64_7）、rocsolver.dll（hipblas）、libhipblaslt.dll（rocblas）、origami.dll（libhipblaslt）も閉包候補に入る。通常import、遅延import、動的ロードの区別を原ログ／固定入力ごとに確定し、遅延経路は今回の1 opでの必須性を決める。配置11件全体の保証とsnapshotでのロード必須性は個別に判定する。R4 candidate-source/live/adapters.py:11–13,92–118、live/connect.py:154–156、r1/pp-a0/h3n-expected-runtime.tsv:2–12、R9 review/stage/pp-source/gpu.cpp:195–201、R9 input/r8/evidence/Build-final/{amdhip64_7,hipblas,rocblas,libhipblaslt}-dependents.stdout:9–16。
- R9保存済み直接importには MSVCP140.dll、VCRUNTIME140.dll、UCRT API-setがある。依存側の VCRUNTIME140_1.dll と、ggml-baseがimportする libomp140.x86_64.dll も照合対象。API-set名はloaderによる実ホスト（例 ucrtbase.dll）への解決と区別する。絶対実効パスと承認した由来・版・ハッシュを確認する。現在の正規化はh3n DLLまたはGGML/HIP/BLAS系だけを選ぶため、CRT/OpenMPはraw列挙に存在してもconnectorの必須集合に指定できず、R1結果にも渡らない。既存ゲートを保ったまま外部監査でrawと**採用した同一snapshot**を結び付けて判定する仕組みをレビューするか、承認済みの外部runtime経路を限定してゲートに追加する必要がある。R4 checkpoint/connection.BLOCKED.json:112、candidate-source/live/adapters.py:98–118、r1/run_pp.py:409–423、R9 review/evidence/controller-pe-imports.txt:68–328、R9 input/r8/evidence/Build-final/ggml-base-imports.stdout:9–14、rocsolver-dependents.stdout:11–16、R4 evidence/HIP-5B-3B-R9-REPORT.md:9–12,26–28。

### 無害workerと限定修正の判断

1. 将来の別承認で、固定PS5.1・通常権限・隔離rootを使う。既存の無害CPU fixtureがmodule gateを迂回する `qualify` 経路で得たPASSはcensusの証明に使わない（live/connect.py:425–426,468–470）。実observerを無害のx64短命workerに接続し、固定名 `evox2-pp-a0` が必要なら隔離rootの別の無害fixtureで満たす。GPU/HIP初期化なしで既知のテストDLLをロードし、validate相当とteardownの時刻をQPCで保存。採用snapshotの要求/開始/終了/受信/受理と実間隔を取り、既知の中間・完備snapshot、同名別PID／誤FILETIME、窓不足・終了先行を区別する。正例は完全な同一個体のsnapshot、負例はHOLD・元lock・残留なしを確認。短い窓は固定の有限条件で比較し、採れた最短窓をR9の実測値として扱わない。
2. 失敗箇所で限定する。初回PowerShell遅延なら起動前readyと最初の応答の測定、境界取りこぼしなら明示的なvalidate時の即時要求と採用snapshotの時刻・ID保存、退出と応答順序なら既に取得済みで有効窓を証明できる応答だけを先に照合する案。期限・鮮度・欠測判定を緩めず、teardown後のsnapshotを前倒し計上しない。列挙の負荷が原因なら計測してから観測側変更を判断。接続や期待集合の不備と、物理的に窓が足りない場合を区別する。
3. R9 EXEの固定を保って確認できるのはPE/ABI/依存来歴、固定検索環境、無害workerでの採取機構と負例、将来の承認済み単発で実際に得られたsnapshotまで。全ロード履歴、すでにunload済みのDLL、固定R9の窓の保証は得られない。外部だけで成立しない場合は既存設計の「全対象ロード後・teardown前に現在プロセスで1回証跡化（module set、PID、FILETIME、QPC）、必要時だけ有界ACK」を別レビューへ戻す。HIP-5B-3A-R1の `review/LIVE-ADAPTER-DESIGN.md:24,46`。今回は実装しない。
4. R4 verifyの数値条件（全51,200点とFP64比較）、fixture・dispatch・同期は独立に確認する。将来の証跡確定を測定dispatchおよび検証replay・readback・CPU比較の後に置けば、それらの内部区間に待ちを直接算入せずに済む。列挙や待機はプロセスwall・main-to-summary・デバイス資源保持時間・回復開始を動かし得る。外部observerの稼働にも負荷があるため、同じ数値契約でも性能同等とは扱わない。R9 review/stage/pp-source/gpu.cpp:172–178,244–286、report.cpp:94–105、先行版PP-A0-DESIGN.md:47,66。

**保存済み**　調査1–3。**未完了**　調査4の試験計画。

## 調査4　R4再開の最小試験計画

| 順序 | 実施内容と通過条件 |
| --- | --- |
| 1. オフライン | R4固定候補とR9来歴を照合。A/Bで親・pipe・停止通知・証跡ディレクトリの寿命を明記し、Cの読取専用確認項目と停止点をレビュー。既存の状態遷移・回帰を使い、正常終了、制御EOFの停止ラッチとHOLD、切断時postflightの完備／欠測、lock非解除、退出前後のcensus採否を点検。採用snapshotのID・捕捉区間と、合意済みh3n／外部CRT・OpenMP閉包を固定。ソースを将来変更した場合は該当回帰とPS5.1/BOM/ハッシュを再確認する。R4 evidence/HIP-5B-3B-WINDOWS-PLAN.md:8–18,25–31、REPORT.md:33–37。 |
| 2. Windows無害worker | 別承認・正常用/故障用の各新規隔離root。GPUは呼ばず、合成GPU観測と実RAM／presence／イベントで、正常単発と、worker生存中に**実際の外側SSHを切る**試験を各1系統。後者は制御EOF注入と区別し、既存の合成EOF証跡が変更で無効になる場合だけ対象の制御EOFを追加確認する。停止通知・ラッチ→所有handle signal→回復3点と終了時監査（合成部分を明記）→両outcomeとlock、残留なし、後続起動なしを時系列で確認。正式回復に必要な経路が生きない場合は欠測HOLD、手動の読み取り専用で補完し構成を再レビュー。censusは調査3の完備正例と短命欠測・同一性負例のみを実observerで実施。旧正常・異常CPU試験で確認済みの大量出力等は対象パスを変えない限り繰り返さない。 |
| 3. 実機の個別承認 | 同boot（保全値RecordID 72414／FILETIME 134411983495000000）、機器binding、固定R9（147,456 B、SHA-256 `7e8c7edd01d5311a84f617703a23bd56dcd2d6ef0a734baab6e897d25fc86758`）、候補・Python・PS・runtime・検索環境を照合。両イベントの新規差分と未処置System 72606/72607/72608を個別判断し、WER 47474の原発生FILETIMEの欠損を明示する。競合・named event・lock、RAM/commit、最新の正式admissionでGPU予算、P-MODEタスクと画面Performance／Update状態を確認。切断対策、実効閉包、GPU観測「案A」の適用範囲、新規run ID、承認済みcapsule＋configの両SHA-256と単発 `small-2-valid` を運用者が承認。未承認ドラフトは起動に流用しない。R4 REPORT.md:15–38、checkpoint/COMMANDS.md:3–15。 |
| 4. 承認後の適格化 | 承認済み構成から固定 `live/Invoke-PpConnection.ps1` を入口に1件のみ。seed 1、T=2、E=32、1 op、wall上限60秒、PModeTaskLimit 74の計画を引き継ぐ。worker identity・実効DLL・51,200点の数値契約、RAM/GPU・終了と3点回復、イベント・両outcome・GPU host終了監査を成立させる。切断・欠測・未処置異常はHOLD。次のfixtureやHIP-5Cは別の判定。R4 REPORT.md:28–40。 |

R3BのB3-2 PASSは同boot、同じ観測構成・固定ハッシュ、同じ機器bindingが確認できる範囲で継承する。3点の幅590／516／459 ms、鮮度604／527／462 ms、回復2.968／5.943／8.983秒、Dedicated最大+4 MiB、解放・残留なしを既存証拠として使う。最新admissionはその時点の状態確認。boot・対応pin・観測経路が変わった場合は影響する根拠だけ再適格化する。R4 r3b-reference/REPORT.md:41–55,69–71、R4 REPORT.md:20–24。

BACKLOG候補は複製handle取得前の監督消失に対する汎用対策、connectorと監督・observerの多重消失、汎用サービスや常設監視、全DLLロード履歴。今回の停止・回復・実効DLLのゲートを満たせない場合に、その不足をBACKLOGへ移して起動を認める扱いはしない。

## 完了状態

調査1–4の静的調査を完了。手元で実施した検証は既存ZIPと保存済み内容の整合および文書・ソース・証跡の照合。SSH/SCP、Windows接続・操作、GPU probe、PP-A0、ソース変更、実装、push、権限変更、故障注入は実施していない。今後の実証事項は調査4の手順2以降。R4はHOLD、実効閉包の確定・承認とR4実機適格化は未完了。

週次利用枠の枯渇による中断は、この報告の保存時点まで発生していない。残量の再測定や消費を目的とする追加作業は行わず、通常終了する。再開時は本節の確定範囲と調査4の未実施手順を参照する。
