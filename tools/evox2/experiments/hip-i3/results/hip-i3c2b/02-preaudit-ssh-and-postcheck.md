# 2. 実行前監査・SSH実行コマンド・試験結果・事後プロセス確認

## 2.1 実行前監査

1回のSSHコマンド内で以下を検証し、異常時は即座に `throw` してテストを起動しない構造で実行した。

- **Python**: `C:\Python314\python.exe`（`Python 3.14.9`、SHA-256 `e67f33a86fc64a07798a136af126f38a8e0d3c0a25787c635fb1678c2b66b12a`）
- **SID**: `S-1-5-21-2646714695-1461090815-2049974805-1003`（C2-Aと一致）
- **Staging**: `C:\llama-build\automation\hip-i3b2`（`ReparsePoint=False`、14ファイル全件SHA-256一致）
- **競合プロセス**: `PRE_PROCS=0`（`python|llama|evox2|dummy` なし）

## 2.2 SSH実行コマンドと実終了コード

```sh
ssh -F /dev/null -o BatchMode=yes -o ControlMaster=no -o ControlPath=none -o StrictHostKeyChecking=yes -o IdentitiesOnly=yes -o ForwardAgent=no -i /home/antigravity/.ssh/id_ed25519_evox2 evox2-runner@192.168.240.38 "powershell -NoProfile -NonInteractive -ExecutionPolicy RemoteSigned -Command \"...\""
```

- **SSH終了コード**: `0`
- **`unittest` 実終了コード（`$LASTEXITCODE`）**: `0`

## 2.3 `WindowsNative` 試験結果・所要時間

- **開始時刻**: `2026-11-29T23:12:47.1712489+09:00`
- **終了時刻**: `2026-11-29T23:12:48.2184557+09:00`
- **テスト実行時間**: `0.003s`（PowerShell計測区間 約1.05秒）
- **実行件数**: 1件（`test_run_hip_i3_load.WindowsNative.test_native_manual_auto_and_collision`）
- **結果**: **1 PASS / 0 FAIL / 0 ERROR / 0 SKIP**（`OK`）
- **原ログ**: [windows-native-raw.log](windows-native-raw.log)

## 2.4 終了後の残留プロセス確認

- テスト終了直後に `Get-Process | Where-Object { $_.ProcessName -match '^(python|llama|evox2|dummy)' }` を実行し、`POST_PROCS=0`（残留プロセスなし）を確認した。
