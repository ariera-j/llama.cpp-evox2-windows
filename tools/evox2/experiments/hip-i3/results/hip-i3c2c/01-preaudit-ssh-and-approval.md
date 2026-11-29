# 1. SSH認証条件確認・実行前監査・承認JSON記録

## 1.1 SSH認証条件の事前確認

`run_hip_i3_load.py` の `SSH_OPTIONS` は `-F /dev/null -o BatchMode=yes -o ControlMaster=no -o ControlPath=none -o StrictHostKeyChecking=yes` であり、`IdentitiesOnly=yes`、`ForwardAgent=no`、`-i` を明示しない。

- `ssh -G` の実効設定で `forwardagent no` が既定であることを確認した。
- `BypassSandbox: true` 環境で `ssh-add -L` を実行し、既存の `ssh-agent` に `ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIK5zlrXnD1JTOFXXBWv08mvevveKL1y7RBKrrV7UReSd antigravity@ThinkPad-evox2` の1鍵のみが登録されていることを確認した。
- `run_hip_i3_load.py` と同一の `SSH_OPTIONS` で `evox2-runner@192.168.240.38 "echo SSH_OPTIONS_OK"` を実行し、exit `0` で認証成功することを確認した。秘密鍵の読み取り、固定ツール変更、認証設定変更は行っていない。

## 1.2 実行前監査（EVO-X2）

- **Python**: `C:\Python314\python.exe`（`Python 3.14.9`、SHA-256 `e67f33a86fc64a07798a136af126f38a8e0d3c0a25787c635fb1678c2b66b12a`）
- **SID**: `S-1-5-21-2646714695-1461090815-2049974805-1003`
- **配置済み14ファイル**: B2-1 `SHA256SUMS` と全件一致
- **ディレクトリ / reparse**: `hip-i3b2`, `approvals`, `fault-approvals`, `_logs\codex\hip-i3b2` いずれも `REPARSE=False`
- **未使用確認**: `APP_EXISTS=False`, `LOG_EXISTS=False`
- **競合プロセス**: `COMPETING_PROCS=0`
- **OS起動時刻**: `2026-11-28T11:39:40.0575102+09:00`
- **P-MODE**: `Performance`（`RawValue=1`）
- **実行前メモリ**: `PhysicalAvailable=26,743,750,656 B`（24.907 GiB）、`Commit=9,691,123,712 B`（9.026 GiB / 7.07%）

## 1.3 一回限りの承認JSON

- **run_id**: `e255b38bedab46d4b1af0805dc2a716b`（`run_hip_i3_load.py new-id` で発行）
- **scope**: `non-model`、`runs`: `1`、`expires_utc`: `1795966372`
- **承認SHA-256**: `90c4839ea60d4ea72e7ad48057583ff45884c3099eb66535da60b45b654ac843`
- **契約検査**: `approval.schema.json`（`jsonschema`）および `hip_i3_contract.validate_approval()` ともにPASS
- **Windows配置先**: `C:\llama-build\automation\hip-i3b2\approvals\e255b38bedab46d4b1af0805dc2a716b.json`（転送後 `Get-FileHash` で同一SHA-256を確認）
- **pins**: 通常監督用7ファイル + `C:\Python314\python.exe` + `C:\Python314\python314.dll`
