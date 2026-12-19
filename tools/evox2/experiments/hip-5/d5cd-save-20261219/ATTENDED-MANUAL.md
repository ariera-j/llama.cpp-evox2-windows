# EVO-X2 有人操作手順

通常権限の Windows PowerShell 5.1 を EVO-X2 の対話コンソールで開く。管理者 PowerShell をイベント・転送点検用に、別の通常権限 PowerShell を STOP 用に開く。次フェーズの実行承認後に 1 件ずつ開始し、毎回、終了判定と回復確認を済ませてから次へ進む。

## 直前点検

```powershell
$prep = 'C:\llama-build\automation\d5db-20261219'
$launch = Join-Path $prep 'Invoke-D5DBAttended.ps1'
$map = 'C:\llama-build\automation\wddm-id-b3-r1\wddm-adapter-address.exe'
(Get-Counter '\GPU Adapter Memory(*)\Dedicated Usage','\GPU Adapter Memory(*)\Shared Usage').CounterSamples |
    Select-Object InstanceName,Status,CookedValue
# 表示された候補を $luid に設定し、PCI 十進 197:0:0 の Radeon を特定する。
& $map $luid
& "$prep\Test-D5DBAttendedInputs.ps1" -TargetLuid $luid
$cases = (Get-Content "$prep\ATTENDED-RUNS.json" -Raw | ConvertFrom-Json).PSObject.Properties.Name
foreach ($case in $cases) { & $launch -Mode Plan -Case $case }
```

現在の boot の LUID、WDDM instance の `ok`、Performance、UMA 96 GiB、利用可能 RAM 18 GiB 以上・Commit 110 GiB 以上、再起動保留なし、競合なし、全ピン一致を確認する。Run は固定入力と安全条件を再確認し、対象 PCI を拘束する。条件未達や異常時は HOLD。日付をまたぐ run でも RunId は一意にする。

管理者コンソールで開始前と終了後に次を取得する。Windows Update 画面でも進行中の更新・再起動要求を確認する。転送の有無が不明なら 30 秒以上あけ、累積バイト・帯域・ジョブ状態を照合する。

```powershell
Get-Date -Format o
Get-WinEvent -LogName System -MaxEvents 1 | Select-Object RecordId,TimeCreated,ProviderName,Id
Get-WinEvent -LogName Application -MaxEvents 1 | Select-Object RecordId,TimeCreated,ProviderName,Id
Get-BitsTransfer -AllUsers | Select-Object JobId,JobState,OwnerAccount,BytesTransferred,BytesTotal
Get-DeliveryOptimizationStatus | Select-Object FileId,Status,TotalBytesDownloaded,*ConnectionCount
Get-DeliveryOptimizationPerfSnap | Select-Object TotalBytesDownloaded,TotalBytesUploaded,*UsageBps,*DownloadCount,*DownloadsPending,*Connections
Get-Process TiWorker,TrustedInstaller,MoUsoCoreWorker,usoclient,MicrosoftEdgeUpdate,msedgewebview2setup,GoogleUpdater -ErrorAction SilentlyContinue |
    Select-Object Name,Id
```

## 短文検証

各行を個別に実行する。短文は全ケース共通の新規固定プロンプト、context 8192、最大 96 トークン、wall 480 秒、RAM 監視 510 秒。ROCmFP4 FAST QSA は既存 w72 と D5C 派生ドラフトを使う動作対照。短文のみに `-lv 5` と `LLAMA_TRACE=1` を設定して既存の採用・復元ログを有効にする。

```powershell
& $launch -Mode Run -Case short-unsloth-mtp-off    -RunId d5db-short-off-001   -TargetLuid $luid
& $launch -Mode Run -Case short-unsloth-mtp-dense  -RunId d5db-short-dense-001 -TargetLuid $luid
& $launch -Mode Run -Case short-unsloth-mtp-qsa    -RunId d5db-short-qsa-001   -TargetLuid $luid
& $launch -Mode Run -Case short-rocmfp4-fast-mtp-qsa -RunId d5db-short-fast-001 -TargetLuid $luid
```

- OFF は draft ロードと投機実行の有無、生成継続、終了状態を確認する。ON は指定 draft の ROCm0 配置、提案数が正、実採用数が正、複数ステップの生成継続、正常終了を確認する。ログと出力を確認し、NaN/Inf、assert、バックエンドエラーや異常な終了があれば HOLD。
- `accepted x/y draft tokens` のうち (y > 0) の判定を数える。全採用は (x=y)、部分採用は (0<x<y)、全棄却は (x=0)。Draft Max 2 で部分採用は 1/2。 `restore checkpoint` の行は復元の判断を示す。続く replay を独立した提案として二重計上しない。通常の棄却は採用行と後続の token 進行を、checkpoint 経路は明示ログと後続出力を照合する。各パターンは未観測なら **未観測** と記録する。内部 KV や logits の完全一致の判定はこのログでは行えない。
- 終了時の `draft acceptance` と生成本文も保存する。候補の 3 条件の出力差を記録し、QSA の品質・動作等価性を受理率だけで判断しない。

## 64k の探索比較

短文の適格性、実採用と生成継続を確かめ、当日の点検に通った後に OFF → Dense → QSA を 1 件ずつ実行する。各条件は同一候補の ROCm Release、Unsloth IQ3 PLE16、D5C と同じ 64k 入力。wall 900 秒、RAM 監視 930 秒、owner 907 秒。実際の順序、実効入力と生成数、PP/TG、wall、受理率、生成本文、メモリ回復を記録する。各 1 件の値は探索結果として扱う。

```powershell
& $launch -Mode Run -Case 64k-unsloth-mtp-off   -RunId d5db-64k-off-001   -TargetLuid $luid
& $launch -Mode Run -Case 64k-unsloth-mtp-dense -RunId d5db-64k-dense-001 -TargetLuid $luid
& $launch -Mode Run -Case 64k-unsloth-mtp-qsa   -RunId d5db-64k-qsa-001   -TargetLuid $luid
```

## 停止・ログ確認と保存

所有コンソールに表示された run ディレクトリを別の PowerShell で開く。GPU、画面、OS、メモリ、監視、実転送に異常があったら、その実行中の run の `stop` ディレクトリを作成する。

```powershell
$runId = 'd5db-short-off-001'  # 実際の RunId
$run = Join-Path $env:LOCALAPPDATA "Evox2\D5D-B\$runId"
Get-Content -LiteralPath "$run\cli.stderr" -Tail 25
# 停止操作
New-Item -ItemType Directory -Path "$run\stop" -Force | Out-Null
```

終了後に次を読む。

```powershell
$result = Get-Content -LiteralPath "$run\result.json" -Raw -Encoding UTF8 | ConvertFrom-Json
$result | Format-List status,child_exit,stop_reason,job_query_ok,residual_pids,release_memory,finished_memory,wddm_before,wddm_after,boot_before,boot_after,pmode_after,event_observed_before,event_observed_after
$result.cli_metrics | Format-List *
$result.ram_detail | Select-Object Status,SystemRecovery,PostNativeSamples,IncreaseMiB
Select-String -LiteralPath "$run\cli.stderr","$run\cli.stdout" -Pattern 'ROCm0|draft acceptance|accepted +\d+/ *\d+ draft tokens|restoring speculative checkpoint|prompt eval time|eval time|\bnan\b|\binf\b|error|assert'
```

`OPERATOR_REVIEW_REQUIRED` では exit 0、STOP なし、Job 残留 0、RAM Detail・Resource・ADLX の有効サンプルと回復、RAM/Commit 各 16 GiB 以上、専用/共有 WDDM メモリが各開始値 +4 GiB 以内、同一 Boot/LUID/phys、Performance を確認する。管理者コンソールの `$run` は実際の絶対パスに設定し、run の RecordId 範囲で Display reset、WHEA、BugCheck、リソース枯渇、LiveKernelEvent 141/117、ROCm 異常、転送外乱を点検する。

```powershell
$result = Get-Content -LiteralPath "$run\result.json" -Raw -Encoding UTF8 | ConvertFrom-Json
foreach ($log in 'System','Application') {
    $from = $result.event_observed_before.$log
    $to = $result.event_observed_after.$log
    if ($null -eq $from -or $null -eq $to -or $to -lt $from) { throw "Invalid event cursors for $log" }
    if ($to -gt $from) {
        Get-WinEvent -LogName $log -FilterXPath "*[System[(EventRecordID > $from) and (EventRecordID <= $to)]]" -ErrorAction Stop |
            Select-Object RecordId,TimeCreated,Id,ProviderName,LevelDisplayName,Message
    }
}
```

ログ一式を run ID のまま保全する。最低限 `result.json`、`conditions.json`、`preflight.json`、CLI stdout/stderr、RAM Detail、Resource、ADLX、管理者点検・判定と生成本文を保存する。権限のある保管先へ読み取り用コピーを作る場合は新規ディレクトリを使い、元ログを保持して双方を SHA-256 で照合する。異常・欠測のある run は HOLD とし、自動で再試行しない。
