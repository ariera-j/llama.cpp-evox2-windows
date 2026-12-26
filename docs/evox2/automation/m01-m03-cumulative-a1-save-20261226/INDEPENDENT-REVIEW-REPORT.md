# M-01〜M-03 累積 A1 独立レビュー報告（B 実機非 GPU 検証前）

- **タスク ID**: `M-01-M-03-CUMULATIVE-A1-INDEPENDENT-REVIEW-20261226`
- **実施日**: `2026-12-26 JST`
- **対象入力**: `/srv/evox2-handover/M-01-M-03-CUMULATIVE-A1-REVIEW-20261226.zip`（SHA-256 `61054aab85a200b8363810cf80d4126bebfd368de0872cce2124a3be1d0d4058`）
- **A1 実装基準 `main`**: `b4f8949635992b6d45ec50b99882c547ba86cea0`（Tree `494cb22f0158384ebfcb8fba2762f2d65bee7aaf`）
- **監査結果保存後の最新既知 `main`**: `42e33a7c555b0a22e538304399f8e3d8669c9b22`（Tree `f8b1680855a5c728860e82b1ac09ba642f64d28b`）
- **最終判定**: **`READY_FOR_B_REVIEW`**（**注: `READY_FOR_B_REVIEW` は B 開始承認を意味しない**）
- **継続制約**: `M-03` **OPEN**、正式配置・GPU 検証 **HOLD**、承認済みケース **0 件**、公式イベントカーソル（`System 75226` / `Application 49460`）**未更新**。

---

## 1. 総合判定と指摘サマリー

ThinkPad 上の独立した空作業ディレクトリで、Codex 作成の A1 レビュー ZIP（139 件）および配置候補 ZIP（130 件）について、入力整合性・ソースコード全変更差分・安全不変条件・オフライン試験内容・B 実機非 GPU 検証計画の独立レビューを実施した。

- **入力整合性**: 全項目 **PASS**（外部 SHA-256、ZIP CRC、`SHA256SUMS` 138/138、`MANIFEST.json` 137/137、配置候補 ZIP SHA-256/CRC/130 件、`DEPLOYMENT-MANIFEST.tsv` 130/130、配置候補とレビュー側原本の 130/130 全バイト一致、PowerShell UTF-8 BOM 125/125・JSON BOM なし 5/5、固定ピン内部整合 135/135＋外部 2 件 `DEFINED`、外部依存台帳 329/329 多重集合完全一致）。
- **最新既知 `main` との差分確認**: ローカル既存リポジトリ（`m01-m03-cumulative-audit-save-20261226/repo`）にて `b4f89496...`..`42e33a7c...` を照合し、差分は `docs/evox2/` 配下の監査文書等 **22 ファイルのみ**（`tools/evox2/` へのコード変更 **0 件**）であることを確認した。
- **指摘件数**: **BLOCKER 0 件 / HIGH 0 件 / MEDIUM 5 件 / LOW 3 件**（詳細は `REVIEW-FINDINGS.tsv`）。
- **判定理由**: M-01・M-02・M-19 の既存安全条件を緩和する変更はなく、共通排他ゲート・名前付きパイプ委譲・Batch 状態管理・承認 0 件・固定ピン・試験用 dummy 分離はいずれも fail-closed 設計を満たす。一方、Linux オフライン試験では Windows 固有 API が模擬置換されており未検証であること、Windows 固有のタイミング・ブロック境界（`Flush()` 無期限待機、`Start-Process` 直後の `MainModule` 参照、dispatch 例外時の子未待機）および `B-NON-GPU-TEST-PLAN.md` への R2 監査終端・Session 0/1 分担・ACL・巨大 GGUF 照合方針の反映が B 開始前の整理・B2 検証項目追加として必要である。

---

## 2. 重点レビュー結果

### 2.1 共通排他ゲート（Single 対 Single / Single 対 Batch / Batch 対 Batch）

- **機械的排他で保証される範囲**:
  - 参加する新版（`Invoke-Attended.ps1` Single 経路、`Invoke-AttendedBatch.ps1` Batch/Resume 経路）は、正規パス `C:\llama-build\automation\cum-a1-1226\launcher` を厳密照合（`-ceq`）し、全祖先・`batches`・`runs` の reparse point を拒否した上で、`Global\Evox2-AttendedBatch-M03` と `C:\llama-build\automation\Evox2-Attended.owner`（`CreateNew` / `FileShare.None` / `Flush($true)`）を排他取得する（`Evox2.AttendedGate.ps1:7-21, 76-116`）。
  - `Global` の `UnauthorizedAccessException`（AccessDenied）・Busy・`AbandonedMutexException` はいずれも子起動前に停止し、**`Local` Mutex へのフォールバック経路は存在しない**。既存の `Local\Evox2-D5C-2A` は追加の防御層として維持され、放棄時も従来の黙認から `throw 'ABANDONED local trial'` の fail-closed へ強化された（`Invoke-Attended.ps1:461-463`）。
  - 所有ファイル残留（`HOLD|`、`OWNED|`、`RESUMING|`、空ファイル等）は自動消去せず、`Residual owner record: manual M-19 review required` で新規起動を拒否する。正常完了（`COMPLETED_REVIEW_REQUIRED`）時のみ削除、`ABORTED_OPERATOR` 時のみ `PAUSED|<BatchId>|<Identity>` を保持する。
  - 別配置 root からの起動は `Assert-A1Location`（`-ceq`）および `Test-AttendedInputs.ps1:33`（`-cne`）で拒否される（8.3 短縮名・`subst`・UNC・`\\?\` も文字列不一致で拒否）。
- **有人専有に依存する範囲（機械的排他の限界）**:
  - 旧版ランチャーや共通ゲート非参加プロセス（別ツリー・手動 `llama-cli` 等）、別ユーザーアカウントによる非参加実行、同一ユーザー `ai` による意図的なスクリプト・証跡改変は機械的排他だけでは完全防止できない。これらは有人専有（起動責任者 1 名・旧入口使用禁止・事前事後 M-19 確認）と外部台帳照合の境界として `DESIGN-DECISIONS.md` に正しく明記されている。
  - 別 Windows セッション間（SSH Session 0 vs RDP Session 1）での `Global` Mutex 競合・アクセス拒否の実挙動は Linux では未検証であり、B2 必須項目（`F-04`）。

### 2.2 名前付きパイプによる親子間委譲

- 親（`Invoke-AttendedBatch.ps1:297-320`）はランダム 32 hex の `$token` で単一インスタンスの `NamedPipeServerStream("Evox2-A1-$token", 'Out', 1, 'Byte', 'Asynchronous')` を子起動前に生成し、`Start-Process` 後に `$process.Handle` を保持、`Get-A1Binding`（親子 PID / Creation FILETIME / SessionId / nonce / BatchId / slot / case / boot / LUID / System・Application カーソル / 承認ハッシュ / 親子スクリプト SHA-256 の SHA-256）を算出して `<slot>.owner.json` へ原子保存した上で `Grant-A1Child` を実行する。
- 両端で Win32 `GetNamedPipeClientProcessId` / `GetNamedPipeServerProcessId` を照合し、子（`Receive-A1Grant`）は `Test-A1GlobalOccupied`、親プロセスハンドル保持（`$null = $Process.Handle` による PID 再利用耐性）、`binding` 64 バイト一致、`batches\active`・`<slot>.owner.json` の reparse point 非該当および全項目一致、`batches\<id>\stop` 不在を検証する（`Evox2.AttendedGate.ps1:154-246`）。
- 親消失時は解放前（`Invoke-Attended.ps1:577`）および監視ループ内 100 ms 周期（`Invoke-Attended.ps1:583-585`）で `$supervisor.HasExited` を検知し、未解放停止または `TriggerImmediateStop('supervisor_lost', ...)` により fail-closed 停止する。
- **留意点（MEDIUM）**:
  - `Grant-A1Child` の `$Server.Flush()` にタイムアウトがない（`F-01`）。
  - `Start-Process` 直後の `$process.MainModule.FileName` 参照は Windows で `Win32Exception (299 / ERROR_PARTIAL_COPY)` の一過性失敗リスクがある（`F-02`）。
  - `Start-Process`〜`Grant-A1Child` 間の例外時に親が `$process` を待機・Dispose せず `HALTED_HOLD` へ抜ける（`F-03`）。
  - Win32 パイプ API・`Test-A1GlobalOccupied`・100ns `FILETIME` は Linux 模擬試験で置換されており実機未検証（`F-04`）。

### 2.3 M-01・M-02・M-19 の安全条件維持

保存版 `b4f89496...` との全差分（`diff_attended.patch` 109 行、`diff_batch.patch` 113 行、`diff_inputs.patch` 30 行）およびバイト比較により、以下の安全条件が一切緩和されていないことを確認した（詳細は `SAFETY-INVARIANTS.tsv`）。

- `Monitor-LlamaProcess.M01.ps1`、`Read-PpEventDelta.ps1`、`Read-Evox2InvestigationState.ps1`、`Evox2.Memory.psm1`、`Evox2.RamDetail.psm1`、`Monitor-Evox2RamDetail.ps1` は保存版と **全バイト一致**。
- `Invoke-Attended.ps1` の `monitor_ended` 判定（`Invoke-MonitorExitGate`）、子終了証跡（`resources.csv.complete.json` + CSV 行数検証）、Job 残留確認（`QueryActivePids`）、RAM/commit 下限（開始 18/110 GiB、終了・watchdog 16/16 GiB）、WDDM +4 GiB 上限、ADLX サンプル・回復判定（`WithinTolerance`）、M-02 厳格イベント条件・カーソル継承、不明時 HOLD は無変更で維持。
- 旧 M-02 ハッシュ不整合（`Invoke-Attended.ps1` L43 の `afe2b126...`）は保存版 `a2d3d3c9...` へ正しく解消された。

### 2.4 Batch 状態管理

- `$script:BatchId = [guid]::NewGuid().ToString('N')`（`Invoke-AttendedBatch.ps1:370`）により、`finally` ブロックの `Close-A1Owner` へ `BatchId` が正しく引き継がれる修正を確認した。
- 状態ファイルは `Publish-File`（`CreateNew` 一時ファイル → `Flush($true)` → 既存時は `File.Replace`、初回は `File.Move`）で原子保存され、保存失敗時は `HALTED_HOLD` または `HOLD` 所有記録を残して停止する。
- `DISPATCHING` 中断（`STOP during dispatch`、timeout、例外）は `HALTED_HOLD`（exit 2）となり `PAUSED` へ移行しない。`HOLD` は `STOP` より優先される。
- `Resume` は `Check-Resume` 完了後にのみ `Confirm-A1Resume` で `PAUSED|...` を `RESUMING|...` へ遷移させるため、不正 Resume 拒否時に元の `PAUSED` 証跡を破壊しない。二重 Resume 拒否、既完了セル再実行防止、HOLD 後自動再試行・スキップ禁止、セル間安全条件再確認、正式 PASS 自動付与禁止（全完了は `OPERATOR_REVIEW_REQUIRED` / `COMPLETED_REVIEW_REQUIRED`）をすべて確認した。

### 2.5 配置・承認・固定ピン

- `APPROVED-SEQUENCE.json` は `status: "HOLD"`, `kind: "None"`, `cases: []`（承認済みケース **0 件**）。
- `Plan` モード（`Test-Preparation.ps1 -Mode Plan`, `Invoke-Attended.ps1 -Mode Plan`, `Invoke-AttendedBatch.ps1 -Mode Plan`）は副作用ゼロ（書込み・ディレクトリ作成・Mutex 取得なし）。
- `ATTENDED-RUNS.json` の `READY` 17 件・`HOLD` 4 件（`b03-product-anchor`, `b06-off`, `b06-on`, `b08-original`）は準備状態であり、実行承認（`APPROVED-SEQUENCE.json` 0 件）と厳密に分離されている。`b08-original` は `Evox2.AttendedGate.ps1:47` でもハードコード除外されている。
- 配置候補 ZIP（130 件）に試験用 dummy・テストファイルは **0 件**であり、旧配置パス（`d5c1-02650fdc`, `d5c-r3b-safety-staging`）の残存も **0 件**。
- 承認ファイル差し替え時は `APPROVED-SEQUENCE.json` → `Evox2.AttendedGate.ps1` → `Invoke-Attended.ps1` → `Invoke-AttendedBatch.ps1` → `DEPLOYMENT-MANIFEST.tsv` → 配置 ZIP → 外部 SHA の順で全再 pin が強制される（配布先での直接書換えは起動時ハッシュ検証で拒否）。

---

## 3. レビュー範囲と未検証範囲

- **レビュー実施済み（ThinkPad オフライン）**: 入力 ZIP・配置候補 ZIP の完全整合性、変更 6 ファイル＋周辺資産の全行読解、保存版 `b4f89496...` および最新 `42e33a7c...` との差分照合、オフライン試験コード・注入条件・結果ログ整合確認、`B-NON-GPU-TEST-PLAN.md` 精査。
- **未検証（Phase B 実機非 GPU 検証へ持ち越し）**: Windows PowerShell Desktop 5.1 x64 実動作、`Global\Evox2-AttendedBatch-M03` の別セッション競合/AccessDenied/放棄、Win32 `GetNamedPipe{Client,Server}ProcessId`・`Add-Type`・100ns `FILETIME`・偽 peer 拒否、NTFS `FileShare.None`/`Flush($true)`/`Replace`/reparse point、`Evox2.SafetyGuard.psm1` 実 Job 回収、`ai` vs `evox2-runner` の NTFS ACL、外部依存 329 件の実機実体照合。
- **禁止事項の遵守**: EVO-X2 アクセス・SSH・SCP・実機配置・GPU 計測・モデルロード・製品ビルド・設定変更・GitHub push・Codex 原本変更はいずれも **0 件**。
