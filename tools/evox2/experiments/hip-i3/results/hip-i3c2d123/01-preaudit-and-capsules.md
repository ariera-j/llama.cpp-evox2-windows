# 1. 事前監査記録・3 Fault Capsule情報・転送前後照合

## 1.1 EVO-X2 事前監査

- **Python**: `C:\Python314\python.exe`（`Python 3.14.9`、SHA-256 `e67f33a86fc64a07798a136af126f38a8e0d3c0a25787c635fb1678c2b66b12a`）
- **python314.dll**: SHA-256 `6a0abe3e09cf7896c54b5b065c9a268f6545d3ca93437f7e55b9f8258bf0bc18`
- **実行ユーザー / SID**: `S-1-5-21-2646714695-1461090815-2049974805-1003`
- **配置済み14ファイル**: B2-1 `SHA256SUMS` と全件一致
- **ディレクトリ / reparse**: `hip-i3b2`, `fault-approvals`, `_logs\codex\hip-i3b2` いずれも `REPARSE=False`
- **3 run ID未使用確認**: いずれも `APP=False`, `LOG=False`
- **競合プロセス**: `COMPETING_PROCS=0`
- **OS起動時刻**: `2026-11-28T11:39:40.0575102+09:00`
- **P-MODE**: `Performance`（`RawValue=1`）
- **物理RAM / コミット**: `PhysicalAvailable=26,724,003,840 B`（24.889 GiB >= 16 GiB）、`Commit=9,697,189,888 B`（9.031 GiB / Limit `137,060,225,024 B`, 7.08%）

## 1.2 Fault Capsule 一覧と転送前後SHA-256照合

共通条件：`schema=1`, `scope=windows-dummy-fault`, 内側 `scope=non-model`, `runs=1`, `expires_utc=1795968880`, `wall_ms=60000`, `heartbeat_ms=7500`, `max_sample_ms=1000`, `lease_ms=5000`, `renew_ms=1000`, `heartbeat_interval_ms=250`, `ready_ms=5000`, `ram_gap_ms=1000`, `monitor_gap_ms=4500`, `adlx_gap_ms=4500`, `grace_ms=5000`, `exit_confirm_ms=5000`。`pins` には通常7本 + 故障2本 + `python.exe` + `python314.dll` を固定。

| ケース | scenario | run_id | 転送前SHA-256（ローカル） | 転送後SHA-256（EVO-X2） | 契約検査 |
|---|---|---|---|---|---|
| **D1** | `eof-cooperative` | `8756ba181b134a1aa62ee2333bcfb4f2` | `ac08eee4ec44cf3e5577a89018009f1a21e3fb1fe86edafce6afde840fcd42ad` | `ac08eee4ec44cf3e5577a89018009f1a21e3fb1fe86edafce6afde840fcd42ad` | 一致・通過 |
| **D2** | `lease-cooperative` | `04a042e8aa3548b6867a8491a97f8fd8` | `7fe9d12584e7e2ff2692f6d51ad1b8e427985925660c4a4a6bf009299d7488c4` | `7fe9d12584e7e2ff2692f6d51ad1b8e427985925660c4a4a6bf009299d7488c4` | 一致・通過 |
| **D3** | `lease-hang` | `78888c506c5c4d909f9624c06736c397` | `d64f7d28219d536341201537bb6bcaf95695db74bb92a48f15838fe019cbf16e` | `d64f7d28219d536341201537bb6bcaf95695db74bb92a48f15838fe019cbf16e` | 一致・通過 |
