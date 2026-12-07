# HIP-5B-3B-R10A 結果

**HOLD。R10B開始不可。** R8のABI照合はR9ビルドで除去され、調査したPP-A0 live候補にも入っていない。R8の根本原因は未確定。現bootではPowerShellを対象とするRADARは対象検索で0件だったが、TiWorker.exeのRADARを1件確認した。関連WER監査は部分確認にとどまり、現bootで採用するWindows live監視・停止・回復の一体経路にも未適格の区間がある。R10A-3のCPU子は起動せず、R10BとHIP-5Cには移行しなかった。

## 固定入力と起動後の状態

| 項目 | 結果 |
|---|---|
| GitHub main / Tree | `3f935bb03cc61185d324e652bee805c72b84543c` / `2ff591759a3b48270097efaad5462db2c832f97c`。別cloneのGit objectと作業後のGitHub mainを確認 |
| EVO-X2既存clone | `a8b8a6ffd4e74f50de9d9a1704c47f38c3f959`、porcelain空 |
| 固定EXE | `C:\llama-build\automation\d53r9c\runtime\evox2-pp-a0.exe`、147,456 B、`7e8c7edd01d5311a84f617703a23bd56dcd2d6ef0a734baab6e897d25fc86758`。非リパースのファイル |
| R9の保存済みビルド | 6,070.7946 ms。PE32+ x64、直接HIP importなし。実効DLL・実機動作・性能の確認は別工程 |
| Windows / boot | Professional 26H2、26300.10075、PS 5.1.26100.10068。Kernel-General 12、Record 72183、2026-12-07 20:32:30.500 JST |
| GPU / UMA | SetupAPIとアクティブなレジストリキーで Radeon 8060S / `32.0.32029.2010` / 96 GiB。GPU実行やGPU probeによるbinding、予算・回復測定は行っていない |
| P-MODE | 既設保護タスクを引数なしで照会し、新規の結果を確認。Performance、Method 2、21:20:17 JST |
| Available RAM | 24,137,216,000 B（22.48 GiB）。総物理RAM 33,981,009,920 B |
| Commit | 使用10,008,190,976 B（9.32 GiB）、上限137,060,225,024 B、余裕127,052,034,048 B（118.33 GiB）。RAMとcommit余裕は各16 GiBの事前床を通過。予定run固有のmemory chargeとGPU予算の判定は未実施 |
| 残留 | 175プロセスのスナップショットで対象パターンに一致したのは診断PowerShell自身のみ。旧PID 5404・10508を含む指定PIDなし、既知run-rootのadmission/connection lockなし、既知のnamed eventなし（現在のセッションからの列挙範囲）。PID 6604は別接続の追跡時に不在 |
| イベントカーソル | System 72383 / Application 47397（preflight時） |
| Defender | Windows Updateの手動確認時に更新されたとの運用者報告。Operational 9086/9087、20:36:52.947 JST、定義 `1.463.626.0 → 1.463.649.0`、エンジン `1.1.26100.4`。System 72367–72369はKB2267602の44/43/19。別のKB5132057には取得範囲で44（ダウンロード開始）の記録あり。設定変更なし |

Applicationの広い取得は上限16件、WERの絞り込み第1回も上限8件に達し、全件評価は未完了。追加で現bootのWER 1001を `RADAR_PRE_LEAK_64` に絞り、Application 47376（20:47:45.123 JST、P1 `TiWorker.exe`）の1件を取得した。発生時点・報告元・実際の対象PIDの対応と、更新との因果関係は未確定。対象名を絞ったApplication 1000/1002/1026は0件。Systemの限定検索の7件はサービス、Firewall、BitLockerの記録で、検索範囲にGPUリセット、WHEA、BugCheck、Resource Exhaustionの該当記録はなかった。旧イベント47202に `StorePath=NULL` と一時添付名はあるが、WERアーカイブと詳細メモリは未取得。現bootの一連のイベントを旧R9承認で除外しない。 [preflight](evidence/preflight.json) · [追加監査](evidence/followup.json) · [現bootのRADAR](evidence/radar-after-boot.json)

## R8の一次証跡

- `build-final.json` に `ssh -n` と Windows PowerShell 5.1 の `-NonInteractive -File`、stdin 0 B、230秒のコントローラー期限とSSHローカル終了ステータス124。Windows側の最終exitは未記録。
- PID 5404のCreation FILETIME `134410381228701617` は 22:42:02.870 JST。スクリプトのstartは22:42:03.074 JST。最後の子ログは `rocsolver-dependents`、dumpbin PID 2308、22:42:07.425 JSTにexit 0。22:46:32.976 JSTの非CIMスナップショットで、PID 5404、親10508、再列挙でも同一PID、子の記録0件、ABI集計・dry-run・コンパイル・リンクのログおよびEXEなし。ABI節のどの命令に達したかは未計測。
- Application 47202は22:42:46.646 JST、WER EventID 1001、`RADAR_PRE_LEAK_64`、P1 `powershell.exe`。XMLのExecution PID 10940はイベントの実行コンテキスト。RADAR対象PID、採取時のプロセスメモリ、PID 5404との同一性は未確定。R9でこの記録をR8の確認済み履歴として扱う運用者承認がある。
- 運用者のTask Manager観測と手動終了後のシステムメモリ13%は累積報告の§5.2に保存されている。PID 5404の累積CPU 4,139.40625秒とTask ManagerでのPIDの指名は引き継ぎ情報。選択したR8/R9の原記録にCPU計測値・採取時刻・PID別メモリ系列がないため独立確認できなかった。CPU値が正しければ、長時間の能動的CPU消費を示唆する。累積CPUは複数スレッドの合計であり、壁時計時間や発生区間は算出できない。

[停止後の状態](evidence/R8/evidence/build-status.stdout) · [SSH期限](evidence/R8/evidence/build-final.json) · [最終dumpbin](evidence/R8/evidence/Build-final/rocsolver-dependents-process.json) · [R9の履歴承認](evidence/R9/evidence/wer-review.json)

## 静的調査

| 候補 | 根拠と確からしさ | 現経路への影響 |
|---|---|---|
| ABI正規表現と再読込 | **停止箇所の優先候補**。R8 `build-final.ps1:140–162`。39 API × 最大2所有元候補。各反復で `[regex]::Escape` したシンボルを `$lex` に入れ、`Get-Content -Raw` で `$exp` と `$lib` にファイル全体を文字列として読み込む。保存サイズはggml exports/lib 1,442/1,859 B、ggml-base 35,148/50,730 B。両所有元を39回読んだ場合の延べファイル入力は3,477,981 B。78回のexports検索、成立時だけ最大78回のlib検索。所有元不在で例外、成功で次のAPI。 | R9はpinした7,685 BのB5 JSONの件数・由来を確認し、反復マッチを削除。PP-A0候補launch・observer・stopに同じABI処理はない。R9に残る固定のバージョン・PE/import照合はビルド時のみ |
| 正規表現の走査と割当 | `-match` は今回スカラーで真偽値を返し、一致時に `$Matches` を更新する。配列なら一致した要素を列挙し中間結果を作るが、今回のABI入力には該当しない。両パターンの先頭 `\s+` は改行を含み、失敗した候補で探索の開始位置と空白の割当を試し直し得る。`\s*` と複数行の `$` は行をまたぐ空白の消費と巻き戻しを許す。シンボルは適切にエスケープされておりメタ文字注入の根拠なし。regexタイムアウト・スキャン量上限の明示なし。連続空白や欠落シンボルの影響、CPU/memory内部挙動は未実測。保存入力の規模と有限反復だけでは4,139秒やメモリ急増を説明できない。 | 旧B6を計測経路から外す。将来必要ならオフラインで上限付き検証し、静的B5の行単位照合を参照 |
| stdin EOF待ち・pipeの継承 | **R3に有力、R8の直接原因として低い**。Opus報告§0/§3では `ReadToEnd` に依存する本文受信が主候補。R4は1行 `ReadLine` に移行、R5以降のSCP＋`-File` は本文をstdinから受け取らない。R8は既にdumpbinまで実行。単純なEOF待ち単独は高い累積CPUの説明として弱い。継承handleや別PowerShellは当時の全期間の証跡不足で未排除。 | live observerの要求/応答は別の私有pipe。外側SSH切断でリモート停止を仮定できない |
| 子のタイムアウトと親の残留 | **残留の仕組みは確認済み**。R8の `Native` は `Start-Process` でstdout/stderrをファイルに分離、元handleで期限付きWait、タイムアウトで当該子にKill、確認、finallyでDispose。親PowerShellのABI節にその期限はかからず、外側SSHがタイムアウトしても親が残った。R9のマーカーは切り分けを改善するが、親の全体停止保証の検証とは別。 | liveの期限・lease・元handleと、所有者障害時の独立監視を個別に検証する |
| 出力蓄積と外部要因 | R8のABIループの結果は最大39件、runtime配列261件、子ログはファイル、JSON保存は段階単位。ここに無限ループや無制限の配列追加は見当たらない。同期ネイティブ呼出し、Defender/AMSI、別PowerShell、OS要因の当時のサンプルは不足。 | liveはディスク直書きstderr等に総量制限の穴があり、異常出力への停止条件をrun単位で固定する必要がある |

R8の問題処理は再実行せず、入力の実測サイズと保存ログの静的照合までとした。旧経路の根本原因再現はBACKLOG候補。 [R8ソース](evidence/R8/stage/build-final.ps1) · [入力サイズ](evidence/R8-ABI-input-sizes.txt) · [R8→R9差分](evidence/source/BUILD-R8-TO-R9.diff)

## 今回の経路と停止判定

- **診断経路**。SCP＋`-File`、固定ハッシュ、PowerShell 5.1、R9のSetupAPIと既存のGetPerformanceInfoを再使用。R9のphaseは旧boot固定かつ既存出力先を作るため、新規ディレクトリに読み取り用途の診断のみ追加した。P-MODEは既存タスクのCOM経由を選び、診断スクリプトからCIM/WMI照会は追加しなかった。PowerShellファイルはUTF-8 BOM付き。製品、GPUコード、元の試験・停止経路に変更なし。
- **計測候補**。固定mainの `live-adapter/live/connect.py:113–175,203–251,292–356,383–462` と `supervisor-r1/` に適用する `live-adapter/changes/R1-internal.patch` を確認。監督Pythonが元の作成handleでCPU/PP-A0子を所有し、PID・親・Creation FILETIMEで照合する。子stdinはDEVNULL、stdout/stderrは個別ファイル。lease、wall、欠測、EOF、異常判定から停止に進み、終了と回復が確認できなければlockを保持する。R1パッチのnative RAMとfinishは高水位までの消化と100 ms以下の同期試行を設計に含む。
- **残る停止・メモリ条件**。`transport.py:23–78,135–183` は別スレッドと有界キュー、stdoutのフレームおよび総量制限、EOF・元のPopen handleによる終了を持つ。observer stderrはファイルに直接流れ、総量を同じ経路では判定しない。PP子も個々のstdout行を制限するが、stdout/stderrの総量および所有PowerShell/PythonのPrivate Bytes・Working Set・handle増加を監督自身が下限・鮮度と同時に判定する経路は確認できない。 `Observe-PpPresence.ps1:13–26,45–59,89–113` は最大4,096文字を読んで上限付きJSONを返す。 `Read-PpGpuHost.ps1:20–22` は `ReadLine()` 後に長さを検査し、LF/EOFまでの割当を受信側で先に止めない。正規の送信元には4,096 B上限がある。固まったGPU hostを監督が処理できるかはWindowsでの確認が残る。長大行や関係する親プロセス停止の保証をSSHタイムアウトに置き換えない。
- **R10A-3はSKIP**。現bootの警告とイベント監査の未完了に加え、R7 B3-2ではprobeのexit 0と元handleは確認したが閉鎖直後のPID不在判定がHOLD、GPU hostはEOF後に強制終了した。B4実機接続は未実施。現行liveはGPU probeを起動する構成で、今回の無GPU条件下でそのまま起動できない。既存Windows `qualify` は合成RAM/GPUであり同じlive監視・停止の証明にはならない。GPUを抜いた代替経路をPASSの代用にせず、CPU子は0回とした。
- **今回のメモリ・終了証跡**。起動後診断は2.182秒（SSH側）、PowerShell内部1.686秒。自己観測1点のPID 6604はPrivate 88,940,544 B、Working Set 108,040,192 B、699 handles。別接続でPID不在。診断時点の1点と終了後の不在確認のため、CPU子・observerのメモリ推移、実行中ピーク、停止故障注入、3回の回復窓は未測定。ホストとコントローラーの時計は今回の記録で約4秒ずれるため、所要時間は各側の同一時計から採用した。

## R10B・HIP-5Cへの引き継ぎ

再利用できる証跡は、R9の固定EXEとPE/ABI静的検査、R5のSCP＋`-File` とnon-CIM同一性、R6 B2の既存32フレームのage・終了・EOFとB3-1の旧boot単発GPU読み取り、2Bの無害子の正常終了とEOF時の元handle停止、独立native RAMの実測、3A-R1のオフラインlease・finish・lock故障注入。R7 B3-2のHOLDとB4未実施は維持する。

再開判定は現bootの未分類イベントの処置、同一adapter bindingと回復、新しいrunの実行経路の固定、所有者・監視の異常検出と独立停止判定に必要な証跡が揃ってから行う。実際のRAM/commitは開始時 `max(16 GiB, 4 GiB + runのcharge)`、稼働中のRAM/commit床は4 GiB。lease更新1秒・失効5秒、RAM/presence鮮度1秒、GPU/eventは監督側の4.5秒上限と接続側の期限を維持。起動前・稼働中・終了・回復でPowerShell、監督、observer、子のPID/親/Creation FILETIME・Private Bytes・Working Set・handles、プロセス数、available RAM・commit・余裕を記録する。

CPU限定確認を再計画する場合の保守的な事前設定案は、250 ms間隔、無害子wall上限15秒、保持ハンドルによる終了確認、固定出力上限1 MiB/ストリーム、立上りを記録した基準から対象・observerのPrivate BytesまたはWorking Setが64 MiB増加、もしくはsystem commitが512 MiB増加で停止。1秒欠測、時刻・同一性の不一致、出力上限、異常増加、残留はいずれも停止してHOLD。今回これらの追加数値は実装・実証の対象外。GPU運用に進める段階では予定runのcharge・wall・メモリ増加上限を事前固定し、CPU子での上限をそのままGPUの許容値に使わない。停止は同一性を確認した所有handleと既存lease経路に限定し、別経路から残留と回復を確認する。回復は30秒内に2.5秒以上間隔の3連続、RAM/commit余裕各16 GiB以上、GPU dedicated/shared各baseline +128 MiB以内、同一boot/P-MODE、対象とobserverの解放、イベント末尾監査。欠損・停止未確認はlockと証跡を保全し運用者判断とする。

今回使用禁止は、R8のABI正規表現付き `build-final.ps1`、stdinのEOFを待つ起動bootstrap、外側SSHだけを停止保証とする運用、名前での一括kill、CIM/WMIでのプロセス・GPU調査。BACKLOG候補は旧ABIの上限付きオフライン再現・恒久修正、汎用監視基盤・CIM対策・一般的な子孫隔離。今回の計測に直接関係する所有者メモリ・出力の上限と現bootでの停止・回復確認は再開の判定材料として残す。
