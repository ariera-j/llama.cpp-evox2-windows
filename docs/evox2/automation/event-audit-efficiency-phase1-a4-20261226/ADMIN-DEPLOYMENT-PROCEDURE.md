# 管理者実行コード保護配置・出力先作成手順書（`ADMIN-DEPLOYMENT-PROCEDURE.md`）

- **対象**: `Invoke-Evox2AdminPreflight.ps1`（Phase 1 A3）
- **原則**: エージェントによる管理者実行コードの直接配置・自動更新、およびスクリプトによる ACL 自動修正は**禁止**。運用者が管理者 PowerShell 5.1 で手動確認・手動配置を行う（第 1 層・起動前信頼境界）。
- **禁止領域**: `C:\llama-build\automation` 配下からの管理者実行は厳禁。

---

## 1. 配置先・出力先の事前検査（Phase 1-B 実機配置前に必須）

### 1.1 第一候補 (`C:\llama-build\admin-tools`) と祖先 (`C:\llama-build`, `C:\`) の検査
運用者の管理者 PowerShell 5.1 で、配置前に以下を確認する（**`C:\llama-build` の既存 ACL は広範囲に変更しない**）:

```powershell
# 1. Reparse point の有無（対象および祖先）
foreach ($p in @('C:\', 'C:\llama-build', 'C:\llama-build\admin-tools')) {
    if (Test-Path -LiteralPath $p) {
        $it = Get-Item -LiteralPath $p -Force
        "{0} | Reparse={1}" -f $p, (($it.Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0)
    }
}

# 2. 所有者・DACL・継承状態・DELETE_CHILD の確認
icacls C:\llama-build
if (Test-Path -LiteralPath C:\llama-build\admin-tools) { icacls C:\llama-build\admin-tools }
```

### 合格基準（第一候補を採用できる条件）
1. `C:\` および `C:\llama-build` に reparse point がないこと。
2. `C:\llama-build` に非管理者（`ai`, `evox2-runner`, `Users`, `Authenticated Users`, `Everyone`）の `DELETE_CHILD` (`DC`), `FullControl` (`F`), `Modify` (`M`), `WRITE_DAC` (`WDAC`), `WRITE_OWNER` (`WO`), `GenericAll` が付与されていないこと。
3. `C:\llama-build\admin-tools` の所有者が `BUILTIN\Administrators` または `NT AUTHORITY\SYSTEM`、継承無効、書込み/削除/名前変更/所有権取得/DACL変更が `Administrators` と `SYSTEM` のみに限定され、非昇格 `ai` および `evox2-runner` から変更不可であること。

> **第一候補で上記基準を満たせない場合**: `C:\llama-build` の ACL を変更せず、**代替配置先 `C:\Program Files\Evox2\AdminTools`** を使用する。

### 1.2 配置ディレクトリの作成・保護（未作成時のみ・運用者手動）
```powershell
# 第一候補の例
New-Item -ItemType Directory -Path 'C:\llama-build\admin-tools' -Force | Out-Null
icacls 'C:\llama-build\admin-tools' /setowner "Administrators"
icacls 'C:\llama-build\admin-tools' /inheritance:r /grant:r "Administrators:(OI)(CI)F" "SYSTEM:(OI)(CI)F"
icacls 'C:\llama-build\admin-tools'
```

### 1.3 代替配置先 (`C:\Program Files\Evox2\AdminTools`) 使用時の中間親確認（`A2-FIND-01, 07`）
第一候補で安全性を確保できないため代替配置先を使用する場合は、本体ディレクトリだけでなく**中間親 `C:\Program Files\Evox2` の所有者・DACL・継承・reparse point** も必ず確認・保護する:

```powershell
# 中間親 C:\Program Files\Evox2 の確認・保護（未作成時または継承残存時）
New-Item -ItemType Directory -Path 'C:\Program Files\Evox2' -Force | Out-Null
icacls 'C:\Program Files\Evox2' /setowner "Administrators"
icacls 'C:\Program Files\Evox2' /inheritance:r /grant:r "Administrators:(OI)(CI)F" "SYSTEM:(OI)(CI)F"

# 代替配置先 C:\Program Files\Evox2\AdminTools の保護
New-Item -ItemType Directory -Path 'C:\Program Files\Evox2\AdminTools' -Force | Out-Null
icacls 'C:\Program Files\Evox2\AdminTools' /setowner "Administrators"
icacls 'C:\Program Files\Evox2\AdminTools' /inheritance:r /grant:r "Administrators:(OI)(CI)F" "SYSTEM:(OI)(CI)F"

# 祖先・中間親・本体の確認（C:\Program Files の CREATOR OWNER InheritOnly ACE は ancestor_delete_guard で除外）
icacls 'C:\Program Files'
icacls 'C:\Program Files\Evox2'
icacls 'C:\Program Files\Evox2\AdminTools'
```

---

## 2. ソース取得元からの手動コピーと SHA-256 照合

1. 運用者が GitHub `main` と同期済みの手動リポジトリ `C:\llama-build\llama.cpp-evox2-windows-r6` にある正式採用済みスクリプトの SHA-256 を確認する。
2. 保護領域へ手動コピーし、コピー前後の SHA-256 と配置済みファイル単体の ACL/所有者を照合する:

```powershell
$src = 'C:\llama-build\llama.cpp-evox2-windows-r6\tools\evox2\admin-preflight\Invoke-Evox2AdminPreflight.ps1'
$dst = 'C:\llama-build\admin-tools\Invoke-Evox2AdminPreflight.ps1'

$hSrc = (Get-FileHash -LiteralPath $src -Algorithm SHA256).Hash.ToLowerInvariant()
Copy-Item -LiteralPath $src -Destination $dst -Force
$hDst = (Get-FileHash -LiteralPath $dst -Algorithm SHA256).Hash.ToLowerInvariant()
if ($hSrc -cne $hDst) { throw "SHA-256 MISMATCH: $hSrc != $hDst" }
icacls $dst
```

3. 非昇格 `ai` および `evox2-runner` 側から配置先への書込み・リネーム・削除が拒否されることを確認する（Phase 1-B 初回のみ）。

---

## 3. 点検結果出力先 (`C:\ProgramData\Evox2\AdminPreflight`) の作成・保護

親ディレクトリ `C:\ProgramData\Evox2` を含めて所有者・継承・非管理者書込み禁止を設定する（`FIND-04` 対応）:

```powershell
# 親ディレクトリ C:\ProgramData\Evox2 の保護
New-Item -ItemType Directory -Path 'C:\ProgramData\Evox2' -Force | Out-Null
icacls 'C:\ProgramData\Evox2' /setowner "Administrators"
icacls 'C:\ProgramData\Evox2' /inheritance:r /grant:r "Administrators:(OI)(CI)F" "SYSTEM:(OI)(CI)F"

# 出力ルート C:\ProgramData\Evox2\AdminPreflight の保護
New-Item -ItemType Directory -Path 'C:\ProgramData\Evox2\AdminPreflight' -Force | Out-Null
icacls 'C:\ProgramData\Evox2\AdminPreflight' /setowner "Administrators"
icacls 'C:\ProgramData\Evox2\AdminPreflight' /inheritance:r /grant:r "Administrators:(OI)(CI)F" "SYSTEM:(OI)(CI)F"

# 確認（親・本体・祖先 C:\ProgramData）
icacls 'C:\ProgramData'
icacls 'C:\ProgramData\Evox2'
icacls 'C:\ProgramData\Evox2\AdminPreflight'
```

> **注**: `Users:(OI)(CI)RX` は最小権限原則に基づき既定では付与しない（運用者が管理者セッションで `SUMMARY.md` を参照・レビュー用コピーを作成する運用を基本とする）。

---

## 4. 実行直前の確認（運用者）

1. 配置済みスクリプトの SHA-256 が承認済み値と一致すること。
2. 管理者 PowerShell 5.1 の `$env:TEMP` が管理者プロファイル配下であり異常な共有先でないこと（`FIND-13`）。
3. 絶対パスで実行すること:
   ```powershell
   powershell.exe -NoProfile -NonInteractive -ExecutionPolicy RemoteSigned `
       -File C:\llama-build\admin-tools\Invoke-Evox2AdminPreflight.ps1
   ```
