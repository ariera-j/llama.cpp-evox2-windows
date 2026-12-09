# HIP-5B-3B-R11D-1-R1

**PASS。** 終端公開競合を解消し、Windows の無害 CPU 正常単発1回と対象制御 SSH の実切断1回を確認した。実切断試験は PASS、切断元 run の正式結果は HOLD。R11D-1 の無害 loader／内部 census の PASS を当該無害 fixture に再利用する。

## 固定入力と機体

- GitHub main `a111fd7d32ad23ac30c894899e129a31c4744535`、tree `76b7231717e4db91ef59f39fce01cf3a322cc2ae`。リモート clone の作業ツリーはクリーン。
- R11D-1 ZIP は 530,063 B、mode 0640、SHA-256 `a0dba99f66ff0ff9d24ac79e5e316f36a856ff999fc035a4c10dada35999ecbc`。CRC、内部 SHA 263件を照合した。ZIP 内の内訳は SHA256SUMS 対象263件、SHA256SUMS 自身1件、ディレクトリ32件。
- boot 73110、FILETIME `134412887985000000`、OS 26300.10248、Radeon 8060S、driver 32.0.32029.2010。LUID `luid_0x00000000_0x0000d704` と UMA 96 GiB は同 boot の保存済み DXGI 証跡を参照。今回の再取得は OS・boot・ドライバーの読取りと EXE の静的照合。
- R11C EXE 162,304 B、SHA-256 `b7f6ccbc41768f389a1b63da0bc92e1da7a051c402d373a9e1448723c9196ff5`。R9 EXE 147,456 B、SHA-256 `7e8c7edd01d5311a84f617703a23bd56dcd2d6ef0a734baab6e897d25fc86758`。作業前後一致。

## 終端契約と承認

運用者は以下の制御終了境界、無害 CPU 正常単発1回、実 SSH 切断1回をそれぞれ承認した。boot 条件が一致した過去の CPU 限定イベント処置を再利用した。起動直前に増えた System 73308（Kernel-General 16、Microsoft Store settings.dat のアクセス履歴更新）は個別承認を取得し、開始カーソルを更新した。Application 48166–48169 は既存分類器の許容条件に原文一致した。

1. R1 の deferred candidate、worker 退出、回復、イベント・observer 終了監査を確認し、両 lock の所有を照合する。
2. 最終有効 lease の run ID・generation・seq・発行 tick・deadline を固定する。QPC 由来の整数 ms で開始・終了を記録し、`outcome.candidate.json` を排他的に公開する。
3. 候補公開直後の revoke 読取りを完了する。公開開始、終了、確認完了がすべて固定 deadline 未満であることを必須とする。この区間の renew は期限を延長できない。
4. 候補の SHA-256・ファイル identity・run ID・固定 lease・時刻を `terminal-confirmation.json` に記録する。fsync 済みのファイルを排他的に公開し、読み戻しを照合してから admission、connection の順に lock を解放する。
5. connector・launcher・recover は同じ判定を使用する。候補だけ、証跡破損、期限超過、保存失敗は HOLD。確定後の解放不全は `lock-release-hold.json` または残存 lock で検知する。旧 HOLD の recover は読取り専用。

制御有効性を要求する境界は候補公開後の revoke 観測まで。確定証跡の保存は、その時点の事実を確定する後続処理なので固定 deadline をまたげる。revoke ファイルの最終観測後に届いた失効通知は認定済みの境界を取り消さない。観測時点で Windows に届いていない切断通知はこの方式では判別できない。Windows QPC の同一時計内で所要時間を算出した。ThinkPad の SIGTERM UTC と Windows の UTC には差があるため、両機の UTC から片道時間を算出していない。

## 差分とオフライン検証

- R11D-1 からの候補差分は `connect.py`、`external_lease.py`、`run_pp.py`、`Invoke-PpConnection.ps1`。Win32 ACK 読取り、PowerShell 5.1 NullString、195秒 driver、既存の安全閾値・回復窓は維持した。
- 旧コードは最終 poll 5099、期限 5100、公開直前 5100、lease 無効でも PASS 公開、両 lock 解放、recover PASS。修正版の同条件は候補のみ、確定証跡なし、正式 HOLD、両 lock 保全、recover HOLD。旧テスト・旧 JSON はバイト不変で同梱した。
- 既存22件、追加12件、driver 有界回収1件、旧 DLL fixture 17件が通過。追加試験は候補公開をまたぐ失効、revoke 確認中の失効、時計取得失敗、renew 隠蔽、revoke、公開失敗、証跡欠落・破損・identity／hash 不一致、fsync 失敗、公開前クラッシュ、確定保存中の期限経過を検証した。既存22件で結果回収切断、各 lock 解放失敗・部分解放・元 HOLD 不変も確認した。
- 旧 fixture の直接 PASS 形式を使う R11A 42/43、R11B 18/19、R11C 10/11 は R11D-1 の既知差と一致。旧 RECOVERY-DESIGN は旧 normal clean-up の期待と旧 recover 応答の assertion に同様に不一致。新契約の試験で実経路を確認した。
- 隔離 stage `C:\llama-build\automation\d53r11d1r1`。初期配置61ファイルの一致、PS 5.1.26100.10248 の BOM と AST 26件、Windows Python 3.14.9 の構文26件、候補正本の C# 5コンパイル単位を確認した。承認後の capsule／config 4件と最終読取り専用 checker 1件は個別ハッシュ照合し、最終62ファイルの照合表を保存した。初回の検査補助スクリプトで PS 5.1 の Python -c 引用符が落ちたため補助スクリプトを修正し、配置ハッシュから再検証した。

## CPU worker と実機試験

CPU 専用隔離コピーでは、fixture_upload に続く measure を12.5秒待機の開始前に flush する。wall は15秒。切断確認器は最初の ACK から独立した読取り専用接続を開始し、実際に読み込む journal を128 KiBに制限した（超過検知用に1 byte）。FileShare.ReadWrite、最大10回、各2.5秒、全体16秒。Windows 側の1回の確認は最長900 ms。PID／FILETIME、fixture_upload→measure、stop 未発火、未退出を再照合する。確認失敗時は stderr と終了コードを記録し、ACK 更新は別経路で継続する。

### 正常単発

- challenge／ACK 11回。launcher は job 内、独立 connector の breakaway 成功、Win32 error 0。無害 worker PID 18388／FILETIME 134412966598990525、1,589 ms で自然退出、exit 0。退出後 1,376／3,928／6,498 ms に回復3点。終了監査 tick 7870136。
- R1 candidate_pass、候補公開 QPC ms 7870225–7870226、revoke 確認 7870226、固定期限 7874718。期限内余裕4,492 ms。確定証跡と候補の生 SHA・identity を照合した。
- connector 正式 PASS、launcher exit 0、両 lock 解放、残留なし。Windows recover PASS、前後52ファイルのバイト不変と回収ハッシュ一致。

### 実 SSH 切断

watcher の第1回は measure を確認できず切断を保留し、stderr と exit 1 を保存した。第2回に PID 19080／FILETIME 134412967653999424、fixture_upload→measure、未退出、stop 未発火を確認した。ThinkPad ローカル UTC 2026-12-09T13:32:38.240680Z、対象の所有 SSH PID 69 に SIGTERM を1回送信した。SSH 子 exit 255、試験 driver exit 0。watcher の確認 Windows QPC は 7968278。

| Windows QPC ms | 事象 | 間隔 |
|---|---|---|
| 7968078 | 最終 seq 4 の challenge／有効 lease 発行。connector は 7968088 に受理 | 固定期限 7973078 |
| 7969106 | launcher が制御 stdin EOF を受けて書いた revoke を connector が観測。最終 seq は4のまま | lease 発行から1,028 ms |
| 7969107 | R1 が外側制御喪失を不可逆停止ラッチ | revoke 観測から1 ms |
| 7969144 | 所有 handle 経路で同一 worker の終了確認、exit 1 | ラッチから37 ms |
| 7970010／7972567／7975113 | 既存30秒窓内の回復3点 | 退出から866／3,423／5,969 ms |
| 7975628 | R1 回復完了・イベント終了監査 | 退出から6,484 ms |

connector、R1、presence は切断後に回復を完了した。presence exit 0、39応答の診断に拒否・欠測なし。複製 handle 経路は退出済み worker を確認し、強制停止は不要だった。実機は revoke により固定期限より早く失効した。通知不達時の時刻満了ルートはオフライン試験で確認した。

元 run の connector と R1 は正式 HOLD、post_clean=true、両 lock 保全、残留なし。回収した実機保存フレームを Windows メモリ内で再生して失効後 renew を拒否した。同じ実機 run-root で別 run ID が lock により拒否され、取得処理に到達しないことを読取り専用 checker で確認した。recover 前後53ファイルは一致し、回収ハッシュも一致。旧 HOLD 2 run の全4 lock の作業前後の SHA-256 は一致した。

## 残留・資源・引継ぎ

- 正常／切断の launcher 起動時 Private／WS／handles は 80,994,304 B／103,505,920 B／683、81,235,968 B／103,743,488 B／683。launcher は起動時の1点。他プロセスのピークは `evidence/*-runtime/memory.json`。前後の対象 PID、競合、named event に残留なし。
- 最終 System 73308、Application 48169。boot 維持、更新待ちなし、空き RAM 25,273,278,464 B、commit 9,179,955,200 B、commit limit 137,060,225,024 B。
- 実験用 control token と challenge nonce は配布用 JSON から除外。候補生バイトは実機と workspace 内の private-runtime に保全し、表示用コピーを同梱した。生 SHA は確定証跡・Windows recover のファイル一覧・回収照合の3箇所で一致した。
- GPU 用 DLL 閉包、固定 PP-A0 の内部 census、GPU 演算、性能は未実証。R11D-2 のレビューと計画に進める。GPU 実機適格化には boot とイベントの再確認、画面確認、P-MODE／idle PDH、実効 DLL pin、次工程の運用者個別承認が必要。R11D-2、GPU probe、small-2-valid、HIP-5C の起動は各0回。GitHub push 0回。
