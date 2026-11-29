# 2. 各ケース実行・時系列集計・事後監査

## 2.1 実行コマンド（共通形式）

```bash
PYTHONDONTWRITEBYTECODE=1 python3 review/hip-i3b2-1/windows_dummy_fault_harness.py controller \
  --capsule review/hip-i3c2d123/capsules/<run-id>.json \
  --approval-sha <capsule-sha256> \
  --python-exe 'C:\Python314\python.exe' \
  --out-root review/hip-i3c2d123/runs
```

独立再判定：

```bash
PYTHONDONTWRITEBYTECODE=1 python3 review/hip-i3b2-1/windows_dummy_fault_harness.py replay \
  --raw review/hip-i3c2d123/runs/<run-id>/raw \
  --capsule review/hip-i3c2d123/runs/<run-id>/fault-capsule.json \
  --manifest review/hip-i3c2d123/runs/<run-id>/remote-manifest.json \
  --result review/hip-i3c2d123/runs/<run-id>/independent-result.json \
  --approval-sha <capsule-sha256>
```

## 2.2 PID・creation FILETIME

| ケース | Supervisor `[PID, FILETIME]` | Child `[PID, FILETIME]` | `spawn` / `driver_ready` / `exit` / `terminate` 一致 |
|---|---|---|---|
| **D1** | `[12680, 134404389443878170]` | `[12700, 134404389445048453]` | 全一致 |
| **D2** | `[11556, 134404390281738600]` | `[14300, 134404390282873345]` | 全一致 |
| **D3** | `[5364, 134404390812782292]` | `[16144, 134404390813923726]` | 全一致（`terminate` 対象も一致） |

## 2.3 時系列集計（`GetTickCount64` ms）

| 項目 | D1 (`eof-cooperative`) | D2 (`lease-cooperative`) | D3 (`lease-hang`) |
|---|---:|---:|---:|
| `supervisor` 開始 | `131776734` | `131860515` | `131913609` |
| `initial lease` | `131776750` (dl `131781734`) | `131860531` (dl `131865515`) | `131913640` (dl `131918640`) |
| `child spawn` | `131776750` | `131860531` | `131913640` |
| `driver_ready` | `131776812` | `131860593` | `131913703` |
| `first heartbeat` | `131776828` | `131860609` | `131913703` |
| `start` | `131776828` | `131860609` | `131913703` |
| `challenge` / `lease` 回数 | `2` / `1` | `2` / `1` | `2` / `1` |
| `heartbeat` 回数 | `4` | `20` | `20` |
| 最終 `lease deadline` | `131781734` | `131865515` | `131918640` |
| `stop` | `131777750` (`upstream disconnected`) | `131865515` (`upstream lease expired`) | `131918640` (`upstream lease expired`) |
| `stop_set` | `131777750` | `131865515` | `131918640` |
| `grace deadline` | `131782750` | `131870515` | `131923640` |
| `terminate` | なし | なし | `131923640` |
| `exit` | `131777765` | `131865531` | `131923640` |
| `exit confirmation deadline` | `131787750` | `131875515` | `131928640` |
| `child` 実終了コード | `2` | `2` | `125` |
| `stop` -> `exit` | `15 ms` | `16 ms` | `5000 ms` |
| `grace deadline` -> `terminate` | — | — | `0 ms` |
| `terminate` -> `exit` | — | — | `0 ms` |

- 全3ケースとも `driver.jsonl` には `driver_ready` のみ記録され（105 bytes）、正常終了パスではないため `driver_end` は出力されない。
- D1〜D3では `child_active` 後に故障注入（stdin閉鎖または2回目nonce応答停止）を行ったため、成立したleaseは初期lease 1回のみ（周期的lease更新は2回目以降を意図的に停止）。heartbeatは各ケースで複数回（4回 / 20回 / 20回）成立した。

## 2.4 事後監査（EVO-X2実機状態）

| ケース | raw 5件 / `.raw-manifest.json` | 残留プロセス | OS起動時刻 | P-MODE | 事後空きRAM (GiB) | 事後Commit (GiB / %) |
|---|---|---|---|---|---:|---:|
| **D1** | 5/5一致 / あり | `POST_PROCS=0` | `2026-11-28T11:39:40.0575102+09:00` | `Performance` | `24.890` | `9.025` (`7.07%`) |
| **D2** | 5/5一致 / あり | `POST_PROCS=0` | `2026-11-28T11:39:40.0575102+09:00` | `Performance` | `24.883` | `9.026` (`7.07%`) |
| **D3** | 5/5一致 / あり | `POST_PROCS=0` | `2026-11-28T11:39:40.0575102+09:00` | `Performance` | `24.893` | `9.021` (`7.07%`) |

- 監督用namedイベントの事後Win32 `OpenEventW` 残存確認は未実施（`POST_PROCS=0` により全ハンドル保持プロセスが終了していることを確認済み）。
- 事後実機RAM/commitは実測値であり、原ログ内の `monitor_source=synthetic` とは区別する。
