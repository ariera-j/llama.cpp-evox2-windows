# 2. 通常dummy試験 実行結果・時系列・事後確認

## 2.1 Controller実行コマンドと終了コード

```bash
PYTHONDONTWRITEBYTECODE=1 python3 review/hip-i3b2-1/run_hip_i3_load.py non-model \
  --approval review/hip-i3c2c/e255b38bedab46d4b1af0805dc2a716b.approval.json \
  --approval-sha 90c4839ea60d4ea72e7ad48057583ff45884c3099eb66535da60b45b654ac843 \
  --python-exe 'C:\Python314\python.exe' \
  --out-root review/hip-i3c2c/runs
```

- **開始時刻**: `2026-11-30T00:03:59,581908261+09:00`
- **終了時刻**: `2026-11-30T00:04:02,124845672+09:00`（約2.54秒）
- **終了コード**: `0`
- **出力**: `NON_MODEL_PASS monitor_source=synthetic verified_scope=dummy_supervision review/hip-i3c2c/runs/e255b38bedab46d4b1af0805dc2a716b`

## 2.2 PID・creation FILETIME・時系列（`GetTickCount64` ms）

- **Supervisor**: PID `13128`、creation FILETIME `134404382426816157`
- **Dummy Child**: PID `6244`、creation FILETIME `134404382427897771`（`spawn`, `ready`, `driver_ready`, `exit` で全一致）

| `ticks_ms` | 記録元 | イベント | 主な内容 |
|---:|---|---|---|
| `131075015` | `supervisor.jsonl` | `supervisor`, `config`, `challenge`, `sample` | nonce `a403b6d1853790fbb22f76762a17c0bc`, `first_lease_deadline_ms=131080015`, 合成監視3系統 |
| `131075031` | `supervisor.jsonl` | `lease`, `spawn` | `lease_deadline_ms=131080015`, `wall_deadline_ms=131135031`, `ready_deadline_ms=131080031` |
| `131075093` | `driver.jsonl` | `driver_ready` | `pid=6244`, `process_start_100ns=134404382427897771` |
| `131075109` | `supervisor.jsonl` | `ready`, `heartbeat`, `start` | `start_ms=131075109`, `last_beat_ms=131075109` |
| `131075265` | `supervisor.jsonl` | `sample` (`ram`) | 合成RAMサンプル更新 |
| `131075281` | `driver.jsonl` / `supervisor.jsonl` | `driver_end`, `exit` | `exit_code=0`, `from_phase=running`, `elapsed_ms=250` |

- `stop=null`, `terminate=null`, `faults=[]`, `child.stdout.log` = `dummy start\r\n`（13 bytes）、`child.stderr.log` = 0 bytes。

## 2.3 独立再判定および事後確認

```bash
PYTHONDONTWRITEBYTECODE=1 python3 review/hip-i3b2-1/audit_hip_i3_load.py \
  review/hip-i3c2c/runs/e255b38bedab46d4b1af0805dc2a716b/raw \
  review/hip-i3c2c/runs/e255b38bedab46d4b1af0805dc2a716b/approval.json \
  review/hip-i3c2c/runs/e255b38bedab46d4b1af0805dc2a716b/remote-manifest.json \
  review/hip-i3c2c/runs/e255b38bedab46d4b1af0805dc2a716b/independent-result.json \
  --approval-sha 90c4839ea60d4ea72e7ad48057583ff45884c3099eb66535da60b45b654ac843
```

- 終了コード: `0`、`independent-result.json` は `result.json`（578 bytes）と完全一致。
- EVO-X2事後確認：
  - `C:\llama-build\_logs\codex\hip-i3b2\e255b38bedab46d4b1af0805dc2a716b.raw-manifest.json` 存在、raw 5ファイルのサイズ・SHA-256が回収側と全件一致。
  - `POST_PROCS=0`（残留プロセスなし）。
  - `PhysicalAvailable=26,754,633,728 B`（24.917 GiB）、`Commit=9,679,253,504 B`（9.014 GiB / 7.06%）、`PMODE=Performance`。
