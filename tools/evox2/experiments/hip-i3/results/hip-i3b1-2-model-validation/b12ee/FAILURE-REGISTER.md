# FAILURE-REGISTER：HIP-I3-B1-2E-E 記録

---

## F-B1-2E-E-01：`UnslothOriginal` ロード中の一過性物理 RAM 空き低下（`MinAvailGiB = 0.004 GiB`）

- **重要度**: Informational / Observation（OOM・異常終了・重大イベントなし、完了後 `28.404 GiB` へ即時回復）
- **観測事実**:
  - `UnslothOriginal`（旧3シャード `UD-IQ3_XXS`）は `CPU model buffer size = 27,963.27 MiB`（`27.31 GiB`）をホスト側 RAM に確保する。
  - UMA96GB 構成（OS 側物理 RAM 総量 `31.647 GiB`）上で `--load-mode none` によりロードしたため、`ram-detail.csv` 上で一時的に `AvailableRAMBytes` の最小値が `0.004 GiB` まで低下した（同時点の `CommitTotal` 最大は `89.124 GiB / 127.647 GiB` で、Commit 空きは `38.523 GiB` を維持）。
  - ロード完了後は速やかに解放・調整され、終了時は `28.404 GiB`（開始 `26.967 GiB` 以上）へ回復した。
- **制約の明記**: 標準計測経路（`Invoke-BenchmarkMatrix.ps1` / `Measure-LlamaCli.ps1`）には実行中の `AvailableRAM < 4 GiB` で `llama-cli.exe` を自動強制終了する機能は未実装であり、本事象も `RamDetail` 事後ログで観測されたものである。

---

## F-B1-2E-E-02：`ResourceMonitorStatus = Partial`（Background CPU 未取得・一部 PID GPU 行 Partial）

- **重要度**: Low（メモリ・VRAM・回復判定への影響なし）
- **観測事実**: `summary.csv` で `ResourceMonitorStatus = Partial`（`BackgroundProbeStatus = CpuUnavailable`、`resources.csv` 全 57 行中一部行で `PerfMonPidGpuStatus = Partial`、`NativeMemoryStatus` は全行 `Complete`）。`AdlxMonitorStatus = Complete` (77行)、`RamDetailStatus = Complete`。
