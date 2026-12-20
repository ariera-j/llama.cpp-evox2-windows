# EVO-X2 有人計測 B03–B08

実機の配置先は `C:\llama-build\automation\e2c2-20261220`。開始は今回の準備レビューと個別実行承認後。Windows上の通常権限 `ai` 対話PowerShell 5.1で、1件ずつ起動する。Codexを起動しておく必要はない。別の通常権限窓を監視・STOP用、管理者窓を更新・転送・イベント点検用に開く。レビュー済みの `evidence/deployment-stage.sha256` と現配置のハッシュを初回および再開時に照合する。計測期間中は固定資産を変更しない。

## 管理者 PowerShell で先に点検

Windows Update画面で更新進行中・再起動待ちがないことを確認。次の出力を各runの前後に保存する。転送が不明なら30秒以上離した累積値と帯域を比較し、実転送なしを確認する。Task Managerは閉じ、GPU温度・冷却が正常で、競合する推論・ビルド・計測がないことを確認する。

```powershell
Get-Date -Format o
Get-BitsTransfer -AllUsers | Select-Object JobId,JobState,BytesTransferred,BytesTotal
Get-DeliveryOptimizationStatus | Select-Object FileId,Status,TotalBytesDownloaded,*ConnectionCount
Get-DeliveryOptimizationPerfSnap | Select-Object TotalBytesDownloaded,TotalBytesUploaded,*UsageBps,*DownloadCount,*DownloadsPending
Get-Process TiWorker,TrustedInstaller,MoUsoCoreWorker,usoclient,MicrosoftEdgeUpdate,msedgewebview2setup,GoogleUpdater -ErrorAction SilentlyContinue
Get-WinEvent -LogName System -MaxEvents 1 | Select-Object RecordId,TimeCreated,ProviderName,Id
Get-WinEvent -LogName Application -MaxEvents 1 | Select-Object RecordId,TimeCreated,ProviderName,Id
```

直前の承認済みカーソルから最新までの原件を確認する。IQ3終了時の出発点はSystem 78666／Application 53388。準備ではその後にもイベントを取得した。日時の古い値は入力せず、管理者が現在の範囲を確認した値を使う。例えば現在値を採取した同じ窓で、次を実行して差分を表示する。

```powershell
$previous = @{ System = 78666; Application = 53388 } # 初回はIQ3終了値。以後は直近の運用者確認値。
$reviewed = @{}
foreach ($log in 'System','Application') {
    $latest = (Get-WinEvent -LogName $log -MaxEvents 1 -ErrorAction Stop).RecordId
    if ($latest -lt $previous[$log]) { throw "Event cursor rollback in $log" }
    if ($latest -gt $previous[$log]) {
        $filter = "*[System[(EventRecordID > $($previous[$log])) and (EventRecordID <= $latest)]]"
        Get-WinEvent -LogName $log -FilterXPath $filter -ErrorAction Stop |
            Sort-Object RecordId | Select-Object RecordId,TimeCreated,ProviderName,Id,LevelDisplayName,Message
    }
    $reviewed[$log] = $latest
}
$reviewed
```

表示された全件を判断してからその値を渡す。未知のイベント、新規WER、GPUリセット、WHEA、更新・転送外乱、読み取り失敗はHOLD。過去のWER/DCOM個別記録を別のrecordに適用しない。

## ai PowerShell の初期確認

必要なときはプロセス起動時に `-ExecutionPolicy RemoteSigned` を付ける。WDDM候補を表示し、物理Radeon PCI十進 197:0:0 に対応する現在のLUIDを `$luid` に設定する。例示値は過去記録。再起動後は以前のboot bindingとイベント判断を持ち越さず、同一構成を再確認する。

```powershell
$root = 'C:\llama-build\automation\e2c2-20261220'
$launch = Join-Path $root 'Invoke-Attended.ps1'
(Get-Counter '\GPU Adapter Memory(*)\Dedicated Usage','\GPU Adapter Memory(*)\Shared Usage').CounterSamples |
    Select-Object InstanceName,Status,CookedValue
$luid = Read-Host '現在の Radeon LUID'
& $launch -Mode Plan -Case b03-off
$check = & $launch -Mode Check -Case b03-off -TargetLuid $luid | ConvertFrom-Json
$check | ConvertTo-Json -Depth 8
```

`Check` はモデルロードを伴わない。出力でUMA 96 GiB、RadeonのPCIとphys、P-MODE Performance、空きRAM 18 GiB以上とcommit余裕110 GiB以上、再起動要求・競合なしを確認する。固定ファイルを再照合する。各run前に対象Caseの `-Mode Check -Case <case> -TargetLuid $luid` で同じ確認を行い、管理者の確認済みカーソルと合うことを確認してから、次を更新する。

```powershell
$gate = @{
    TargetLuid = $luid
    ExpectedBootFileTime = $check.boot.boot_time_filetime
    ReviewedSystem = [long](Read-Host '管理者確認済み System RecordId')
    ReviewedApplication = [long](Read-Host '管理者確認済み Application RecordId')
    OperatorReady = $true
}
```

## 個別コマンド

各コード枠は1件。前件の終了確認と回復、当該runの直前点検と承認を済ませてから選ぶ。各Caseの固有RunId、CLI全引数、環境、制限時間、ログ・STOPは `-Mode Plan -Case <case>` でも確認できる。

### B03 32k固定長性能

`e2c2-b03-off-001`、wall 480秒。

```powershell
& $launch -Mode Run -Case b03-off @gate
```

`e2c2-b03-on-001`、wall 480秒。

```powershell
& $launch -Mode Run -Case b03-on @gate
```

- `b03-product-anchor`（`e2c2-b03-product-anchor-001`）HOLD。a650同配置なし、P2実行物未確認。条件はPlanで確認。

### B04 64k日本語要約

`e2c2-b04-off-001`、wall 600秒。

```powershell
& $launch -Mode Run -Case b04-off @gate
```

`e2c2-b04-on-001`、wall 600秒。

```powershell
& $launch -Mode Run -Case b04-on @gate
```

### B05 64k QSA4 MTP

`e2c2-b05-off-001`、wall 900秒。

```powershell
& $launch -Mode Run -Case b05-off @gate
```

`e2c2-b05-on-001`、wall 900秒。

```powershell
& $launch -Mode Run -Case b05-on @gate
```

### B06 WikiText-2 PPL

- `b06-off`（`e2c2-b06-off-001`）HOLD。w74候補PPL EXE/impl未ビルド、考査用の固定条件のみ。条件はPlanで確認。

- `b06-on`（`e2c2-b06-on-001`）HOLD。w74候補PPL EXE/impl未ビルド、考査用の固定条件のみ。条件はPlanで確認。

### B07 検索品質

`e2c2-b07-1110a-off-001`、wall 960秒。

```powershell
& $launch -Mode Run -Case b07-1110a-off @gate
```

`e2c2-b07-1110a-on-001`、wall 960秒。

```powershell
& $launch -Mode Run -Case b07-1110a-on @gate
```

`e2c2-b07-1113b-on-001`、wall 960秒。

```powershell
& $launch -Mode Run -Case b07-1113b-on @gate
```

`e2c2-b07-1113b-off-001`、wall 960秒。

```powershell
& $launch -Mode Run -Case b07-1113b-off @gate
```

`e2c2-b07-1114a-off-001`、wall 960秒。

```powershell
& $launch -Mode Run -Case b07-1114a-off @gate
```

`e2c2-b07-1114a-on-001`、wall 960秒。

```powershell
& $launch -Mode Run -Case b07-1114a-on @gate
```

`e2c2-b07-1025a-on-001`、wall 960秒。

```powershell
& $launch -Mode Run -Case b07-1025a-on @gate
```

`e2c2-b07-1025a-off-001`、wall 960秒。

```powershell
& $launch -Mode Run -Case b07-1025a-off @gate
```

### B08 非干渉短文

`e2c2-b08-gemma-rocm-001`、wall 300秒。

```powershell
& $launch -Mode Run -Case b08-gemma-rocm @gate
```

`e2c2-b08-gemma-vulkan-001`、wall 300秒。

```powershell
& $launch -Mode Run -Case b08-gemma-vulkan @gate
```

`e2c2-b08-fast-vulkan-001`、wall 300秒。

```powershell
& $launch -Mode Run -Case b08-fast-vulkan @gate
```

- `b08-original`（`e2c2-b08-original-001`）HOLD。既存96GiB事例で最小空き3.691 MiB。承認済みmmap方式・全3 shard・16GiB床の容量適格化が必要。条件はPlanで確認。

## 実行中と終了後

別窓で下の `$case` を実行中の名前に設定する。CLI・RAM Detail・Resource・ADLXのサンプルが継続することを確認。競合、転送、表示やGPUの異常、過熱、急減、監視欠損を検知したらSTOP。Job所有ランチャーが実行中のRAM/commit各16 GiB、wall、STOP latchを監視する。冷却・回復、WDDM Dedicated/Shared各開始値+4 GiB以内、同一Boot/LUID/physとPerformanceを終了時に照合する。

```powershell
$case = 'b03-off'
$plan = & $launch -Mode Plan -Case $case | ConvertFrom-Json
$run = $plan.log_directory
Get-Content -LiteralPath "$run\cli.stderr" -Tail 20
Get-Content -LiteralPath "$run\adlx-gpu.csv" -Tail 3
Get-Content -LiteralPath "$run\ram-detail.csv" -Tail 3
```

異常時に別窓で次の1行を実行する。固有IDを表示と照合する。既存Jobの停止と終了を確認し、OS・GPU回復とイベント点検まで新規runを始めない。再試行・再起動は運用者判断。

```powershell
New-Item -ItemType Directory -Path $plan.stop_directory
```


```powershell
$r = Get-Content -LiteralPath "$run\result.json" -Raw -Encoding UTF8 | ConvertFrom-Json
$r | Format-List status,child_exit,stop_reason,job_query_ok,residual_pids,release_memory,finished_memory,pmode_after,wddm_before,wddm_after,event_observed_before,event_observed_after,adlx_samples
$r.ram_detail | Select-Object Status,NativeMissing,SystemRecovery,GpuRecovery,PostNativeSamples
$r.cli_metrics | Format-List *
Get-Content -LiteralPath "$run\events.json" -Raw -Encoding UTF8
Select-String -LiteralPath "$run\cli.stderr","$run\cli.stdout" -Pattern 'offloaded|buffer size|FAST_PP_MMQ|draft acceptance|accepted .*draft tokens|checkpoint|truncated|NaN|Inf|error|assert'
```

`OPERATOR_REVIEW_REQUIRED` は機械確認を通過したレビュー待ち。正式PASSには実際の監視サンプル、終了・Job無残留、非有限値、実効条件、イベントと管理者転送、回復、目的別の採点の確認が必要。生ログをChatGPT Instantへ提示して整理できる。適格な直近セルの回復と異常なしを運用者が確認した場合だけ、次の承認済みセルへ進む。監視欠損、STOP、回復 `AboveTolerance`、出力未確認、未説明のイベントでは続行保留。HOLDの原ログは個別判断後も保存する。

- **B03**　温度・外乱を照合し、29,557入力、256生成、実効FA/配置が揃ったOFF/ONでPPとTGを別々に比較。TG低下5%以内。速度runの発火LoggerはOFF。短文B02で実経路の証跡を保全済み。32k固有の経路診断が必要な差が出た場合は追加判断。
- **B04**　61,789入力、生成上限512、自然EOS、同一要約原入力。両本文を原文と照合し、問題・手法分類・辞書構築・共起/PMI・文書分類・限界を確認する。事実誤認・根幹欠落・指示逸脱・破綻・入力切詰めを点検する。TGは生成実数も併記。
- **B05**　64k、61,789入力、上限512、QSA4、DraftMax2。各runでoffloadとdraft配置、prefill発火、小T fallback、採択・棄却後の進行、採択率を確認。accepted/proposedの比でONの低下が2.0 pp以内か判断。両側ともMMQログと既存traceを有効にしたため、D5Cのログなし値124.19→161.93 PP、11.18→11.12 TGは参考。実測の速度分離が必要なら追加承認。12/20既報のAboveToleranceは保持。
- **B06**　両条件HOLD。将来w74同一ソースのPPL EXE/implを隔離先で固定し、既存Job/監視で適格化後に48 chunk各1。先頭の完全chunk、196,608処理、98,256採点、ofs 0,4096,…、累積NLL/PPLと最終値を照合。相対差 `100*(ON/OFF−1)` が+0.5%以内。D4A02 +0.1151%参考。閾値近接や差があればレビュー。
- **B07**　4入力各1ペア。正答はZIP内 `B07-KEYS` の固定ファイル。一行 `Qnn=VAL-…` を完全一致、欠落は誤答、複重・無効形式は要レビュー。D3同一入力の各側3回と設問別に照合。1110A Q06、1113B Q08、1114A Q04/Q06の既知退行を含む。1025_Aは既存14/14の対照。新規悪化とOFF変化をレビューし、D3全体の品質HOLDは別判断。
- **B08**　B02 IQ3の結果を再利用。Gemma ROCm/Vulkanの61/61とVulkan FASTの49/49配置・正常応答・回復を確認。G4の32k参照はGemma ROCm 186.30/9.03 tok/sで、同一長・同一配置のTG/PPに5%基準を適用する。今回の短文は機能確認。Originalはmmap候補とCPU joined PLE配置の要件を保持し、容量適格化までHOLD。

Pythonが利用できる環境では、展開済みレビューZIP内のファイルを用いて `python score-quality.py 1110a <OFFのcli.stdout> <ONのcli.stdout>` を実行できる。残りのキーは `1113b`、`1114a`、`1025a`。PPLは将来取得した両側の累積ログを `ppl` で入力する。採点器の出力は安全判定と併せて確認する。

## ログZIPと引き継ぎ

各runまたは一連の終了後、承認記録、管理者の原件、`preflight.json`、`conditions.json`、`result.json`、CLI・Job・RAM・Resource・ADLX・イベントの全証跡を保全してから新規ZIPにする。

```powershell
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$zip = Join-Path $root "e2c2-results-$stamp.zip"
Get-ChildItem -LiteralPath "$root\runs" -File -Recurse | Get-FileHash -Algorithm SHA256 |
    Export-Csv -LiteralPath "$root\runs\inventory-$stamp.csv" -NoTypeInformation -Encoding UTF8
Compress-Archive -LiteralPath "$root\runs" -DestinationPath $zip
Get-FileHash -LiteralPath $zip -Algorithm SHA256
```

運用者はZIPの絶対パスとSHA、実施順、HOLD理由、管理者記録と最終System/ApplicationカーソルをCodexへ引き継ぐ。所有者側でw74のHEAD/tree/cleanと両Releaseの固定ハッシュ、監視側コミット・配布ファイルを再点検する。その後の正式PASS・採用はレビューで判断する。
