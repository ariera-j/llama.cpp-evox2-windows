# 残留プロセス・実機状態確認結果（Phase A1）

- 確認時刻: `2026-12-20T09:21:58.8014968Z`
- Boot (`Kernel-General 12`): RecordID `78479` / `2026-12-20T03:04:12.5000000Z`（`2026-12-20 12:04:12.500 JST`）
- メモリ (`GlobalMemoryStatusEx`):
  - 物理 RAM: 総 `31.647 GiB` / 空き **`25.102 GiB`**（`memory_load_pct = 20`）
  - コミット: 総 `127.647 GiB` / 空き **`118.559 GiB`**
- イベント最新カーソル:
  - `System`: `78667`（B05 OFF 終了時 `78667` から差分 0）
  - `Application`: `53443`（B05 OFF 終了時 `53398` から差分 45: Security-SPP 6 件 + WER 1001 39 件）
- 実運用・ステージ対象ハッシュ:
  - `e2c2-20261220\Invoke-Attended.ps1`: `6329632921a284ba887c3601f94d0f58c84ae4e2c4b8dc1d30a272153be71ac1`（一致）
  - `e2c2-20261220\Read-PpEventDelta.ps1`: `afe2b1268b0c29cfe943ef7e0e8f34920a0ed0dacf7b9f76bc3fb88907ab472d`（一致）
  - `e2c2-20261220-r1d-stage\Invoke-Attended.ps1`: `6e51f3d0d7506e9ee2f3eee32df04f575e8a0cc934948da25643dc1cb8a665d4`（一致）
  - `e2c2-20261220\runs\e2c2-b05-off-001\result.json`: `e81ac7c8375c82a429396107f5d4e86a4ba691f0fdf2f613621b71c66d514883`（保全）

## プロセス一覧（`Get-Process`）

| PID | 名前 | 開始 UTC | パス | WS (MiB) | 判定 |
|---:|---|---|---|---:|---|
| 5464 | `cmd` | `2026-12-20T09:21:53.1445657Z` | `c:\windows\system32\cmd.exe` | 7.89 | 今回の SSH 実行親 |
| 3440 | `powershell` | `2026-12-20T09:21:53.1726234Z` | `C:\windows\System32\WindowsPowerShell\v1.0\powershell.exe` | 81.12 | 今回の `check-phase-a-r1d-r1.ps1` |
| 17964 | `cmd` | `null` | `null` | 2.96 | 別セッション（`evox2-runner` から詳細不可視・未終了） |
| 2552 | `powershell` | `null` | `null` | 191.81 | 別セッション（`evox2-runner` から詳細不可視・未終了） |
| 4896 | `powershell` | `null` | `null` | 196.06 | 別セッション（`evox2-runner` から詳細不可視・未終了） |
| 9560 | `powershell` | `null` | `null` | 124.46 | 別セッション（`evox2-runner` から詳細不可視・未終了） |

- `llama-cli` / `llama-server` / `adlx` / `python` / `wscript` / `cscript`: **0 件**。
- CIM `Win32_Process` クエリは既知制約どおり 5 秒タイムアウト（`タイム アウトです`）。
- 別セッションの `cmd`/`powershell` 4 件は R1D 残留と断定できないため、無断終了していない。B05 ON 開始前に `ai` 対話セッション上で不要な残留がないことを確認すること。
