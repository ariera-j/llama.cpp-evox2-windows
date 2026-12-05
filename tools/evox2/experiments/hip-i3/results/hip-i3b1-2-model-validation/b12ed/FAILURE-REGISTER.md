# FAILURE-REGISTER：HIP-I3-B1-2E-D 記録

---

## F-B1-2E-D-01：`~llama_context` の `ROCm_Host compute buffer` サイズ不一致警告の再発（非致命）

- **重要度**: Low（32k / 64k ともに `Status = OK`, `ExitCode = 0`, 出力・回復正常）
- **観測事実**:
  - **32k (`stderr.log` L351)**: `W ~llama_context: ROCm_Host compute buffer size of 435.0703 MiB, does not match expectation of 56.7239 MiB`
  - **64k (`stderr.log` L414)**: `W ~llama_context: ROCm_Host compute buffer size of 435.0703 MiB, does not match expectation of 73.1927 MiB`
- **傾向**: B1-2E-C (`c=2048`, `425.23 MiB` vs `41.28 MiB`) に続き、32k・64k でも終了時に約 `435.07 MiB` のホスト側 compute buffer 確保と予定値との不一致警告が再発した。

---

## F-B1-2E-D-02：`ResourceMonitorStatus = Partial`（Background CPU 未取得・64k 一部 PID GPU 行 Partial）

- **重要度**: Low（メモリ・VRAM・回復判定への影響なし）
- **観測事実**:
  - 32k / 64k ともに `BackgroundProbeStatus = CpuUnavailable` により `ResourceMonitorStatus = Partial`。
  - 64k の `resources.csv`（全 144 行）では 10 行（行 75, 85, 92, 93, 95, 97, 105, 110, 119, 122）で `PerfMonPidGpuStatus = Partial` が発生（残り 134 行は `Complete`、32k は全行 `Complete`）。
  - `AdlxMonitorStatus`（32k: 112行 / 64k: 187行）および `RamDetailStatus`（32k: 941行 / 64k: 1,497行）は全件 `Complete`。

---

## （参照）前工程 B1-2E-C の事象引き継ぎと本工程での解消

- 前工程 B1-2E-C の `b12ec_run_short.ps1` 後処理 `ConvertTo-Json` ハング（PID 9856）について、本工程では当該スクリプトを再利用せず `Invoke-BenchmarkMatrix.ps1` を直接使用し、`local.codex.psd1` 埋め込みも排除したことで再発なく完了した。
- B1-2E-C 終了時残留プロセス停止後の回復は、本工程開始前の `b12ed_precheck.json`（空き RAM `27.61 GiB`, Commit `7.51 GiB`, ADLX VRAM `393 MB`）にて原証跡として確定した。
