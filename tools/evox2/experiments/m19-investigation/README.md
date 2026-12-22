# M-19 計測前・中断後の独立診断

Windows PowerShell 5.1 の単発スナップショット。既存の計測開始・再開判断と併用する。スキーマ2では、メモリ観測、候補確認、明示対象の同一性、運用上の HOLD をそれぞれ確認できる。

Windows の検証用ディレクトリにリポジトリ相対配置を保つ。診断スクリプト、既存の `tools/evox2/benchmark/Evox2.Memory.psm1`、および渡す引数を確認する。転送時は既存承認規則に従い両ファイルの SHA-256 を照合する。

カレントをリポジトリルートにした診断例。

```powershell
powershell.exe -NoProfile -NonInteractive -ExecutionPolicy RemoteSigned -File .\tools\evox2\experiments\m19-investigation\Read-Evox2InvestigationState.ps1
```

中断後は同じコマンドに `-TargetPid <PID> -TargetCreationFileTime <FILETIME> -TargetImagePath <絶対パス>` を追加する。PID のみを渡すと、その PID が現に存在する場合の同一性証拠を取得できる。実行ファイルのパスはこの明示対象でのみ取得する。PID・実行パス・Creation FILETIME のうち過去の値が足りなければ、対象が存在しても同一性は不明となる。Creation FILETIME は 64 bit を保持するため JSON 文字列で出力する。

- 空き物理 RAM、commit 使用量・上限・余裕は bytes。Working Set と Private Bytes の上位は別々に各 10 件まで。`-Top` で各 1～10 件を指定できる。ランキングは取得できた母集団からの上位表示で、`ranked_processes` が母集団件数。
- `candidates` は既知の調査・監視で使う実行名の照合候補。PowerShell、cmd、Python、ADLX モニター、F1 ホストを対象とする。PID、起動時刻、メモリ値から運用者が通常プロセスと残留疑いを照合する。同名スクリプトの判別やプロセスツリーの確認は [ランブック](../../../../docs/evox2/automation/RUNBOOK.md#実機調査の中断と計測直前の確認) に従う。診断自身の PID は候補から除く。候補が 10 件を超えれば総数と `candidate_list_limited` を記録し、HOLD とする。
- `memory_observation` は `complete` または `incomplete`。RAM・commit、プロセス列挙、順位の母集団となるメモリ値を判定する。値の欠損と値の取得中に終了した件数は `unavailable_processes` と `exits_during_capture`。起動時刻の欠損・終了競合は行ごとの `identity_state` と別の件数 `identity_unavailable_processes`、`identity_exits_during_capture` に残す。ホストの PID 0 は Idle のため集計から除外する。
- `candidate_state` は `none`、`review_required`、`identity_unavailable`、`incomplete`。候補はメモリ値や起動時刻を取得できなくても一覧に残す。候補の照合には試行記録、親子関係、運用者による確認を使う。確認した PID、起動時刻または代替証跡、根拠、時刻を作業記録に残し、名前だけで確認済みと扱わない。
- 4,096 プロセスを超える採取は `scan_count_limit` で中断する。名前は 128 文字、対象パスは 512 文字まで。標準出力は BOM なし UTF-8 の JSON 1 行で、改行を含めて既定 16,384 bytes。`-MaxOutputBytes` の範囲は 256～16,384。超過時は `output_byte_limit` を含む短い HOLD を返す。実行側でも stdout、stderr、実行時間を個別に制限する。JSON が途中で切れた場合は不完全として扱う。
- `status=observed` と終了 0 は、メモリ観測が完全で、明示対象がなく、この観測で照合候補を検出していない場合。一般プロセスの起動時刻が取得できない場合も該当し得る。既存の正式 preflight と開始判断は別途必要。候補の確認が必要な場合、メモリ観測が不完全な場合、または明示対象がある場合は `status=HOLD` と終了 2。
- `target.state` の `still_present`、`identity_mismatch`、`identity_unknown`、`not_observed`、`exited_during_capture` はいずれも中断後の運用上の HOLD を維持する。PID の不在に加え、親子と RAM・commit の回復を確認する。
- 互換性のため `complete` は診断全体の情報充足を表す補助項目として残す。一般プロセスの起動時刻の欠損だけで `complete=false` と終了 0 が両立し、候補または明示対象があると `complete=true` でも終了 2 になり得る。スキーマ1では一般プロセスの起動時刻欠損が終了 2、取得できた名前候補だけなら `review_required` と終了 0 だった。利用側は `schema=2` を検証し、`memory_observation`・`candidate_state`・`target`・`status` を用途に応じて読む。

一般のユーザー権限で起動時刻やパスを取得できないプロセスがある。ランキングは非原子的な単発観測で、OS のプロセス一覧と個別の起動時刻の採取時点に差がある。計測開始を許可するためのロックやプロセス停止機能は持たない。
