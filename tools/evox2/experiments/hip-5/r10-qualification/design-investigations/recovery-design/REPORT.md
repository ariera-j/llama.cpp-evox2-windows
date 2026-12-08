# HIP-5B-3B-R10B-R4-RECOVERY-DESIGN

## 固定入力・引き継ぎ

main `36183c2d5f2a368735282699fd9947bc354f57f4`、tree `a578136729691cd46feee96705f27ceb93dd08f5`。R4-AUDITでSHA-256・CRC・内部72件を照合したR4 ZIP（SHA-256 `ad0a7ca9c24b11c8994d224ff6074b8cc674b46fd52ea4707823e8d010ceef71`）の `../hip-5b-3b-r10b-r4-20261208/verified-review/` を以下「R4」とする。保存済みAGENT-RULES.md:19,25,29、R4 evidence/RUNBOOK.md:97–105、BENCHMARK-RULES.md:80を運用根拠とする。週次開始残量は運用者申告の約2%。

- [R4-AUDIT](../hip-5b-3b-r10b-r4-audit-20261208/REPORT.md) 調査1–2の規則区分と故障切り分けを継承。R4 `evidence/control-eof-recovery-check.json:2–22` の合成EOF証跡は停止→退出→回復0点HOLD。
- R10A-R2 `../hip-5b-3b-r10a-r2/review/REPORT.md:24–33` はWindows無害CPUの元handle停止、複製handleフォールバック、異常時lockと別工程の回復を確認。GPUは合成、外側SSH喪失を通した自動回復ではない。
- R4 `r3b-reference/REPORT.md:41–55,69–71` は同bootのB3-2、回復3点、GPU hostの終了監査を確認。PP-A0故障経路の証拠とは区別する。[R4-DLL-DESIGN](../hip-5b-3b-r10b-r4-dll-design-20261208/REPORT.md) の実効DLL要件は独立したゲート。

## 1. 単発構成の比較

| 方式 | 停止・回復・運用の適合性 |
| --- | --- |
| A　SSH制御型 | 外側との制御接続とWindows内の監督・observer・ログの寿命を分離。切断で停止をラッチし、Windows内の観測を生かして回復・結果を有界に閉じる。R4の現行追加要件を維持する構成。Windows側の起動親がSSHと独立して生存できること、制御失効を有界に検出できること、異常時も観測・保存・終了監査が完結することの実証が必要。現行のSSH配下の同期起動だけでは成立を確認できない。 |
| B　Windowsローカル立会い型 | 同じ既存の通常権限アカウント `evox2-runner` の承認済みローカル対話セッションが既に使える場合、運用者が固定PS5.1入口を1回起動し、親PSを結果確定まで維持。SSHは準備・読取専用の参照と回収。参照SSHの切断で後続を出さず、Windows内の有界な単発が継続する。真のローカル制御・親・必須observer喪失は安全異常として停止・HOLD。監督の閾値、P-MODE、GPU host監査は維持。外側切断が停止信号というR4前提を、閲覧切断と制御喪失の区分に変更するため事前の個別承認が必要。既存資格・通常権限の対話ログオン、固定パス・ローカル書込、保護タスク利用、両イベント読取を事前確認し、ログオン権などが不足すればBを採用しない。管理者操作・新規アカウント・権限変更は前提にしない。 |
| C　既存停止・HOLD＋手動補完 | 監督が生存する範囲で停止し既存結果とlockを保全。手動再接続後に同じrunの終了・残留、RAM/commit/GPU、P-MODE、boot、イベントを読取専用で確認し、別の時刻付き証跡に補完する。元のHOLD、欠測、lockを維持し、自動再接続・自動再実行は行わない。正式規則の異常時停止・保全・運用者判断と整合する補完策。外側SSH切断で現在の子が確実に停止する証拠が必要であり、C単独ではR4の自動回復完結ゲートを満たさない。 |

**選定**　今回の立会い単発にはBを第一候補とする。既存の通常権限セッションが利用でき、R4の試験条件変更を運用者が明示承認した場合に限る。条件を維持する場合はAを採用し、実切断試験合格までHOLD。Cは両方式の異常後の確認手段。前回監査のA/B/Cの名称（Bはpostflight変更案）およびR3BのGPU観測「案A」とは区別する。

**チェックポイント1**　固定入力と三方式の比較を保存済み。未確認はBの対話セッション可否と試験条件変更の承認、Aの実切断時寿命。次は契約・変更箇所と現行コードによる試験。

## 2. 最小構成と変更境界

- **Bの入口と寿命**　既存の `live/Invoke-PpConnection.ps1` を通常権限の対話セッションで固定Python・固定root・承認済み両ハッシュにより実行。その親PSからconnectorを同期保持し、connectorがR1、GPU host、presence/modules、イベント観測を所有する。stdoutの遠隔閲覧を完了条件にせず、両outcome・journal・raw・所有handle監査を同一run IDでWindowsローカルへ保存。ログオフ、親終了、端末閉鎖を運用上避け、異常時は生存監督が既存の停止／HOLDへ進む。正常なローカル単発の入口に製品変更は不要。通常権限の保護済み `PModeProbe` 利用は既存経路に従う。
- **Aの追加分**　Bと同様のローカル親と子の寿命を土台に、モデル起動を制御する外側セッションの単発・期限付き許可を追加する。許可をrun IDと世代に結び、別セッション・古い通知で更新不可。Windows側時刻で初回許可と生存を確認し、開始直前にも再検査。外側でEOFが検知できれば失効を通知、通知が消失してもWindows側で期限満了によりラッチ。設計上の試験候補は1秒更新・最大5秒失効、実測上限をレビューする。外側の失効と内部R1 pipe EOFを区別し、外側の失効で観測pipeを閉じない。起動に使った接続を後から読み取り専用で再開しても許可は復活させない。
- **停止と回復の独立**　stopラッチとrun判定HOLDは不可逆。停止はR1の元handle、取得済みで照合済みならconnectorの複製handleを使い、PID単独のkillをしない。worker wall 60秒、取得済みの既存停止確認期限・観測鮮度を維持。worker退出確認を起点に元の30秒内で2.5秒以上間隔の回復3点、RAM/commit余裕各16 GiB以上、Dedicated/Shared各baseline +128 MiB以内、P-MODE・boot、最終presenceと両イベントを確認。正常時と同じ合格基準で回復を評価し、回復成立でも切断のrun判定はHOLD。退出未確認、必須観測の喪失、期限超過は回復未確認として終了し、根拠と取得済みlockを保全する。真の内部EOFで観測経路を失った場合は取得できた証跡だけを保存する。
- **終了**　回復が成立／欠測のどちらでも、生存observerを有界に閉じ、GPU hostの起動時と同じ固定状態・boot・保護タスク待機の終了監査およびhandle解放を保存する。監査不能は接続HOLD。通常時も両outcome・lockの整合で判定する。R1が正常でadmission lockを既に解除した後に終了監査で異常になった場合は、残る接続lockを保全する。再接続後の読取りはR1 `recover`、接続outcomeと `lock-release-hold.json`、raw、PID/FILETIME、残留、メモリ・P-MODE・イベント差分を照合。欠落outcomeは未確定として扱う。
- **変更が必要な箇所**　Bの入口は現行 `live/Invoke-PpConnection.ps1:13–27`。Bで閲覧SSHの区分を採る運用は承認文書・起動手順を変更。Aまたは生存observerによるHOLD後postflightを追加する場合は `live/connect.py:66–114,436–504,530–620` で停止通知・start封鎖・継続観測・結果集約、`r1/supervisor.py:82–121,195–275` と `r1/run_pp.py:347–395,491–639` で不可逆HOLDと有界の回復証跡を別管理する。Aの準備・起動／stop専用通知の接続点は固定入口と `live/transport.py:116–130,263–269` の既存制御pipeを基準にレビュー。観測源と保護タスクの実装、R9、DLL採取は今回の変更対象外。

**チェックポイント2**　停止契約、期限、変更候補を保存済み。Windowsプロセス寿命と外側通知の成立は未確認。次は現行Gate・connector・recoverを使う試験。

## 3. オフライン試験結果

Python 3.14.4。現行ソース8件をR4のSHA256SUMSと照合し、`Gate`、`run_pp.apply_frame`、`connect.drive_loop`、`run_connection`、`shutdown_gpu_host` の不在分岐、およびR1 CLIの `recover` を呼び出した。Gateへは合成観測と退出を入力。ファイル側は一時rootで実際のreserve、lock、排他outcome書込みを使用し、監督プロセスとその終了結果、正常なobserver結果を模擬した。Windowsの親・pipe・所有handle、native RAMの終了同期、GPU hostの実終了監査、途中クラッシュ時の耐久性は未実証。

| 試験 | 現行判定 |
| --- | --- |
| 正常終了と回復 | 合成3点・PASS。正常な接続監査fixtureでは両lock解除、接続outcome保存。 |
| worker実行中の制御切断と、ラッチ後の退出 | stopをラッチ。Gateのrunningは退出確認待ち。実際のconnectorループはstop行からmonitor_stopを送ってstdinを閉じる。合成退出でpostへ遷移し、停止から退出まで1 ms（合成時刻）。 |
| 切断継続中に回復供給が可能 | 現行EOF経路は最初のpost tickでHOLD、0点。設計期待は外側制御が失効しても**内部観測pipeが生きる**場合に当初の回復窓内で3点を保存しHOLDを維持。物理的に内部EOFが続く場合は観測不能のHOLD。 |
| 回復不足／欠測／期限 | 2点でfinish相当の判定はHOLD。GPU未更新は鮮度でHOLD。RAM不足が続き、その他の鮮度を満たしても30,000 msでHOLD。 |
| ラッチ後のstartおよびPASS | 起動前の切断ラッチ後はstart拒否。pipe生存を単独で模擬した対照では、停止後に3点成立、退出コード0・worker監査成功の入力を与えてもGateはHOLD。 |
| lock保全とoutcome欠落 | R1 HOLDとR1 outcome欠落はいずれも接続HOLDで両lock保全。欠落時の `recover` は `in_progress_or_unconfirmed` を返し、CLI終了0を成功扱いできないことを確認。 |
| observer喪失と終了監査不能 | observer停止で `required monitor stopped` をラッチ。GPU host不在の実際の監査分岐から接続HOLD。R1正常終了済みのfixtureでは接続lockを保全。 |
| 手動補完 | 別ファイルに合成結果を書いてから実 `recover` を呼び、元の両outcomeと両lockがバイト単位で一致。元HOLDと同一run再起動拒否を確認。 |

`python3 -B test_recovery.py` は終了0（15件、現行期待との差0）。`python3 -B test_recovery.py --check-design` は終了1（将来期待との差1）。同じ合成観測源の供給能力を、現行のEOF経路と外側失効を分離する設計で比較した差分。試験のために現行ソースや期待判定は変更していない。[現行ログ](current-results.jsonl)、[設計比較ログ](design-comparison.jsonl)。

**チェックポイント3**　試験コード・fixture・ログを保存済み。実切断挙動は未確認。次は実装担当者への最小試験・承認条件の引き継ぎ。

## 4. 実装・実機試験への引き継ぎ

1. **運用判断**　Bは、既存通常権限対話セッションでの起動、固定PS/Python親の維持、SSH閲覧切断と制御喪失の区分、回復欠測時の保全を運用者が個別承認する。ローカルで正当にログオンできなければBを保留。Aは単発許可・有界失効の設計、実接続の寿命と試験範囲を承認する。どちらもR4実機の新規run ID、capsule/config pin、同boot・ハードウェア・P-MODE/Update・最新admission、両イベント差分と未処置事象、実効閉包に別の開始承認が必要。
2. **回帰**　変更したファイルに限り既存試験と本15件を再実行。独立経路では失効前／開始直前／実行中／回復中の切断、再接続した古い許可、先行するstop、window deadline、両outcomeの書込み失敗とlock非解除を確認。observer喪失で欠測を成功扱いしない。正常時の既存回復・GPU host監査・DLL証跡採否を維持する。
3. **最小Windows無害worker試験**　別承認で、通常権限・隔離root・無害短命CPU worker・合成GPUのみを使用。正常単発は終了と3点回復、監査とlock解放を一度確認。Aはworker実行中の実SSH切断を一度行い、Windows側で通知または失効→不可逆ラッチ→所有handle signal→元の窓で3点と終了監査→両outcomeのHOLDとlock保全、残留や後続起動なしを記録。Bは閲覧SSHの実切断時にWindows側の単発が継続し、追加操作なしで結果を保存することを確認。Bの別隔離runでは実際の内部制御喪失を入れ、停止・HOLD・lockと回復または欠測を確認する。外側SSHの試験と内部EOFは別の結果として保存する。どの方式でも運用者が手動再接続し、回収時に元の結果を変更しないことを確認する。
4. **再利用とDLL**　R10A-R2は無害CPUの既存stop/fallback実証、R3BのB3-2は同boot・固定ソース・機器bindingの通常観測／回復・監査の証拠として継承する。B3-2を一律に反復しない。正常CPUケースにDLL observerの完備正例を同居させることは可能。module gateを迂回するqualificationモードのPASSでDLLゲート通過を立証できない。短命欠測・誤同一性などのDLL負例と制御切断は別runにし、HOLD理由の相互隠蔽を避ける。固定R9での実効閉包とteardown境界はR4-DLL-DESIGNのゲートを引き継ぐ。
5. **BACKLOG**　複製前の監督消失に対応する汎用監督、複数process同時喪失への自律復旧、サービス化・常設daemon・新規タスク、汎用遠隔管理。今回の単発の停止・回復・証跡ゲートで必要な欠落は残したまま起動しない。

**完了チェックポイント**　設計・オフライン試験15件・比較ログを保存済み。成果物は本報告、[試験コード](test_recovery.py)、[合成fixture](fixtures.json)、上記2本のJSONL。未実施は製品側変更とWindowsの無害worker・実切断試験。再開は手順1の運用判断から。SSH/SCP、Windows操作、GPU・PP-A0起動、EXEビルド、既存ソース変更、製品側実装、push、権限変更、子プロセス起動は実施していない。週次利用枠の枯渇による中断は保存時点まで発生せず、通常終了。R4はHOLD。
