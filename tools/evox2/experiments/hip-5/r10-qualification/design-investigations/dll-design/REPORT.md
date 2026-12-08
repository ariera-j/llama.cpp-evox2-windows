# HIP-5B-3B-R10B-R4-DLL-DESIGN

## 固定入力・進捗

main `36183c2d5f2a368735282699fd9947bc354f57f4`、tree `a578136729691cd46feee96705f27ceb93dd08f5`。前回の [R4-AUDIT](../hip-5b-3b-r10b-r4-audit-20261208/REPORT.md) の照合を継承。固定入力をオフラインで再利用し、前回確認したZIP内72件に対応する `../hip-5b-3b-r10b-r4-20261208/verified-review/` を以下「R4」とする。保存済みAGENT-RULES.md:25–31、R4 evidence/RUNBOOK.md:97–105 と evidence/HIP-5B-3B-WINDOWS-PLAN.md:8–18 を参照。R9は `../hip-5b-3b-r9/`。週次開始残量は運用者申告の約3%。

## 1. small-2-valid の実効閉包

| 分類 | 固定入力に基づく採否設計 |
| --- | --- |
| 現行CORE 6件 | `ggml.dll`、`ggml-base.dll` はR9 EXEの通常import。`ggml-hip.dll` はR9の `ggml_backend_load` による動的ロードで、実効パスをworker自身も照合。後者の通常importが `amdhip64_7.dll` と `hipblas.dll`、hipblasの通常importが `rocblas.dll`。6件とも同一snapshotで必須。 |
| h3nの残り5件 | `amd_comgr.dll` と `rocm_kpack.dll` はamdhip64_7から、`rocsolver.dll` はhipblasから、`libhipblaslt.dll` はrocblasから、`origami.dll` はlibhipblasltからの通常import。保存済み通常importの推移閉包に基づき5件を同一snapshotの必須候補に確定する。各ファイルのAPIが今回の演算で呼ばれたことまではこの関係から判断できない。Windowsで固定パスの実ロードを確認するまで実機適格化は未完了。 |
| 配置 | h3n DLL全11件とdata 250件の事前pin照合を維持。DLLのファイル存在やdata一覧とは別に、検証窓でDLL11件の実効パスを照合する。データはmodule census対象外。 |
| 遅延import・その他の動的ロード | R9 EXEのPE Delay Import Directoryは0。保存済みamd_comgr証跡は `SHELL32.dll`、`ole32.dll` を遅延importとして記録。small-2-validでの必須性は未確定。既に別の通常importからロードされている可能性もあり、存在だけでamd_comgrの遅延呼出を証明できない。明示したggml-hip以外の動的ロードは静的証跡で網羅できていない。Windowsで現れた追加DLLの用途・由来を個別に確認し、未承認の対象DLLはHOLDにする。 |
| CRT | R9の通常import `MSVCP140.dll`、`VCRUNTIME140.dll`、およびh3n側の `VCRUNTIME140_1.dll` を必須。R9の `api-ms-win-crt-*` は論理契約名。承認するWindows build/bootの解決先を照合し、実ホスト（`ucrtbase.dll` が候補）の絶対パス、署名・由来、版、SHA-256を固定。契約名をそのままsnapshotのファイル必須名にしない。 |
| OpenMP | `ggml-base.dll` の通常import `libomp140.x86_64.dll` を必須。実際に解決するパス・由来・版・SHA-256は未確認。承認済み検索環境の実効解決とPE互換性をWindowsで確認し、同名代替を拒否する。 |
| OSの通常依存 | bcrypt、KERNEL32等のOS依存は採取したrawに記録し、固定OSでの基本依存として由来を確認。今回の限定ゲートには証跡から必要とされたCRT実ホストを含める。OS・ドライバの全ロード履歴と、通常import以外の必要性は未確定。 |

根拠は R9 `review/evidence/controller-pe-imports.txt:68–328`、`review/evidence/Build/exe-headers.stdout:65`、`review/stage/pp-source/gpu.cpp:62–86,195–201`、`input/r8/evidence/Build-final/ggml-base-imports.stdout:9–14` および `{ggml-hip,hipblas,amdhip64_7,rocblas,libhipblaslt,rocsolver,amd_comgr,rocm_kpack,origami}-dependents.stdout` の通常import節（各9行目以降、amd_comgrの遅延節30–33行）。R4 `candidate-source/r1/pp-a0/h3n-expected-runtime.tsv:2–12`、`evidence/HIP-5B-3B-R9-REPORT.md:9–12,26–28`。

承認configにbasename、正規絶対パス、ファイルIDを照合できる配置、由来（h3n pin／Windows buildとパッケージ／承認されたOpenMP配布元）、ファイル版または固定ビルドの識別子、サイズ、SHA-256を持たせる。候補表は実ファイルのpinを持たないため起動承認に使えない。開始前にファイルを解決・照合し、snapshotでは対象ごとに正規パスと重複なしを確認し、終了監査で変更や置換を検出する。h3nの既存11件pin・禁止パス検出・R1監査を維持する。ディスク上のハッシュは観測済み絶対パスの来歴であり、メモリ内バイトの測定ではない。照合期間中の置換を許さない配置条件とし、一致や来歴が確認できないときはHOLD。

**チェックポイント1**　閉包候補・確認区分を保存済み。未確認はWindows実効パス・pin・採取窓。作成済みは本報告。次は採取窓と終了競合の限定設計、続けて現行コードを呼ぶ合成試験。

## 2. 採取の限定設計

1. **adaptersとconfigの拡張。** 既存のh3n inventoryとfamily検査はそのまま使い、承認済みCRT・OpenMPの別の絶対パス表を同じsnapshotに対して照合する。OS側をh3n manifestの一部に見せない。欠けている対象があれば、そのsnapshot単体では未成立。別時点の行を結合しない。中心判定はconnector側に置き、R1では従来のh3n・worker照合を保ったまま、採用証拠の型とworker同一性、拡張閉包を確定した記録への参照を監査する。
2. **rawとの結合。** 既存の `modules.stdout` とtransport要求IDを使う。採用記録にrun ID、request/response ID、raw行の原バイトSHA-256、PID、Creation FILETIME、捕捉開始／終了QPC、要求／受信／採用時刻、窓の境界とその根拠、承認config SHA-256、照合済み絶対パス集合を保存する。raw行の保存と一意な対応が確認できた後に一度だけ `image_evidence` を送る。recovery後のR1監査で対応を照合し、欠落・重複・改変・保存失敗はHOLD。現在の `image_evidence` にrequest IDと捕捉時刻は残らない。R4 `candidate-source/live/transport.py:83–113,202–261`、`live/adapters.py:98–118`、`r1/run_pp.py:384–386,409–427`。
3. **窓の証明。** capture開始はR1がvalidateを読んだQPC以降に限定すれば、validateより後という保守的な下限になる。capture終了は同一QPC軸で証明できたteardown開始の保守的な下限より厳密に前とする。同じtickで順序が曖昧ならHOLD。teardownのstdoutがR1に届いた時刻は実際のteardownより遅れ得る。workerがまだ生存していてもfile_outputに進んでいることがある。固定R9のマーカーUTCに処理遅延込みの保証付きQPC対応はなく、現行の外部snapshotだけで上限は保証できない。固定R9を使う場合は、別途レビュー済みの観測で境界を証明できたsnapshotだけを採用する。有限の観測で上限を証明できなければ承認を保留する。現行の50 ms要求間隔と応答期限を縮めたり延ばしたりして、境界の証明の代わりにしない。R4 `live/connect.py:294–308,450–476`、`r1/supervisor.py:185–193`（candidate-source配下）、R9 `review/stage/pp-source/gpu.cpp:102–104,244–286`。
4. **退出とpipe順序。** worker_exitを見たら新規censusを停止。採取済みの同一ID応答が先行してqueueに入った場合や、列挙・生存確認が終了前に済み結果だけが遅れて届く場合を、既存応答期限以内の1件に限って受理候補にする。実際の採取を終了後に始めたケース、閾値／鮮度超過、未着・欠測、境界不明はHOLD。worker_exitは直ちに回復の起点として記録し、結果待ちで30秒の回復窓を延長しない。stopラッチや他の監視異常でのHOLDはこの競合処理で解除しない。connectorがfinishを送る前にimage gateを確定し、R1の監査でも再照合する。現行はjournalのworker_exit処理がmodule pollより先で、既にqueueにある証跡でもHOLDになる。R4 `live/connect.py:66–74,425–429,450–498`、`r1/supervisor.py:195–202,221–237`。
5. **process identity。** R1の元handleから得たPID・Creation FILETIME・親を基準とし、複製停止handleの照合は維持。observerは照合済みの対象handleを1回のcapture中保持し、PIDだけで再取得した後続結果へ乗り換えない。列挙前のFILETIME・固定プロセス名、列挙後の同一handleの生存状態を確認。既存列挙を使う場合はWindowsの無害fixtureでその同一性を実証し、保証できない場合は照合済みhandleに対する列挙に限って変更する。capture終了後の配信中に退出しても、採取中の生存と窓を証明できれば4の条件で判断する。R4 `candidate-source/live/Observe-PpPresence.ps1:67–87`、`r1/run_pp.py:161–192,409–427`、`r1/run_limits.py:162–205`。

**R9後継の代替案。** 外部観測で上限保証を確立できなければ、既存案のプロセス内censusを優先する。検証replay・readback・CPU照合の後、teardown宣言前に1回、現在プロセスの全moduleパス、PID／FILETIME、同一クロックの区間を確定。耐久保存に同期が必要な場合に限ってACKを有界で待ち、応答なしは監督でHOLDとし解放へ進む。計測されたdispatch・readback・CPU参照の区間には待ちを入れない。process wall・資源保持・回復開始時刻・観測負荷は比較対象になる。今回はEXE・監督・observerを変更しない。先行 `../hip-5b-3a-r1-20261206/review/LIVE-ADAPTER-DESIGN.md:24,46`。

**チェックポイント2**　限定設計と後継案を保存済み。未確認は固定R9のteardown境界の証明とWindows API挙動。次はfixtureと現行採否の実行、比較ログの保存。

## 3. オフライン試験結果

現行R4の `drive_loop`、`Connection.status`、`WindowsSources.poll` と `adapters.module_evidence` を元ソースから呼び出した。Python 3.14.4。読み込んだR4ソース・マニフェスト9件は保存済みSHA256SUMSと一致。モックは時刻、journal配信、プロセスとpipeの境界に限定。teardownのQPCは設計判定用の合成基準であり、現行のWindowsマーカーにその精度があることを示さない。 `ACCEPT` は現行connectorがmodule evidenceを1件送信したこと、`HOLD` はその送信なしでdriveが失敗理由を返したことを表す。run全体の判定、実Windows列挙・handle、transport内部・R1後段による最終監査は未実証。設計期待はfixtureに明記し、提案コードは実装していない。

| ケース | 現行の実測 | 限定設計の期待 |
| --- | --- | --- |
| 完備snapshot | ACCEPT | ACCEPT |
| CRT欠落／OpenMP欠落 | ACCEPT（各1件） | HOLD |
| h3n誤パス | HOLD | HOLD |
| OpenMP誤パス | ACCEPT | HOLD |
| 異なるPID／Creation FILETIME | HOLD（各1件） | HOLD |
| validate前 | HOLD | HOLD |
| teardown後／またぎ／終了がteardownと同じtick | ACCEPT（各1件） | HOLD |
| teardown境界の証跡なし | ACCEPT | HOLD |
| 退出記録より先にqueueにある完備応答／採取済みで配信だけが退出後 | HOLD（各1件、module poll 0） | ACCEPT。採取中生存、同一ID、窓、期限を証明できる場合に限る |
| 応答未完了で退出／observer自身がmissingを返す | HOLD（各1件） | HOLD |
| 異なる必須h3n DLLを欠いたsnapshot 2件（和集合なら完備） | HOLD。2件を個別処理 | HOLD |

- `python3 -B test_census.py` は終了0。現行の期待判定および失敗理由との不一致0/17。各ケースの送信済み `image_evidence`、理由、処理回数は [current-results.jsonl](current-results.jsonl)。
- `python3 -B test_census.py --check-design` は終了1。将来設計との不一致9/17を [design-comparison.jsonl](design-comparison.jsonl) に保全。内訳は受理すべきでない7件と、条件を満たせば受理すべき2件。既存コードや条件を調整して通過させていない。

## 4. 完了状態と次回再開位置

- **確認済み**　固定証跡による閉包、限定設計、17件の現行観測と9件の差分。
- **作成済み**　本報告、[test_census.py](test_census.py)、[fixtures.json](fixtures.json)、上記2つのJSONLログ。再実行はこのディレクトリから行い、ログの保全が必要なら新規ファイルへ出力する。
- **未確認**　合成パスに対応する実ファイルのpin、UCRTの実ホスト、実Windowsの列挙・同一性・処理時間、固定R9でのteardown境界の証明、今回の演算以外に依存する遅延／動的ロード。
- **次回**　別承認で無害なWindows workerを用い、元handleの同一性、採用rawとの対応、有限の要求応答、窓を計測する。固定R9で境界が証明できる根拠をレビューし、できなければ後継EXEのプロセス内証跡案へ戻す。R4の起動可否は引き続きHOLD。
- SSH/SCP、Windows操作、GPU・PP-A0、EXE変更・ビルド、既存ソース変更、push、権限変更、SSH切断対策の実装は実施していない。週次利用枠による中断は保存時点まで発生せず、ここで通常終了する。
