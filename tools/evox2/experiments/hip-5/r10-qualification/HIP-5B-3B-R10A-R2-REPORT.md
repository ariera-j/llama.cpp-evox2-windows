# HIP-5B-3B-R10A-R2 結果

**PASS_LIMITED。R10Bの開始可。** 現bootの未処置WERを原発生時刻で照合し、非GPUのWindows実機正常・メモリ異常・出力超過・欠測時の独立停止を確認した。GPU観測は合成。GPU probe、PP-A0 EXE、R10B、HIP-5Cの起動は各0。ビルド・再配置・設定・ACL変更・GitHub書込みは各0。

## 固定入力、イベント処置と差分

- GitHub main 3f935bb03cc61185d324e652bee805c72b84543c、Tree 2ff591759a3b48270097efaad5462db2c832f97c 一致。R10A-R1 ZIPは137,588 B、SHA-256 2a7802646561ad00d2207d41a72086281e5ef5dbd5065a6dcb81da84f8e410f6、内部77件とCRCを照合。R9 EXEは実機で147,456 B、SHA-256 7e8c7edd01d5311a84f617703a23bd56dcd2d6ef0a734baab6e897d25fc86758 一致。
- 運用者が管理者PowerShellで読み取ったReport.werの提出値を保存した。ファイルの作成・更新日時は2026-12-07 21:40:49 JST。内部EventTime 134244497160016884は2026-05-28 22:48:36.0016884 JST、対象はWindows Explorer。Codexによる管理者照会およびファイル自体の独立ハッシュ検証は行っていない。
- Application 47220・47274・47314の原XMLで、ReportId 6261dfe5-2eff-488d-9c53-fd1358f38323 が提出値のIntegratorReportIdentifierと一致。StorePath末尾の bd7c471f-c7c6-49cd-be9f-826dd48ee74f がReportIdentifierと一致。同一添付の差分47401も同じファイル・報告を指す。4件を現bootより前の同一事象の再掲として、発生時刻を根拠に個別処置した。追加の包括承認は適用していない。TiWorker 47376の個別処置は同bootで再利用し、他のRADARに適用していない。
- 当初差分はSystem 72386–72387の2件、Application 47400–47438の39件。SystemはTime-Service情報、Applicationは同一ReportId・添付を照合した既知のLiveKernelEvent/BlueScreenとExplorerの再掲。試験前後に増えたApplication 47439・47440は既知のSecurity-SPP情報イベントとして提供元、ID、メッセージを照合。最終カーソルSystem 72387 / Application 47440。最後の差分0件で、監査範囲に新規重大イベント・RADAR・GPUリセット・枯渇なし。監査上限、boot変化、欠番・重複を認めなかった。

[運用者証跡](evidence/operator-report-wer.txt) · [旧原XML](evidence/prior-wer-selected.json) · [差分処置](evidence/delta-disposition.json) · [最終差分](evidence/trial-delta-final.json)

## 開始前の状態

同boot System 72183。固定EXE、Python 3.14.9の同一SHA、RAM/commitの各16 GiB床、対象残留、既存run-rootのロック、named event、更新待ちキー、試験直前カーソルを照合して各試験を起動。正常系開始前の空きRAM約22.52 GiB、commit約9.55 GiB、余裕約118.10 GiB。初回の管理者PowerShell PID 16928は運用者の証跡取得用で、終了を確認した。P-MODE Performanceは運用者が現在値を確認し、同bootに保存済みのMethod 2結果も参照。試験側でCIM/WMI、P-MODEタスクの再起動を行っていない。

運用者は更新インストール中・再起動待ちなしと確認。通常権限ではUpdate COMにアクセスできない。TiWorker・TrustedInstaller等は各開始前に不在。wuauservの状態を記録し、MoUsoCoreWorkerがいた場合は同一PIDのPrivate/Working Set推移を有界取得した。初回の追加判定はwuauserv Runningだけで起動を拒否したため、稼働状態とインストール状況を区別して判定するように修正。更新待ち・競合・メモリ・イベントの条件は維持した。Applicationカーソルが進んだ2回の入場拒否では、追加レコードを照合してから新しいカーソルで起動した。

[正常系開始前](evidence/normal.stdout) · [運用者による現状態確認](evidence/operator-preflight.txt) · [開始拒否の原記録](evidence/first-admission/normal.stdout)

## Windows試験結果

正常・故障の全ケースはR10A-R1候補のconnector、監督、実際のpresence/EventLog、GetPerformanceInfo、プロセスの元handle、ログとlockを使用。GPU情報のみ合成。CPU fixtureが出力する演算フェーズ名は監督プロトコル用で、HIPは呼ばない。

| ケース | 観測結果 | worker終了からの回復3点 |
|---|---|---|
| 正常 | PID 2872、1,590 ms、exit 0。複製handleでsignal確認、強制停止なし。内部の回復を閉じ、対象と監視プロセス不在、2種類のロック解除 | 1,430 / 3,998 / 6,554 ms。実RAM・presence・event、合成GPU。別の終了後スナップショットも残留なし |
| メモリ異常 | 1バイト閾値の合成入力で管理側の異常判定を発火。監督による元handle停止、停止ラッチからexit 46 ms、PID 4360。実際の大量割当なし | 20,521 / 23,083 / 25,612 ms。独立観測でRAM/commit床、対象不在、カーソル確認 |
| 出力超過 | PID 15692、stderrを1,048,576 Bで停止。監督による元handle停止、停止ラッチからexit 13 ms。Windowsで超過を注入したのは子stderr。stdoutとobserverの超過はR1オフライン両stream証跡を再利用 | 1,889 / 4,443 / 6,980 ms。独立観測 |
| 監督遅延・欠測 | 5.5秒の有限遅延。必要観測の欠測をconnectorが検出、通常監督の応答を待った後、PID 3020・Creation FILETIME・親を照合した複製handleで強制停止してsignal確認。監督は復帰後にHOLDでexit 1。connectorも期待どおりHOLD | 1,855 / 4,410 / 6,937 ms。独立観測 |

故障3種のrun判定は意図どおりHOLDで、試験としてPASS。HOLDのlockを隔離した個別rootに保全した。停止後3点は2.5秒以上間隔、30秒窓内、RAM/commit 16 GiB以上、対象PIDの残留なし。監督遅延の最初の確認ではstopと解放は成立し、試験ラッパーが監督の終了コードを伝播せず0を返した。ラッパーの終了コード伝播だけを直し、独立rootで遅延試験だけを再検証した。複製handle生成前の監督消失や監督・connectorの同時応答不能は今回の試験範囲外。

正常系の実測Private / Working Set範囲は、起動PowerShell 89.94–89.97 / 110.75–110.80 MiB、connector 15.53–17.03 / 24.68–25.18 MiB、監督の自己観測16.71–16.81 / 25.44–25.72 MiB、presence observer 0.47–99.39 / 2.76–117.62 MiB（コールド起動を含む）、CPU子3.64–9.18 / 7.82–15.63 MiB。event observer等の個別サンプルとhandle数は集計および原ログに保存。

[ケース集計](evidence/case-summary.json) · [正常監督ログ](evidence/windows-stage2/case-normal/normal/journal.jsonl) · [独立停止原結果](evidence/stall.stdout) · [独立回復](evidence/stall-post.jsonl)

## 差分と再利用範囲

R10A-R1の候補SHA、既存回帰41件、追加4件、Windows PowerShell構文PASSを再利用。R2ではWindowsのコールド起動で約3 MiBから約78 MiBへの増加を64 MiB上限で検出し、CPU子の起動前に停止した。PS observerに限定し、readyまで最大750 msかつPrivate/Working Set各128 MiB絶対上限で起動を監視し、立上り基準からの増加64 MiBと1秒欠測を引き続き適用するよう変更した。128 MiB上限は境界サンプルにも適用。追加のオフライン試験で起動上限とready後64 MiBの両境界を確認。Windowsで再検証した。R2の他の差分はCPU専用のfixture、qualification接続、フォールバック後の有界なsupervisor終了確認。CPU子のwall上限15秒、250 ms観測、system commit増加512 MiB、stdout/stderr各1 MiB、正式な安全床・回復条件は維持した。

[差分](changes/R10A-R1-to-R2.patch) · [起動メモリ境界テスト](evidence/cold-start-test.txt) · [初回メモリ検知](evidence/cold-hold/normal.stdout)

## R10Bへの移行

新しいrun-root、イベント差分、メモリ床、P-MODEと残留なしを確認してから、現bootのGPU adapter identity（DXGI/WDDM/SetupAPI/HIPのLUID/BDF）とGPU予算・観測鮮度、probe単発停止・回復、必要な範囲の反復を順に確認する。その後、固定PP-A0 EXEを承認された最小fixtureで実行し、実効DLL、元handleと回復を確認する。各段階で同一性・停止・回復の不明、重大イベント、欠測、上限逸脱で次を停止。CPUの合成GPU値と暫定メモリ増分をGPUの適格化値に転用しない。HIP-5Cは別判定。旧R8の再現・恒久修正と汎用監視の改善はBACKLOG候補。
