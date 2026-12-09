# HIP-5B-3B-R11D-2 現 boot GPU 適格化

**総合 HOLD。R11D-2A は HOLD、R11D-2B は開始条件未成立。** B3-2 の承認済み観測1 run は GPU host の初回サンプル応答期限で停止した。固定 read-only GPU probe と PP-A0 はともに起動0回。HIP-5C-1 は開始不可。

## 固定入力・配置

- GitHub main `a111fd7d32ad23ac30c894899e129a31c4744535`、tree `76b7231717e4db91ef59f39fce01cf3a322cc2ae`、Windows clone クリーン。
- 共有 R11D-1-R1、R11C、R3B、R4 ZIP の外側 SHA-256、CRC、内部ハッシュを照合。R11D-1-R1 外側は `350b2a9ac219835351cb3a300d3a5a239d3c809ebcc97bdccd4085b1ac58bd64`、内部ハッシュ218件。R4 は先行監査の固定 SHA-256 `ad0a7ca9c24b11c8994d224ff6074b8cc674b46fd52ea4707823e8d010ceef71` を採用。
- R11C EXE 162,304 B／SHA-256 `b7f6ccbc41768f389a1b63da0bc92e1da7a051c402d373a9e1448723c9196ff5`、R9 EXE 147,456 B／SHA-256 `7e8c7edd01d5311a84f617703a23bd56dcd2d6ef0a734baab6e897d25fc86758`。R11C runtime 261件、ビルド来歴、SDK ライブラリとコンパイラ、正式候補29件、R3B診断コピー、probe依存を含む348 pin を作業前後に同一 SHA と file identity で照合した。事後チェックで診断出力が新規に存在したため、診断コピーの列挙を固定ソース SHA 確認に切り替えた。正式候補・runtime の全件照合は維持した。
- 正式実行候補は `C:\llama-build\automation\d53r11d1r1\candidate-source`。先行 Windows PS 5.1 AST/BOM・C# 検査を byte 一致で再利用し、Python 構文は Windows 3.14.9 で再照合した。CPU overlay からのファイル混入なし。R3B 診断は `C:\llama-build\automation\d53r11d2\b3` に分離し、single-probe.py の期待 boot RecordID、FILETIME、LUID のみ更新した。
- 外側 lease、内部 census、確定証跡、両 lock を含む R11D-1-R1 正式候補の実装は同一。無害 CPU、loader、実 SSH 切断、故障注入22＋12件を再利用した。外部環境の driver 試験で1秒以内に PID ファイルを作れなかった事象は起動時間依存の試験課題として BACKLOG に残した。

## 現 boot・画面・イベント

Windows 26300.10248、boot RecordID 73110、FILETIME 134412887985000000。Radeon 8060S、PCI `0000:c5:00.0`、LUID `luid_0x00000000_0x0000d704`、driver 32.0.32029.2010、UMA 96 GiB（103,079,215,104 B）。現時点の SetupAPI で PCI 197/0/0、DXGI と WDDM で LUID 一致、WDDM 物理アダプター1を確認。HIP の gfx1151 と HIP free は前工程の証跡にあり、今回の live probe では未採取。

運用者は Performance と Windows Update のインストール中・待ち・再起動待ちなしを画面確認した。直前に wuauserv が Stopped から Running に変わったため観測を一時保留し、画面の再確認を取得した。開始直前と終了後に保留キー・競合プロセス・named event なし。System 73308／Application 48169 からの差分は試験前後とも0件。

GPU 観測に限定して、旧 System 72606–72608、同 boot の照合済み WER 318件・追加再掲39件、System 73289–73308、Application 48119–48124 の個別処置を承認された。47474 の原発生 FILETIME は未取得。B3-2 は別途、1 run・固定 read-only probe 最大3起動の承認を得た。

## R11D-2A の停止点

| 項目 | 実測 |
|---|---|
| WDDM 補助 | PCI・LUID・物理アダプター数の一致。元 handle signal・exit 0・解放 |
| GPU host 起動監査 | 監査 PASS。通常権限 Method 2 は既知の Win32 error 5。native PDH compile 105 ms／open 113 ms。ready 発行→受信1,481 ms（期限5,000 ms） |
| 初回 sample | 発行 tick 9118815。tick 9119823 で1000 ms期限の応答なしを検知。観測上の差は1,008 ms |
| 遅着した生フレーム | capture 9118818、end 9119957。合成幅1,139 ms（上限1,000 ms） |
| 定常 P-MODE | ScheduledTaskOnly、Method 2、Performance、direct skipped。タスク要求→新規結果1,047.304 ms、P-MODE 呼出全体1,066.213 ms |
| native PDH | capture→end 4 ms。遅着フレーム上の対象 LUID は Dedicated 401,616,896 B、Shared 68,739,072 B |
| 終了 | B3-2 driver exit 23。GPU host exit 1、presence exit 0。所有 handle による signal と解放を確認、強制終了なし |

時刻は同じ Windows QPC 軸。遅着フレームは診断にのみ採用した。DXGI LOCAL 予算／使用量、HIP free、実効 probe DLL、GPU 回復3点は実機未採取。WRITE_AGE 250 ms と鮮度4,500 ms の合否に到達する前に、1,000 ms 応答期限で停止した。GPU host は監査用 shutdown 応答を作る前に制御 EOF で閉じ、終了時固定監査は未成立。タスクは Ready・0 instance・result 0、一時ファイルなし。host、presence、WDDM 補助の対象 PID は終了後不在。終了後の空き RAM、commit、更新状態は after-b3-admission.json。

管理メモリの観測ピークは GPU host Private 110,960,640 B／WS 136,478,720 B／692 handles、presence 88,297,472 B／109,391,872 B／652 handles。診断 Python のピークは既存出力にない。旧 CPU HOLD 3 run の全6 lock を SHA-256 照合し、保全を確認。2A で PP-A0 用 lock は取得していない。

## R11D-2B と引継ぎ

- 事前配置 pin は h3n CORE 6、残り5、runtime データ250、System32 の CRT 3・UCRT 実ホスト候補・OpenMP に分けて保全した。CRT/UCRT/OpenMP のパス・版・サイズ・ハッシュと現在の identity は固定資料と Windows pin 表で確認。System32 候補を実効閉包として承認する工程は未到達。COMGR の通常 import と SHELL32/ole32 の条件付き遅延依存を区別し、実効 DLL の結論は将来の内部 census で判定する。
- R4 由来の `small-2-valid` は seed 1、T=2、E=32、1 op、device 504,684,960 B、host 202,461,096 B、計707,146,056 B。計画、fixture 指紋、予定 argv を検証し、非実行形式の checkpoint に保全した。全51,200点の CPU 照合に用いる許容差は固定実装の `1e-7 + (nu/(1-nu)) * sum_abs`（`nu=2*k*2^-24`）。配置観測値、数値結果、実 GPU 用内部 census、確定証跡、lease 余裕、PP-A0 の回復・lock 解放は未取得。正式 capsule/config と run_pp.py check は2A通過後に行う。
- 今回は再試行0回。再開には、既存の1,000 ms条件下で現 boot の P-MODE/PDH 経路が成立する根拠と運用者の再承認が必要。方式変更を要する場合は既存案Bの別工程レビューを先行する。故意の実 GPU 切断、R9起動、EXE再ビルド・再配置、HIP-5C性能測定、GitHub push は各0回。
