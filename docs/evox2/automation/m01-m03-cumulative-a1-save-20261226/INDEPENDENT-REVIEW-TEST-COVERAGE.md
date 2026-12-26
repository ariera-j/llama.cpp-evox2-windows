# 試験結果・カバレッジ独立レビュー（TEST-COVERAGE-REVIEW）

## 1. 報告件数と証跡照合

`TEST-RESULTS.tsv` および `ASSERTIONS.tsv`（全 991 行 = 基準 419 件＋最終候補側 572 件）と `offline/` 配下の実際の試験コードを照合した結果、報告件数の内訳は以下で一致している。

| 区分 | スイート | 報告件数 | `ASSERTIONS.tsv` 行数 | 実行環境・性質 |
|---|---|---:|---:|---|
| M-01 | `frozen01` | 54/54 | 54 | Linux PS 7.4.22（AST 切出し・合成入力） |
| M-02 | `frozen02` | 168/168 | 168 | Linux PS 7.4.22（保存済み実 XML＋負例） |
| M-03 | `frozen03` | 174/174 | 174 | Linux PS 7.4.22（`fixture.py` による試験コピー置換＋dummy 子） |
| M-19 | `cum19` | 23/23 | 23 | Linux PS 7.4.22（同一バイト診断・合成入力） |
| A1 排他・承認 | `releasegate` (`Test-A1.ps1`) | 47/47 | 47 | Linux PS 7.4.22（実ファイル＋実 pipe、Win32 API 模擬置換） |
| A1 境界・注入 | `frozenboundary` (`Test-A1Boundary.ps1`) | 28/28 | 28 | Linux PS 7.4.22（AST 125 件集約＋例外注入） |
| A1 ピン・Plan | `frozenStatic` (`offline_checks.py`) | 59/59 | 59 | Linux PS 7.4.22（無改変 Plan 21 件＋1 バイト改変・欠落負例） |
| A1 親子結合 | `pipe-release` (`integration.py`) | 8/8 | 8 | Linux PS 7.4.22（dummy 子＋実 pipe、Win32 API 模擬置換） |
| 関連回帰 | `matrix` (1) + `background` (5) | 6/6 | 6 | Linux PS 7.4.22（計画生成・背景負荷合成） |
| 配置 ZIP 検査 | `verify` (`Verify-Stage.ps1`) | 5/5 | 5 | Linux PS 7.4.22（130 件照合＋追加/同長置換/削除/台帳破損の 4 負例） |
| **合計** | **最終候補側** | **572/572** | **572** | **すべて Linux PS 7.4.22 上のオフライン検証** |

（別途、保存基準 `orig01`/`orig02`/`orig03`/`orig19` の 419/419 が `ASSERTIONS.tsv` に収録されており、総計 991 行。）

---

## 2. 実際の試験コードと注入条件の精査結果

### 2.1 有効に検証されている領域（Linux オフラインで妥当）

- **承認スキーマ・順序・設定改変拒否（`Test-A1.ps1:45-74`）**: 配布版 `HOLD` 拒否、正規パス外拒否、順序逆転・未承認重複・短縮列・種別不一致（Single/Batch）・不正 SHA・`prior_runs` 範囲外（0, 3, `'1'`, `$null`）・`verdict='READY'` のみ・ケース引数改変・自 PID 偽装・不正 nonce・負 slot の拒否を直接検証。
- **所有ファイル排他と状態遷移（`Test-A1.ps1:93-140`, `Test-A1Boundary.ps1:41-84`）**: Single/Batch 全 4 組合せ競合、`FileShare.None` による並行読取り拒否、異常終了（`Kill()`）後の所有ファイル残留と後続拒否、`PAUSED` 中の Single 拒否、不正 Resume 時に元 `PAUSED` ハッシュが維持されること、`HOLD` 後の Resume/Single 拒否、空残留拒否、`UnauthorizedAccessException`/`AbandonedMutexException`/書込み失敗注入時の fail-closed を確認。
- **Plan 無副作用と全ピン破損負例（`offline_checks.py:15-92`, `Verify-Stage.ps1:1-52`）**: Plan 21 件（`READY 17 / HOLD 4`）でディレクトリ差分 0、ランチャー・JSON・監視・M-19・SafetyGuard の 1 バイト改変・欠落・別名変更（`Monitor-LlamaProcess.M01.ps1` → `Monitor-LlamaProcess.ps1`）の拒否を確認。

### 2.2 Linux 模擬置換により未検証の重要境界（`F-04`）

`Test-A1.ps1:79-88` および `integration.py:16-32` では、Linux 環境の制約上、以下が試験用コピーで置換されている。**件数 572/572 をもって Windows 実機安全性を証明済みと扱ってはならない。**

1. **`Global\Evox2-AttendedBatch-M03`**: `[Threading.Mutex]::new($false)`（無名プロセス内 Mutex）に置換されており、名前付き `Global\` Mutex のプロセス間・セッション間競合、ACL による `UnauthorizedAccessException`、実 OS スレッド放棄による `AbandonedMutexException` は未検証。
2. **`Test-A1GlobalOccupied`**: コメントアウト（no-op）されており、子プロセスが親の `Global` Mutex 占有・非放棄を検証する経路は 0% 実行。
3. **`Initialize-A1Peer` / Win32 パイプ peer PID 照合**: `Add-Type` P/Invoke がコメントアウトされ、`GetNamedPipeClientProcessId` / `GetNamedPipeServerProcessId` は常に期待 PID を返す定数式に置換されている。そのため `Test-A1.ps1` の `badPID` は `0.owner.json` 書き換えのみで、**実際の偽 peer 接続による `Wrong child` / `Wrong supervisor` 拒否は未実行**。
4. **100ns `Creation FILETIME`**: 秒単位文字列 `yyyyMMddHHmmss` に置換されており、Windows 100ns FILETIME 精度での PID 再利用耐性は未検証。
5. **Windows PowerShell Desktop 5.1 固有挙動**: `Add-Type`（`System.Core` `SafePipeHandle` 参照）、`Start-Process` 直後の `MainModule.FileName`（`F-02`）、`$Server.Flush()` のブロック挙動（`F-01`）、NTFS `File.Replace` / `Flush($true)` / reparse point（実ジャンクション・シンボリックリンク）、Win32 Job 回収（`Test-M01WindowsResource.ps1` 未実行）、外部依存 329 件の実機実体はすべて Phase B で実機検証が必須。

### 2.3 追加オフライン試験の要否判断

既存 572 件の試験コード・注入条件・ログ対応に不整合はなく、未検証領域はすべて Linux では本質的に再現不能な Windows 固有 API・NTFS・実機資産である。したがって、ThinkPad 上での追加オフライン試験は不要と判断した。
