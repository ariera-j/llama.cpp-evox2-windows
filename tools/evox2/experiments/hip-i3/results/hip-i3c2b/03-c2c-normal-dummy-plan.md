# 3. C2-C 通常dummy試験の実行条件案（承認JSON未作成・未転送）

## 3.1 固定値

- **scope**: `non-model`（`runs=1`、一回限りの一意 `run_id`）
- **Python**: `C:\Python314\python.exe`（SHA-256: `e67f33a86fc64a07798a136af126f38a8e0d3c0a25787c635fb1678c2b66b12a`）
- **SID**: `S-1-5-21-2646714695-1461090815-2049974805-1003`
- **承認配置先（EVO-X2）**: `C:\llama-build\automation\hip-i3b2\approvals\<run-id>.json`
- **出力先（EVO-X2）**: `C:\llama-build\_logs\codex\hip-i3b2\<run-id>`

## 3.2 期限候補（C2-Aより維持）

- `lease_ms=5000`, `renew_ms=1000`, `heartbeat_ms=7500`, `heartbeat_interval_ms=250`, `ready_ms=5000`
- `ram_gap_ms=1000`, `monitor_gap_ms=4500`, `adlx_gap_ms=4500`
- `grace_ms=5000`, `exit_confirm_ms=5000`, `max_sample_ms=1000`, `wall_ms=60000`

## 3.3 実行コマンド案

1. `python3 review/hip-i3b2-1/run_hip_i3_load.py new-id` で一意の `<run-id>` を発行する。
2. 承認JSONを作成し、同一バイトをローカルおよびEVO-X2 `approvals\<run-id>.json` に配置する。
3. コントローラー実行：
   ```sh
   PYTHONDONTWRITEBYTECODE=1 python3 review/hip-i3b2-1/run_hip_i3_load.py non-model \
     --approval <local-approval-json> \
     --approval-sha <approval-sha256> \
     --python-exe 'C:\Python314\python.exe' \
     --out-root <new-local-out-dir>
   ```
4. 独立再生監査：
   ```sh
   PYTHONDONTWRITEBYTECODE=1 python3 review/hip-i3b2-1/audit_hip_i3_load.py \
     <new-local-out-dir>/<run-id> <local-approval-json> <manifest> <new-result> \
     --approval-sha <approval-sha256>
   ```

## 3.4 合格条件

- `behavior=normal`、`ready`/`start`/実終了 `0`
- 同一PIDおよびcreation FILETIME、終了ハンドル確認
- raw 5ファイル（`supervisor.jsonl`, `driver.jsonl`, `driver-config.json`, `child.stdout.log`, `child.stderr.log`）の両端SHA-256一致
- `audit_hip_i3_load.py` で `NON_MODEL_PASS monitor_source=synthetic`
- 終了後の残留プロセスなし
