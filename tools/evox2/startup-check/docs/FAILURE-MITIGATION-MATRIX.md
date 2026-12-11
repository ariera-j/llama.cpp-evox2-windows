# 過去の失敗と対応策の対応表

| 過去の失敗パターン / BACKLOG ID | 今回の対策（`Invoke-Evox2StartupCheck.ps1` / `Read-Evox2WerLimited.ps1`） |
|---|---|
| CIM (`Win32_VideoController`, `Win32_Process`, `Win32_OperatingSystem`) タイムアウト・権限エラー (`BL-OPS-02`, 3B-R1) | 非 CIM 経路（`GetPerformanceInfo`, PDH, DXGI, `Kernel-General/12`, `GetTickCount64`, `System.Diagnostics.Process`）を優先使用。 |
| 保護レジストリ・サービスの無条件全件列挙によるアクセス拒否・途中終了 (HIP-5C-2B, 3B) | `services_to_check` と `HKLM:\...\Class\{4d36e968...}\0000`・4 個の再起動待ちキーのみ明示指定して個別 `try/catch`。 |
| サービス不在・アクセス拒否・取得失敗の混同 | `Get-Evox2ErrorCategory` で `service_not_found`, `access_denied`, `timeout`, `missing_or_not_found`, `error` を区別して記録。 |
| 単一項目の失敗で残り全項目が中断 | 各取得項目を `Invoke-Evox2BoundedScriptBlock` で独立実行し、失敗時も残余項目の収集と部分結果保存を継続。 |
| 外部コマンドのハング・時間超過 | `Invoke-TimedExternalProcess` でプロセス単位の `WaitForExit(ms)` + タイムアウト時 `Kill()`、および項目予算時間を強制。 |
| 巨大 `ConvertTo-Json` ハング (`BL-PSB-01`) | イベントは `events-*.jsonl` へ 1 行ずつストリーミング出力し、`max_xml_chars` / `max_message_chars` で上限化。 |
| `Start-Process` での `ExitCode` 欠測 (`BL-PSB-02`) | `Process` オブジェクトで `$handle = $proc.Handle` をキャッシュしてから待機・終了コード取得。 |
| PowerShell 5.1 エンコーディング・予約変数 `$input` (`BL-PSB-03`) | 全 `.ps1`/`.psm1` を UTF-8 BOM 付き・CRLF で保存し、予約変数 `$input` 不使用・PS 7+ 専用構文不使用をテストで検査。 |
| `cp932`/UTF-8 文字化けによる JSON 破損 (`BL-PSB-04`) | `[Console]::OutputEncoding = UTF8` および `[System.IO.File]::WriteAllText` (UTF-8 No BOM) を明示使用。 |
| FILETIME / boot 差分の手計算誤差・欠測補完 | `ConvertFrom-Evox2FileTimeInt64` で 64-bit `Int64` + `[decimal]::Divide(..., 10000000)` による厳密差分算出。欠測識別子は `null` 保持。 |
| イベントカーソル巻き戻り・欠落・取得中新規イベントの見落とし (`BL-EVT-06`) | `previous_cursors` と `observed_start` / `observed_end` / `oldest` を分離保存し、`cursor_rewound` / `log_gap_detected` / `new_during_read` を明記。 |
| 昇格権限結果の通常権限への混同 | 全出力・`collection-status.json` に `elevation_context` (`elevated_admin` / `non_elevated_standard`) を明記。 |
