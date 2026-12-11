# 既存ツールの再利用一覧

`STARTUP-CHECK-1` では既存の適格化済みツール・モジュールを変更せず、マニフェスト経由で読み取り専用に再利用する。

| 取得項目 | 再利用元（`rules-main` 固定） | 取得経路・方式 | 変更有無 |
|---|---|---|---|
| OS 起動・稼働時間・異常終了 | `tools/evox2/benchmark/Evox2.OsStartup.psm1` (`Get-Evox2OsStartup`) | `Kernel-General/12` + `GetTickCount64` + `HiberbootEnabled` | 変更なし |
| システム物理 RAM / Commit | `tools/evox2/benchmark/Evox2.Memory.psm1` (`Get-Evox2SystemMemory`) | `psapi.dll!GetPerformanceInfo`（非 CIM） | 変更なし |
| GPU Dedicated / Shared | `tools/evox2/experiments/hip-5/r10-qualification/candidate-source/live/Read-PpGpuHost.ps1` + `PpGpuPdh.cs` | Native PDH (`\GPU Adapter Memory(*)\Dedicated Usage` / `Shared Usage`) + boot 監査 | 変更なし |
| DXGI / LUID / VRAM | `tools/evox2/experiments/hip-5/windows-live-build/r9-stage/dxgi.ps1` | `dxgi.dll!CreateDXGIFactory1` + `IDXGIAdapter1::GetDesc1`（SHA-256 照合付き） | 変更なし |
| P-MODE | `tools/evox2/lib/Evox2.Common.psm1` (`Get-Evox2PModeMetadata`) | 非昇格時 `-ScheduledTaskOnly` (`\Evox2\PModeProbe` COM)、昇格時 `-DirectOnly` | 変更なし |
| イベント差分取得 | `tools/evox2/experiments/hip-5/r10-qualification/candidate-source/r1/Read-PpEventDelta.ps1` 準拠 | `Get-WinEvent` 境界付き `EventRecordID` XPath クエリ | 新規集約（元ファイル不変） |
| 競合プロセス・StartTime | `tools/evox2/experiments/hip-5/r10-qualification/candidate-source/live/Observe-PpPresence.ps1` 準拠 | `System.Diagnostics.Process` 対象名限定フィルタ | 新規集約（元ファイル不変） |
| イベント分類（オフライン） | `tools/evox2/experiments/hip-5/r10-qualification/candidate-source/r1/events.py` | 既存 `EventAudit` 分類器（本ツールでは変更・代替しない） | 変更なし |
