# FAILURE-REGISTER：HIP-I3-B1-2E-B2 独立レビュー追記および HIP-I3-B1-2E-C 記録

---

## 1. B1-2E-B2 に関する独立レビュー追加所見（旧 FAIL 記録は未変更のまま追記）

### F-B1-2E-B2-01（追記）：ADLX 時計ドメインと QPC 換算差

- ChatGPT 独立レビューにより、B2（RunId: `19a0a5b28bab254285d29d2879621e2a`）の行82（`adlx_timestamp_ms = 5794410`, `received_ms = 5794375`, 対応 `QPC = 57944104029`, `frequency = 10000000`）において：
  - ADLX と QPC 換算値の差は **約 `-0.403 ms`**。
  - 全 111 サンプルにおける ADLX と対応 QPC 換算値の差は **約 `-50.507 〜 -0.141 ms`**。
- ADLX 時計ドメインの確認・変換方式改善および不要な 220 秒完走待ちの解消は、後日の共通ツール整備課題として保存（本ターンでは現行時計契約を変更していない）。

### F-B1-2E-B2-03（独立レビュー追加所見）：B2 個別診断における RAM 回復未達

- ChatGPT 独立レビューにより、B2 の既存 `monitor-evidence.jsonl` の正常取得行に対し固定 `recovery_status()` を個別適用した結果：
  - **RAM**: `post_coverage = true`, `final_recovery = false`, `sustained_recovery = false`
  - 最終 RAM サンプルは pre baseline に対して **使用 RAM `+589.0 MiB`**、**commit `+88.43 MiB`** であり、現行許容 `128 MiB` を超過していた。
  - host および ADLX は個別診断で回復条件成立（ただし完全な `audit_live` の PASS ではない）。
- **B1-2E-C 開始前の実測解消確認**: B1-2E-C 実行直前の 6 サンプル（`b12ec_preflight.json`）では、B2 pre baseline に対して **使用 RAM `-474.99 〜 -476.81 MiB`**、**commit `-172.98 〜 -177.80 MiB`** となっており、時間経過により完全に回復済みであることを確認した。また B1-2E-C 推論直後の `RamDetail` では `RamDetailSystemRecovery = WithinTolerance`（終了差 `+19.5 MiB` / Commit 差 `-53.7 MiB`）で即座に回復した。

---

## 2. B1-2E-C 実施中に観測された事象

### F-B1-2E-C-01：外側補助スクリプト `b12ec_run_short.ps1` の後処理 `ConvertTo-Json` ハング・残留 PID 9856 回収

- **重要度**: Medium（推論本体および `Measure-LlamaCli.ps1` の全ログ・回復には影響なし。補助スクリプトの後処理バグ）
- **発生状況**:
  - `Measure-LlamaCli.ps1` 自体は `11:22:40` 頃に `Status: OK`, `ExitCode: 0`, `RamDetailSystemRecovery: WithinTolerance` で完全終了していた。
  - その後、`b12ec_run_short.ps1` 末尾で `ConvertTo-Json -Depth 8` を実行した際、`local.codex.psd1` 読み込みまたはパイプラインオブジェクトが巨大化（別テスト `Depth 6` で `local_codex` が `47.7 MB` / JSON 全体 `96 MB` に膨張）し、`powershell.exe`（PID `9856`）が `WorkingSet 26.8 GB / Private 46.6 GB` を消費したまま応答しなくなった。
- **対処・回復確認**:
  - ローカル側 SSH タスクをキャンセル後、当方セッションが起動した当該残留 PowerShell プロセス（PID `9856`）のみを `Stop-Process -Id 9856 -Force` で安全終了。
  - 2秒後の `Get-Evox2SystemMemory` にて、物理 RAM 空き `26,176,770,048 B` (`24.38 GiB`)、Commit `11,623,350,272 B` (`10.83 GiB`, `8.48%`) への回復を確認済み。推論・監視プロセス残留は `0` 件。

### F-B1-2E-C-02：`~llama_context` の `ROCm_Host compute buffer` サイズ不一致警告（非致命）

- **重要度**: Low（推論出力・終了コード 0・回復に異常なし）
- **観測ログ（`stderr.log` L278）**:
  - `W ~llama_context: ROCm_Host compute buffer size of 425.2262 MiB, does not match expectation of 41.2845 MiB`
- **注記**: 32k/64k 計測時にもホスト側 compute バッファ消費量として監視対象に含める。

### F-B1-2E-C-03：`ResourceMonitorStatus = Partial`（バックグラウンド CPU 計測のみ未取得）

- **重要度**: Low（PID WDDM GPU 監視・ネイティブメモリ監視は全 96/96 行 `Complete`）
- **観測事実**: `summary.csv` で `ResourceMonitorStatus = Partial`、`BackgroundProbeStatus = CpuUnavailable`、`BackgroundCpuKnownCount = 0`。一方 `resources.csv` の `PerfMonPidGpuStatus` および `NativeMemoryStatus` は全 96/96 行で `Complete`、`AdlxMonitorStatus = Complete` (125行)、`RamDetailStatus = Complete` (964行)。
