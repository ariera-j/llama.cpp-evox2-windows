# 7. C2-B〜C2-D4 実行条件案（承認JSON未確定・未転送）

本案は `WINDOWS-NON-MODEL-TEST-PLAN.md` と `README.md` のレビュー候補値、およびC2-Aで確認した実機値に基づく提案であり、承認JSONの確定・転送はまだ行っていない。

## 7.1 固定環境値（全試験共通）

- **Python**: `C:\Python314\python.exe`（SHA-256: `e67f33a86fc64a07798a136af126f38a8e0d3c0a25787c635fb1678c2b66b12a`）
- **実行ユーザーSID**: `S-1-5-21-2646714695-1461090815-2049974805-1003`
- **Staging**: `C:\llama-build\automation\hip-i3b2`
- **出力先**: `C:\llama-build\_logs\codex\hip-i3b2\<run-id>`
- **承認ファイル配置先**:
  - 通常試験（C2-C）: `C:\llama-build\automation\hip-i3b2\approvals\<run-id>.json`
  - 故障注入（C2-D1〜D4）: `C:\llama-build\automation\hip-i3b2\fault-approvals\<run-id>.json`

## 7.2 Windows非モデル試験用 期限値案

Linux実子mock（`ready_ms=5000, lease_ms=1600, grace_ms=700, wall_ms=12000`）はそのまま流用せず、`README.md` のWindows向けレビュー候補値を採用する。ただし `wall_ms` は非モデルdummyのハング境界を短く保つため `60000` ms（60秒）とする。

| パラメータ | 提案値 (ms) | 契約範囲 (`hip_i3_contract.py`) | 根拠 |
|---|---:|---|---|
| `lease_ms` | `5000` | 100..30000 | `README.md` 候補値（SSH往復遅延を考慮） |
| `renew_ms` | `1000` | 20..10000 | `README.md` 候補値（`1000 * 2 < 5000`） |
| `heartbeat_ms` | `7500` | 1..899999 | `README.md` 候補値（`ready_ms < 7500`） |
| `heartbeat_interval_ms` | `250` | 10..5000 | `README.md` 候補値（`250 * 2 < 7500`） |
| `ready_ms` | `5000` | 50..30000 | `README.md` 候補値（Windows CPython起動余裕） |
| `ram_gap_ms` | `1000` | 20..2000 | `README.md` 候補値 |
| `monitor_gap_ms` | `4500` | 2000..10000 | `README.md` 候補値 |
| `adlx_gap_ms` | `4500` | 2000..10000 | `README.md` 候補値 |
| `grace_ms` | `5000` | 50..30000 | `README.md` 候補値 |
| `exit_confirm_ms` | `5000` | 50..30000 | `README.md` 候補値 |
| `max_sample_ms` | `1000` | 1..899998 | `1000 < heartbeat_ms < wall_ms` |
| `wall_ms` | `60000` | 1..900000 | 非モデル試験のハング上限（モデル用900000とは分離） |

## 7.3 各試験の条件・コマンド案

各試験は実行直前に `python3 run_hip_i3_load.py new-id` で一意の `<run-id>`（32桁hex）を発行し、1回限りの承認JSON（`runs=1`、短い `expires_utc`）を作成する。

| 工程 | 種別 / scope | 実行コマンド案 | 期待結果 |
|---|---|---|---|
| **C2-B** | `WindowsNative` イベント試験 | EVO-X2上で `HIP_I3_WINDOWS_EVENT_TEST=1`、`HIP_I3_WINDOWS_TEST_SID=S-1-5-21-2646714695-1461090815-2049974805-1003` を設定し、`C:\Python314\python.exe -E -s -B -m unittest -v test_run_hip_i3_load.WindowsNative` | 1 PASS（3イベントunsignaled新規作成、manual-reset start/stop保持、auto-reset heartbeat消費、同名衝突拒否、既存イベント保全） |
| **C2-C** | 通常dummy（`non-model`, `behavior=normal`） | `python3 run_hip_i3_load.py non-model --approval <approval> --approval-sha <sha> --python-exe 'C:\Python314\python.exe' --out-root <new-dir>` | `ready`/`start`/実終了 `0`、同一PID・creation FILETIME、raw 5ファイル両端SHA一致、`audit_hip_i3_load.py` で `NON_MODEL_PASS monitor_source=synthetic` |
| **C2-D1** | `windows-dummy-fault` / `eof-cooperative` | `python3 windows_dummy_fault_harness.py controller --capsule <capsule> --approval-sha <sha> --python-exe 'C:\Python314\python.exe' --out-root <new-dir>` | `child_active` 後にstdin閉鎖。理由 `upstream disconnected`、`stop_set`、実終了 `2`、grace内・terminateなし、replayで `DUMMY_FAULT_PASS` |
| **C2-D2** | `windows-dummy-fault` / `lease-cooperative` | 同上（別ID・別capsule `lease-cooperative`） | `child_active` 後にnonce応答停止。上流deadline到達、理由 `upstream lease expired`、`stop_set`、実終了 `2`、grace内・terminateなし、replayで `DUMMY_FAULT_PASS` |
| **C2-D3** | `windows-dummy-fault` / `lease-hang` | 同上（別ID・別capsule `lease-hang`） | `lease` 失効 -> `stop_set` -> grace経過 -> 保持ハンドルPID/FILETIME再照合 -> `TerminateProcess` -> 実終了 `125`、replayで `DUMMY_FAULT_PASS` |
| **C2-D4** | `windows-dummy-fault` / `disconnect-cooperative` | 同上（別ID・別capsule `disconnect-cooperative`） | `child_active` 後にcontroller側ローカルSSHのみ切断（自動再接続なし）。初期状態 `UNCONFIRMED`。別承認の読み取り確認でsupervisor/child終了・`<run-id>.raw-manifest.json`・明示raw回収と原因記録 |
