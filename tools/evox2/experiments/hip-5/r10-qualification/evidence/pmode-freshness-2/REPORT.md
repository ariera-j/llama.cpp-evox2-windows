# PMODE-FRESHNESS-2 Windows実機適格化

**限定修正の適格化PASS。運用者が指定2ファイルを正式採用。** GPUなしの試験は同一秒の境界経路と、補足試験の実connectorによるadmission／通常周期・終了監査を合わせて確認した。先行2セッションのハーネスHOLDは維持。正式用途に必要な現boot B3-2資格は修正後候補で再取得した。本成果はHIP-5C-2B-R4の正式PP計測に先行して保全する。

## 固定入力・適用範囲

GitHub main `b22116588463ac76ea1238bfc5cfa5ba7a162802`、tree `819ddb538288fdcd4434410402f49893efe3889a`。実機origin/mainも一致。R3レビューZIP `733babd6c0f448da90907ef2562c4ea95a3f9305142e4c37d446e00a6e6a9555`、PMODE-FRESHNESS-1 ZIP `64f964f55a611180a24961b46d7283f15f01db7603b4dd83dc14bc00f3e452e3` のCRCと全内部SHA-256を照合。PMODE-FRESHNESS-1の既存回帰16件、実Python 2件、シミュレーション11件、静的検証2件のPASS証跡を再利用した。

レビュー済みパッチを手元の旧固定ファイルへ適用し、提供された修正後の2バイト列と一致。新規隔離候補 `C:\llama-build\automation\d53pmf2\candidate-source` の30件を実機で照合し、以下の2件のみ差分を確認した。

| ファイル | 旧SHA-256 | 新SHA-256 |
|---|---|---|
| connect.py | `9c29ef3e886136d9b00d9f5b36b7e64475dd2e66a7af9e7840012d9de6594f12` | `7143dc7af6d76cb78226f24b048c2a45b1405d05689664756ce68ce2c1e3b875` |
| PModeTaskObservation.ps1 | `da8cdd613235f153fa823d70f0deb4fe69913f16f6ca7c9163a12ab910f8f8fd` | `8b21eb37e8483447f7c6ef3a3d51b1fd6cc4b7c8878c15af505be02d7da92b32` |

Windows PowerShell 5.1.26100.10248の構文解析エラー0、UTF-8 BOMあり、予約変数 `$input` 0。無変更の固定53ファイルを再照合。既存observerで保護済みreader/libraryのpin、タスク定義・DACL、Ready・0 instance、boot、direct WMI OpenResult 5を検証。保護済みタスクおよびProgram Files上のファイルを変更していない。

## 実機の開始条件

boot 74315、FILETIME 134414579665000000、LUID `luid_0x00000000_0x0000d880`、PCI `0000:c5:00.0`。R1/R3の旧HOLDはread-only recoverで両lockの旧run帰属を確認し、原本58件／51件の比較と残存PID確認が成立。R3正式PASSの20サンプルを保全。

System 74533／Application 48947以降の差分はApplication 41件。既存EventAuditで固定台帳一致WER 39件、Security-SPP許可2件。WER39件の今回の個別処置を承認し、System 74533／Application 48988へ拘束。全試験後も同一カーソル。イベント規則は無変更。

## GPUなしの実測

既存のWindows observer、PowerShellタスク、Python transportとadapterを使用。試験ハーネスは新規の試験用ファイルとして配置し、candidate-source外に保管。GPU-hostは既存の読み取り専用PDH観測。Phase BのPP-A0 worker起動0、GPU probe起動0。

| 経路 | request→response ms | capture→end ms | 境界待機 ms | Method 2処理 ms | Ready待ち ms | 要求間隔 ms |
|---|---:|---:|---:|---:|---:|---:|
| 同一秒試験の第1要求 | 558 | 551 | 0 | 521.4548 | 14.9206 | — |
| 同一秒試験の直後の要求 | 1,013 | 1,011 | 467.8884 | 436.6152 | 97.6245 | 563 |
| 補足のadmission-refresh | 540 | 536 | 0 | 507.4018 | 13.9848 | — |
| 補足の初回周期poll | 460 | 459 | 0 | 455.6594 | 1.4558 | 1,401 |

境界要求でLastRunTimeは21:24:18→21:24:19へ厳密に増加し、CapturedAt、state.jsonの鮮度、Method 2／Performanceが成立。実connectorのadmission-refresh完了直後のpollには残り850 msあり、要求の即時再発行なし。次回の要求は1,401 ms後、capture間隔1,400 ms、境界待機0。各要求の往復と観測区間は2,500 ms以内、各試験内のcapture間隔は4,500 ms未満。補足試験はGPU-host／P-MODE両終了監査、observer全終了、タスクReady・0 instance、イベント増分0。実workerのleaseと回復はPhase Bで実行せず、既存契約を維持した。

初回セッションは試験ハーネスがready応答を順に消費し、presenceのキュー滞留289 msが既存250 ms制限を超えたためsample要求0でHOLD。承認済みの次のセッションで同一秒経路の2観測は成功したが、ハーネスの待機中にGPU-host資源監視を呼び出さず、後続のadmission前にHOLD。途中で確認した更新プロセスの終了およびカーソル一致を待った。追加承認を得た補足試験は、未確認のadmission／通常周期に限定した2観測と終了監査でPASSした。候補ソース、期限、判定は3セッションを通じて変更していない。HOLDを含む各セッションを個別に保存した。

## Phase C・採用

旧B3-2は変更対象のP-MODE観測経路を使用していたため、同じbootであっても修正後候補の証跡としては流用しなかった。運用者承認のうえ、Phase B終了後に固定read-only probe 3起動でB3-2を再取得。回復2.532／5.058／7.573秒、GPU-host／P-MODE終了監査PASS、イベント増分0、終了カーソル74533／48988。read-only probeとランタイムの変更なし。

運用者は「2ファイルの正式採用とR4正式checkを承認する」と回答。R4の新規configではこの2つのsource pinと、修正後候補・現boot資格証跡へのパスおよび実行固有情報を拘束する。正式GPUワーカーの起動はR4の個別承認。PP-A0のEXE・DLL・memory plan・commit上限は維持する。

GitHubへのcommit/push、ビルド、保護先・ACLへの変更、2C着手は行っていない。
