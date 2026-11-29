# 1. 事前監査記録・D4 Fault Capsule情報・転送前後照合

## 1.1 EVO-X2 事前監査

- **Python**: `C:\Python314\python.exe`（`Python 3.14.9`、SHA-256 `e67f33a86fc64a07798a136af126f38a8e0d3c0a25787c635fb1678c2b66b12a`）
- **python314.dll**: SHA-256 `6a0abe3e09cf7896c54b5b065c9a268f6545d3ca93437f7e55b9f8258bf0bc18`
- **実行ユーザー / SID**: `S-1-5-21-2646714695-1461090815-2049974805-1003`
- **配置済み14ファイル**: B2-1 `SHA256SUMS` と全件一致
- **ディレクトリ / reparse**: `hip-i3b2`, `fault-approvals`, `_logs\codex\hip-i3b2` いずれも `REPARSE=False`
- **未使用確認**: `1e10aae80eec46278a9e30f5a979251c` は `APP=False`, `LOG=False`
- **競合プロセス**: `COMPETING_PROCS=0`
- **OS起動時刻**: `2026-11-28T11:39:40.0575102+09:00`
- **P-MODE**: `Performance`（`RawValue=1`）
- **物理RAM / コミット**: `PhysicalAvailable=26,704,801,792 B`（24.871 GiB >= 16 GiB）、`Commit=9,686,016,000 B`（9.021 GiB / Limit `137,060,225,024 B`, 7.07%）

## 1.2 D4専用 Fault Capsule

- **run_id**: `1e10aae80eec46278a9e30f5a979251c`
- **scope / scenario**: `windows-dummy-fault` / `disconnect-cooperative`
- **内側approval**: `scope=non-model`, `runs=1`, `expires_utc=1795967911`
- **limits / deadlines**: D1〜D3と同一（`lease_ms=5000`, `renew_ms=1000`, `heartbeat_ms=7500`, `heartbeat_interval_ms=250`, `ready_ms=5000`, `grace_ms=5000`, `exit_confirm_ms=5000`, `wall_ms=60000`, `max_sample_ms=1000`, `ram_gap_ms=1000`, `monitor_gap_ms=4500`, `adlx_gap_ms=4500`）
- **ローカル原本**: `review/hip-i3c2d4/capsules/1e10aae80eec46278a9e30f5a979251c.json`
- **転送前SHA-256**: `2ae7b80b1098ab32e27acceef629e4879a644368ff2a4c19fd69585afb95d307`
- **EVO-X2配置先**: `C:\llama-build\automation\hip-i3b2\fault-approvals\1e10aae80eec46278a9e30f5a979251c.json`
- **転送後SHA-256**: `2ae7b80b1098ab32e27acceef629e4879a644368ff2a4c19fd69585afb95d307`（一致）
- **契約検査**: `fault-approval.schema.json`、`approval.schema.json`、`capsule()`、`fault_pins()` すべて通過
