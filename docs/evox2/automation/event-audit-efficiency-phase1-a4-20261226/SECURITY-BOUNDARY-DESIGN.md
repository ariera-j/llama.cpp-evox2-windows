# セキュリティ・信頼境界設計書（`SECURITY-BOUNDARY-DESIGN.md`）

対象指摘: `FIND-01`（BLOCKER）, `FIND-04`（HIGH）, `FIND-05`（HIGH）, `FIND-08`（HIGH）, `FIND-13`（LOW）

---

## 1. 独立した 2 層の信頼境界

スクリプト起動後の自己検査だけでは「昇格実行直前のスクリプト差替え」を防止できない。したがって本設計では以下 2 層を明確に分離する:

1. **第 1 層（起動前・外部信頼境界 — 運用者手動確認が必須）**:
   - 正式採用済みソース（`C:\llama-build\llama.cpp-evox2-windows-r6`、運用者が GitHub `main` と同期）から、運用者が手動で保護領域へコピーする。
   - エージェントによる管理者実行コードの直接配置・自動更新は禁止。
   - コピー前後・初回実行前に、配置先と祖先ディレクトリの所有者・DACL・継承・`DELETE_CHILD`・reparse point・SHA-256 を運用者が独立確認する（`ADMIN-DEPLOYMENT-PROCEDURE.md`）。
2. **第 2 層（起動後・多層防御 — スクリプト本体による自動検証）**:
   - 管理者権限確認（`WindowsPrincipal.IsInRole(Administrator)`、自動昇格禁止）。
   - スクリプト配置先検証（`Test-ScriptPathBoundary`）：`C:\llama-build\automation` 配下を明示拒否、承認済み配置ルート（`C:\llama-build\admin-tools` または `C:\Program Files\Evox2\AdminTools`）のみ許可、本体・配置ディレクトリ・全祖先の reparse point と ACL/所有者を検査。
   - 子プロセス再起動前検証：起動時 SHA-256 と再起動直前 SHA-256 の一致、`$PSHOME\powershell.exe` の 64-bit 実体・reparse 非存在を検証し、子プロセス自身も昇格・スクリプト境界・出力先境界を再検証する。
   - ACL の自動修正は一切行わず、不備があれば即座に exit `1`（HOLD）で停止する。

---

## 2. 承認済みパスと ACL 要件

| 区分 | パス | 所有者・書込み権限要件 | 備考 |
|---|---|---|---|
| **ソース取得元** | `C:\llama-build\llama.cpp-evox2-windows-r6` | 運用者管理（GitHub `main` 同期） | ここから直接管理者実行は行わない |
| **配置先（第一候補）** | `C:\llama-build\admin-tools` | 所有者 `Administrators`/`SYSTEM`、書込みは `Administrators`/`SYSTEM` のみ、`ai`/`evox2-runner` 変更不可 | 祖先 `C:\llama-build` に非管理者の `DELETE_CHILD`/書込み置換経路がないことを Phase 1-B 前に実機確認。不可なら代替配置先へ切替（`C:\llama-build` の ACL は広範囲に変更しない） |
| **配置先（代替）** | `C:\Program Files\Evox2\AdminTools` | 所有者 `Administrators`/`SYSTEM`、書込みは `Administrators`/`SYSTEM` のみ | 第一候補の安全性が確認できない場合に使用 |
| **禁止領域** | `C:\llama-build\automation` 配下 | エージェント書込み可能領域 | 管理者実行を全面禁止（スクリプトでも明示拒否） |
| **出力ルート** | `C:\ProgramData\Evox2\AdminPreflight` | 本体および親 `C:\ProgramData\Evox2` ともに所有者 `Administrators`/`SYSTEM`、継承無効、非管理者書込み/削除不可 | 上位祖先（`C:\ProgramData` 等）は `DELETE_CHILD`/`WRITE_DAC`/`WRITE_OWNER`/`GenericAll` を禁止（Windows 既定の `Users:AppendData` は誤検知しない） |

### ACL ビットマスク設計（`Test-DirectoryAclObject`）
Windows PowerShell 5.1 の符号付き `Int32` 変換によるビット欠落を防ぐため、64-bit 符号なしマスク（`([int64]([int]$rule.FileSystemRights)) -band 0xFFFFFFFFL`）で以下を検査する:
- **対象・親ディレクトリ (`strict_target`)**: `WriteData(0x2)`, `AppendData(0x4)`, `WriteExtendedAttributes(0x10)`, `DELETE_CHILD(0x40)`, `WriteAttributes(0x100)`, `Delete(0x10000)`, `WRITE_DAC(0x40000)`, `WRITE_OWNER(0x80000)`, `GenericAll(0x10000000)`, `GenericWrite(0x40000000)`
- **上位祖先 (`ancestor_delete_guard`)**: `DELETE_CHILD(0x40)`, `WRITE_DAC(0x40000)`, `WRITE_OWNER(0x80000)`, `GenericAll(0x10000000)`。ただし Windows 標準の `C:\ProgramData` / `C:\Program Files` に存在する `CREATOR OWNER (S-1-3-0)` の `(OI)(CI)(IO)F` のように、**その祖先ディレクトリ自身に適用されない `PropagationFlags.InheritOnly` ACE は `ancestor_delete_guard` モードに限り除外する**（`strict_target` では維持し、対象ディレクトリに反映される危険 ACE を見逃さない：`A2-FIND-01`）。
- **許可済み管理者 SID (`TRUSTED_ADMIN_SIDS`)**: `S-1-5-32-544` (`BUILTIN\Administrators`), `S-1-5-18` (`SYSTEM`), `S-1-5-80-...` (`TrustedInstaller`)

---

## 3. コマンド・モジュール解決境界（`FIND-05`）

- `Test-SystemBuiltinCommandSource` は `Microsoft.PowerShell.Core\Get-Command -Name "<Module>\<Cmdlet>" -CommandType Cmdlet` を使用し、`Function`/`Alias`/`ExternalScript`/`Application` による差替えを拒否する。
- `$cmd.Module` 非 null、`$cmd.ModuleName` 一致、`$cmd.Module.Path` および `$cmd.DLL` が `[Environment]::GetFolderPath('Windows')\System32\` または `...\Microsoft.NET\assembly\` 配下であること（`$env:SystemRoot` 依存を排除：`A2-FIND-08`）、かつ reparse point を含まないことを必須とする。
- `$env:PSModulePath` に非管理者書込み可能パスが混在していても、モジュール実体パスの検証により OS 標準配下以外からの読み込みを拒否する。なお `DeliveryOptimization` のコマンド型が実機で `Function` であった場合でも、事前緩和せず実機確認後にモジュール実体・パス・署名・ACL を検証した上で対応を検討する（`A2-FIND-07`）。
- **ハードリンクに関する残存制約（`A2-FIND-08`）**: `Test-PathHasReparsePoint` はジャンクション・シンボリックリンクを拒否するが、NTFS ハードリンク数（`nNumberOfLinks > 1`）の Win32 検査は未実装。ハードリンクは同一 MFT セキュリティ記述子を共有するためファイル単体の所有者/ACL 検査で非管理者書込みは防止されるが、別リンク混在防止は第 1 層（運用者手動配置＋SHA-256 照合）を前提とする。
- 実行側もすべてモジュール修飾名で呼び出す（`BitsTransfer\Get-BitsTransfer`, `DeliveryOptimization\Get-DeliveryOptimizationStatus`, `DeliveryOptimization\Get-DeliveryOptimizationPerfSnap`, `Microsoft.PowerShell.Diagnostics\Get-WinEvent`, `Microsoft.PowerShell.Management\Get-Service`）。
- 外部バイナリは `$PSHOME\powershell.exe`（64-bit 確認＋`System32\WindowsPowerShell\v1.0\powershell.exe` 一致＋reparse 検査）および `[Environment]::GetFolderPath('System')\w32tm.exe`（reparse 検査）のみを使用する。

---

## 4. 秘密情報・個人情報境界（`FIND-08`, `FIND-13`）

- 通常点検から `CommandLine` 取得（`-IncludeCimCommandLine` / `Get-CimInstance` / マスク処理）を完全削除。
- アカウント表示名（`owner_account` / `DOMAIN\User`）を収集・保存しない（`owner_sid` のみ）。
- `Add-Type` 一時コンパイル先 `$env:TEMP` は管理者セッション既定プロファイル配下を前提とし、Phase 1-B の事前確認項目に含める（スクリプトによる環境変数や ACL の自動変更は禁止）。
- `.staging` 残留検出（起動時スキャン）、子一時ファイルの `finally` 強制削除、`INCOMPLETE.txt` 書込み失敗の明示エラー出力、全 4 ファイル（`SHA256SUMS` 含む）の確定前読戻し SHA-256 検証を実施する。
