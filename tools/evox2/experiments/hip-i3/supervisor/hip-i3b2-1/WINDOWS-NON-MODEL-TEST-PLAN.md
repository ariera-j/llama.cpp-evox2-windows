# Windows 非モデル監督試験計画

**B2-1独立レビュー後に個別承認する。診断版のビルドに先行する。** ダミーのみを対象とする。実モデル起動はHOLD。ここで示すのはコマンド案であり、本作業では実行していない。

## 先に固定する項目

I1/I2 handoffで記録された既存CPythonは `C:\Python314\python.exe`、Python 3.14.9、SHA-256 `e67f33a86fc64a07798a136af126f38a8e0d3c0a25787c635fb1678c2b66b12a`。将来の読み取り専用確認でファイルとバージョン、64-bit、対応するDLL・標準ライブラリの来歴を再確認する。インストール、更新、Store aliasへの置換は承認範囲に含めない。

| 手順 | 必要な承認とコマンド案 | 確認・停止・生ログ |
|---|---|---|
| 1. 読取確認 | 固定パスとACLの読み取り。承認済み Windows PowerShell 5.1 で `$PSVersionTable.PSVersion`、`Get-FileHash -LiteralPath C:\Python314\python.exe -Algorithm SHA256`、`& C:\Python314\python.exe -I -B --version`、`Get-Item -LiteralPath <固定パス> -Force` と `Get-Acl -LiteralPath <固定パス>` | interpreter/依存物、staging・approval・出力ルートと親ディレクトリの既存ACLを保存。reparse、許可外書込み、バージョン・ハッシュ不一致、64-bit確認不能で停止 |
| 2. Staging | 固定SHAの承認済みファイルを `C:\llama-build\automation\hip-i3b2` へ明示ファイル名で1回ずつSCP。出力ルート `C:\llama-build\_logs\codex\hip-i3b2` は既存ACLで運用できることを先に確認 | 転送前後の生バイトSHA、経路、結果を保存。上書き・reparse・SHA不一致で停止。ACL変更・恒久許可リストの追加は行わない |
| 3. ネイティブイベント | テストとそのimport元を固定ハッシュで別承認し、承認済みstagingを作業ディレクトリとして `& C:\Python314\python.exe -E -s -B -m unittest -v test_run_hip_i3_load.WindowsNative`。承認時に既存SIDと `HIP_I3_WINDOWS_EVENT_TEST=1`、`HIP_I3_WINDOWS_TEST_SID=<同じユーザーのSID>` を固定 | 3イベントがunsignaledで新規。manual-resetのstart/stopは通知が残り、auto-resetのheartbeatは1回で消費。同名衝突拒否、既存イベント保全。対象ログ、SIDと結果を保存。作成・ACL・衝突の想定外で停止 |
| 4. 通常dummy | `python3 run_hip_i3_load.py new-id` でIDを予約。準備済み一回承認で `python3 run_hip_i3_load.py non-model --approval <approval> --approval-sha <SHA256> --python-exe 'C:\Python314\python.exe' --out-root <new-parent>` | 正規入口 `behavior=normal`、ready/start/実終了0、同じPIDとcreation FILETIME、終了ハンドル確認、raw5ファイルの両端一致、再判定 `NON_MODEL_PASS monitor_source=synthetic` が必要 |
| 5. EOF協調停止 | 別scope `windows-dummy-fault` の1回承認で `eof-cooperative` | ダミーのrunning/start受領後にcontrollerがSSHのstdinを閉じ、stdoutはterminalまで回収。理由 `upstream disconnected`、stop_set、実終了2、grace内・terminateなし、復旧確認 |
| 6. lease失効・協調停止 | 同scopeで別ID、`lease-cooperative` | start受領後に次のnonce応答だけを止めてパイプを保持。実際の上流deadline到達、理由 `upstream lease expired`、stop_set、実終了2、grace内・terminateなし |
| 7. lease失効・grace超過 | 同scopeで別ID、`lease-hang` | ダミーを固定hang分岐で待たせる。lease失効、stop_set、承認したgraceの経過、保持済みハンドルのPID/FILETIMEを再照合して対象ダミーだけTerminateProcess、確認期限内の実終了125。ディスクやOSへの障害注入は行わない |
| 8. controller全切断 | 同scopeで別ID、`disconnect-cooperative`。controllerは`child_active` 後に自分が起動したローカルSSHだけを閉じる。非モデルchildはcooperative | 通信喪失後の終了状態はUNCONFIRMEDから始める。自動再接続なし。別承認の読み取りで on-host supervisor/child PID・creation、残留、保存済みmanifestを確認する。EOFが届かない条件ではlease満了によるstopを確認する |

各試験は一つのID、一つの条件で行う。試験4〜8はPowerShell 5.1の `-NoProfile -NonInteractive -ExecutionPolicy RemoteSigned -File` で呼ぶ。共通SSH条件は `-F /dev/null -o BatchMode=yes -o ControlMaster=no -o ControlPath=none -o StrictHostKeyChecking=yes`。PTYを割り当てない。SFTP-backed SCPは同じSSH条件と `-B` を使用し、明示した原ファイルだけを回収する。

## 独立した異常注入入口

試験5〜8のコマンド案。通常入口の承認ファイルは `approvals\<run-id>.json`、faultは `fault-approvals\<run-id>.json`。faultは `fault-approval.schema.json` に基づく別の承認で、`scope=windows-dummy-fault`、許可した1シナリオ、内側 `non-model`、固定ファイルSHA、一回限りのIDで束縛する。ユーザーが任意のexe、child引数、PID、modelを指定する引数は持たない。Windows用faultラッパーは標準7本とfaultの2本、Pythonを照合する。

```sh
python3 windows_dummy_fault_harness.py controller --capsule <approved-fault-capsule> \
  --approval-sha <capsule-sha256> --python-exe 'C:\Python314\python.exe' --out-root <new-parent>
```

起動側は `powershell.exe -NoProfile -NonInteractive -ExecutionPolicy RemoteSigned -File C:/llama-build/automation/hip-i3b2/Invoke-HipI3DummyFaultHarness.ps1` と固定値の引数を使う。controllerは `running` に続き、ダミーが実際にstartを受信した `child_active` を受け取ってから故障を加える。start前の障害は fault の合格に含まれない。`DUMMY_FAULT_PASS` には独立ログ監査でも期待した原因、stop_set、grace、対象、実終了値が必要。実機用の具体期限は別承認し、Linux合成試験値を流用しない。

## 原ログと終了判定

`supervisor.jsonl`、`driver.jsonl`、`driver-config.json`、`child.stdout.log`、`child.stderr.log` を原バイトで保存する。通常回収ではSSH terminalで受け取ったmanifestと一致することを確認。独立の全切断試験では、監督は閉じたファイルのmanifestを `<run-id>.raw-manifest.json` として出力ディレクトリの隣に保存する。手動回収時は、承認された読み取りで同一runのmanifest SHAと子の終了状態を現地で記録し、別のcontroller側ディレクトリへmanifestと明示ファイルを回収する。未完manifestや未確認のプロセスは運用者対応とする。

```sh
python3 audit_hip_i3_load.py <raw-dir> <approval> <manifest> <new-result> --approval-sha <SHA256>
python3 windows_dummy_fault_harness.py replay --raw <raw-dir> --capsule <approved-fault-capsule> \
  --manifest <manifest> --result <new-result> --approval-sha <SHA256>
```

全切断の実際の停止理由が承認caseと異なる場合は、既存の審査条件を事後変更せず、独立の運用者判定として証拠を保全する。各試験で同一PIDとcreation FILETIME、監督・子の終了、監督用イベントの残存、競合・残留プロセスを読み取り確認。応答不能、想定外終了、期限超過、対象識別不能、残留、ログ欠落、SHA不一致で次の試験へ進まない。OSや既存プロセスへの停止・復旧操作はこの承認から除外する。

Linuxではfault controllerの通信状態、実子、保持対象の終了、raw照合と再判定を実行済み。Windows 5.1のstdio/EOF、OpenSSHジョブ、Win32イベント・Process HANDLE、SFTP、リモートACL、残留確認は実機で検証する。監視値は全非モデル経路で `monitor_source=synthetic`。pre-auditの `HOLD verified_scope=read_only_pre_audit` は別経路。標準RAM/WDDM/ADLXのライブ監視とB1モデル起動はこの試験の合格範囲外。
