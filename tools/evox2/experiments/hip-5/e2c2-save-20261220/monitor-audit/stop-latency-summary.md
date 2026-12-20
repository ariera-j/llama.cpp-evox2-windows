# 停止遅延実測サマリー（`T14` / `Evox2LocalSafetyChild`）

実行環境: EVO-X2 Windows PowerShell 5.1 / 隔離ステージ `C:\llama-build\automation\e2c2-20261220-r1d-r1-stage`

## 1. 安全停止ケース（`Start-Sleep -Seconds 10` ダミー子）

| ケース | `stop_reason` | `grace_wait_ms` | `total_gate_ms` | `terminate_ok` | `job_query_ok` | `residual_pids` |
|---|---|---:|---:|---|---|---|
| `resource_exit0_cli_running_1` | `monitor_ended` | 50 | 70.130 | true | true | `[]` |
| `resource_exit0_cli_running_2` | `monitor_ended` | 50 | 67.599 | true | true | `[]` |
| `resource_exit0_cli_running_3` | `monitor_ended` | 50 | 60.778 | true | true | `[]` |
| `adlx_exit3_cli_running_1` | `monitor_ended` | 0 | 0.832 | true | true | `[]` |
| `adlx_exit3_cli_running_2` | `monitor_ended` | 0 | 0.691 | true | true | `[]` |
| `adlx_exit3_cli_running_3` | `monitor_ended` | 0 | 0.696 | true | true | `[]` |

- `resource_exit0_cli_running`: 平均 `66.169 ms`（最大 50 ms 猶予 + 再確認 + 停止処理）
- `adlx_exit3_cli_running`: 平均 `0.740 ms`（猶予 0 ms で即時安全停止）

## 2. 正常終了競合ケース（`cmd.exe /c exit 0` ダミー子）

| ケース | `stop_reason` | `stop_called` | `hold_required` | `grace_resolved` | `immediate_exited` | `child_exit` | `job_query_ok` | `residual_pids` |
|---|---|---|---|---|---|---|---|---|
| `resource_exit0_cli_fast_exit_1` | `null` | false | false | true | false | 0 | true | `[]` |
| `resource_exit0_cli_fast_exit_2` | `null` | false | false | true | false | 0 | true | `[]` |
| `resource_exit0_cli_fast_exit_3` | `null` | false | false | true | false | 0 | true | `[]` |

全 9 試行で Job 残留 PID 0、クエリ正常を確認。
