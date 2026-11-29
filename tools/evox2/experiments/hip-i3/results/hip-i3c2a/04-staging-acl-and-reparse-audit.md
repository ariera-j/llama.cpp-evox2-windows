# 4. Staging・出力先のACLおよびreparse point監査記録

## 4.1 親ディレクトリの事前確認（作成前）

| パス | 存在 | Reparse | 所有者 | `evox2-runner` 権限 |
|---|---|---|---|---|
| `C:\llama-build` | あり | `False` | `NUCBOX_EVO-X2\ai` | `Deny Write/Delete`（`Authenticated Users` に `Modify`） |
| `C:\llama-build\automation` | あり | `False` | `NUCBOX_EVO-X2\ai` | `Allow Modify, Synchronize`（非継承）、`Deny Delete`（自身） |
| `C:\llama-build\_logs` | あり | `False` | `NUCBOX_EVO-X2\ai` | `Deny Write/Delete`（継承） |
| `C:\llama-build\_logs\codex` | あり | `False` | `NUCBOX_EVO-X2\ai` | `Allow Modify, Synchronize`（非継承）、`Deny Delete`（自身） |

## 4.2 対象ディレクトリの作成前状態と作成後確認

作成前はいずれも `EXISTS=0`（既存成果物・過去runなし）であることを確認した上で作成した。

| 作成パス | 作成前 | Reparse | 所有者 | 作成後ファイル数 |
|---|---|---|---|---:|
| `C:\llama-build\automation\hip-i3b2` | `EXISTS=0` | `False` | `NUCBOX_EVO-X2\evox2-runner` | 14（固定ツールのみ） |
| `C:\llama-build\automation\hip-i3b2\approvals` | `EXISTS=0` | `False` | `NUCBOX_EVO-X2\evox2-runner` | 0 |
| `C:\llama-build\automation\hip-i3b2\fault-approvals` | `EXISTS=0` | `False` | `NUCBOX_EVO-X2\evox2-runner` | 0 |
| `C:\llama-build\_logs\codex\hip-i3b2` | `EXISTS=0` | `False` | `NUCBOX_EVO-X2\evox2-runner` | 0 |

ACL変更、権限追加、reparse pointの利用は行っていない。
