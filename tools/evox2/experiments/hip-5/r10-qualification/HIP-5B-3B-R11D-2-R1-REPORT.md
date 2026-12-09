# HIP-5B-3B-R11D-2-R1

**総合 HOLD。GPU なし host-task 診断は HOLD。R11D-2A の B3-2 再試行と R11D-2B の small-2-valid は未開始。HIP-5C-1 は開始不可。**

運用者の画面確認と個別承認後、GPU なし診断を1 runだけ実施した。初回サンプルで1,000 ms条件を超えたため既存診断が停止し、取得は1点で終了した。read-only GPU probe と PP-A0 の起動はともに0回。

## 固定入力・再開条件

- GitHub main `a111fd7d32ad23ac30c894899e129a31c4744535`、tree `76b7231717e4db91ef59f39fce01cf3a322cc2ae`。実機 clone の作業ツリーはクリーン。
- R11D-2 ZIP 294,934 B、SHA-256 `d9a6f36021807d47a674501006b3520255bf2d9dd70e811eb3ee1895a115c802`。CRC と内部116件のハッシュを照合。
- Windows 26300.10248、boot 73110、FILETIME 134412887985000000、Radeon 8060S、LUID `luid_0x00000000_0x0000d704`。同 boot の SetupAPI PCI 0000:c5:00.0、driver 32.0.32029.2010、UMA 96 GiB の照合を再利用した。LUID は現時点の DXGI で一致を確認した。
- 前回の348 pin の照合を基準とし、保護対象の321件でファイル identity・SHA-256 が一致。新規隔離診断コピーを含む今回の377 pin は事前・事後で一致。固定 EXE、R11C runtime 261件、正式 candidate-source を保全した。旧 CPU HOLD 3 run の全6 lock と前回 B3-2 の元 host stdout・QPC ログも SHA-256 一致。
- 同 boot・同対象・同契約に限って過去のイベント処置の照合を再利用。System 73308／Application 48169 から事前・事後とも新規イベント0件。事前の空き RAM 25,254,486,016 B、commit 9,219,452,928 B。事後の空き RAM 25,250,996,224 B、commit 9,230,565,376 B、commit 上限137,060,225,024 B。事前・事後とも競合、残留、named event、更新保留キーなし。wuauserv は Running、MoUsoCoreWorker は今回の事前・事後採取に現れなかった。運用者は Performance と、インストール中・インストール待ち・再起動待ちがないことを実機画面で確認した。
- 前回 B3-2 の終了時固定監査は未成立のまま。今回の診断は別 root `C:\llama-build\automation\d53r11d2r1\diag` を使用し、host-task.py の期待 boot FILETIME と RecordID だけを変更した。案A、GPU host、P-MODE、native PDH、運用閾値は維持した。

## GPU なし host-task の実機結果

起動時固定監査は PASS（396 ms）。通常権限の直接 Method 2 は既知の Win32 error 5（123.4456 ms）。ready 応答1,437 ms（起動期限5,000 ms）。native PDH の compile／open は106／115 ms。

| 初回サンプルの項目 | 今回 | 判定条件 |
|---|---:|---|
| タスク要求→新規ファイル受理 | 1,037.3035 ms | 内訳 |
| P-MODE 呼出全体 | 1,055.926 ms | 内訳 |
| タスク終了確認 | 23.96 ms | Ready・0 instance・result 0 |
| native PDH 幅 | 4 ms | 内訳 |
| host 合成幅 | 1,125 ms | 上限1,000 ms・超過 |
| 要求→応答受信 | 1,132 ms | 1,000 ms未満・超過 |
| 受信後滞留 | 7 ms | 250 ms未満 |
| 検査時のフレーム鮮度 | 1,137 ms | 4,500 ms未満 |

サンプルの P-MODE は ScheduledTaskOnly、Method 2、Performance、direct_skipped。今回のタスクが作成した `state.json` を取得し、鮮度と Ready を確認した。7,500 ms は生ログ回収用。診断は1,000 msの正式条件で HOLD、exit 23。2点目と3点目は条件不成立により未取得。

診断の異常終了経路で GPU host は EOF を受け、終了時固定監査は未成立。ホスト PID 11500 は exit 1、元 handle の signal と解放、PID 不在を確認した。強制終了なし。既設タスクは Ready・0 instance・result 0、一時ファイルなし。管理メモリの観測ピークは GPU host Private 115,404,800 B／WS 141,701,120 B／694 handles、Python 診断 15,159,296 B／24,260,608 B／147 handles。ともに11点。

## 原因の範囲と再開判断

R11D-2 の遅着ではタスク要求→新規結果1,047.3044 ms（前回のタスク実行から約1時間48分）。今回は前回の実行から14分25秒後でも1,037.3035 msを要し、native PDH は両試行とも4 ms。同期 P-MODE 取得だけで1,000 ms条件を超える事象を再確認した。コールド状態、キャッシュ、Windows Update 負荷の因果は未確定。

次工程でレビューすべき経路は既存設計の**案B**。GPU メモリ観測と P-MODE 取得を独立させ、GPU の1,000 ms条件と、P-MODE 側の鮮度・異常停止・終了監査をそれぞれ明示する設計。現行の毎観測契約からの差分には別工程の運用者承認と再適格化が必要。今回の追加診断・実装・サービス変更は0回。

B3-2 再試行の前提となる3点連続 PASS が未成立のため個別再承認の段階へ進んでいない。DXGI LOCAL 予算、HIP free、実効 probe DLL、GPU 回復3点は未取得。small-2-valid は前回の計画と予定 argv を保全し、正式 capsule/config・実 GPU 51,200点照合・内部 DLL census・終端確定証跡は未取得。R11C のビルド・静的検査と R11D-1/R1 の無害 loader、CPU worker、実SSH切断、終端契約の証跡は引き続き再利用できる。HIP-5C-1 は R11D-2 総合 PASS と別承認が必要。
