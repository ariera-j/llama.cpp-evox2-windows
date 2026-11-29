# 3. EVO-X2 Python・PowerShell・SID 読み取り専用確認記録

## 3.1 Python (`C:\Python314\python.exe`)

- **絶対パス**: `C:\Python314\python.exe`
- **SHA-256**: `e67f33a86fc64a07798a136af126f38a8e0d3c0a25787c635fb1678c2b66b12a`（期待値一致）
- **バージョン**: `Python 3.14.9`（`3.14.9 (tags/v3.14.9:ead82c0, Oct 21 2026, 06:26:14) [MSC v.1944 64 bit (AMD64)]`）
- **アーキテクチャ**: `('64bit', 'WindowsPE')`
- **実装**: `CPython`
- **`sys.executable`**: `C:\Python314\python.exe`
- **`sys.prefix` / 標準ライブラリ**: `C:\Python314` / `C:\Python314\Lib\os.py`
- **Python DLL**: `C:\Python314\python314.dll`（SHA-256: `6a0abe3e09cf7896c54b5b065c9a268f6545d3ca93437f7e55b9f8258bf0bc18`）
- **Authenticode署名**: `python.exe` = `Valid`、`python314.dll` = `Valid`
- **ACL**: `C:\Python314`、`python.exe`、`python314.dll` いずれも `REPARSE=False`、`BUILTIN\Users` に `ReadAndExecute, Synchronize`、`NUCBOX_EVO-X2\evox2-runner` に `Deny Write, Delete, DeleteSubdirectoriesAndFiles` が設定されており、実行可能かつ改変不可。
- **GPUモジュールimport**: 未実施。

## 3.2 Windows PowerShell・SID・OpenSSH

- **PowerShell**: `5.1.26100.10068`（`-NoProfile -NonInteractive -ExecutionPolicy RemoteSigned` で `.psm1` 読み込みを確認）
- **ユーザー / SID**: `nucbox_evo-x2\evox2-runner` / `S-1-5-21-2646714695-1461090815-2049974805-1003`
- **SSH接続条件**: `-F /dev/null -o BatchMode=yes -o ControlMaster=no -o ControlPath=none -o StrictHostKeyChecking=yes -o IdentitiesOnly=yes -o ForwardAgent=no -i /home/antigravity/.ssh/id_ed25519_evox2`
- **引用符の注意点**: OpenSSH経由で `powershell -Command "..."` を渡す場合、内側の `\"` は剥離されるため、平文コマンド内のPythonワンライナー等では二重引用符の入れ子を避ける必要がある（実運用スクリプトはファイル配置済みのため安全）。
- **SFTP-backed SCP**: `scp -B` による14ファイルの明示転送が正常完了。
