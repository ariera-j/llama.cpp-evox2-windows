# M-01-M-03-CUMULATIVE-AUDIT-R2-20261226 調査報告

- **作成日**: `2026-12-26 JST`
- **基準 GitHub `main`**: `b4f8949635992b6d45ec50b99882c547ba86cea0`（Tree `494cb22f0158384ebfcb8fba2762f2d65bee7aaf`）
- **入力検証**:
  - R1 ZIP `M-01-M-03-CUMULATIVE-AUDIT-R1-REVIEW-20261226.zip`（SHA-256 `10e7524caa3a4fd2dd2688b7ca1cacfb1fc5d387be71239a889c83c7e4f5cb2a`、CRC PASS、内部 `SHA256SUMS` 8/8 OK）
  - A0 ZIP `M-01-M-03-CUMULATIVE-A0-REVIEW-20261226.zip`（SHA-256 `0d6968051c2870756d7cf21caaa9f73a4e042e8e4ad80d2f55052f70b71cb457`、CRC PASS、内部 `SHA256SUMS` 16/16 OK）
- **総合状態**: **R2 完了・運用者判断票を完成させて停止。`M-03` は `OPEN`、正式配置・有人 GPU 検証・公式イベントカーソル更新（`System 75226` / `Application 49460`）はいずれも `HOLD` 継続。**

---

## 1. エグゼクティブサマリー

A0・R1 で残った D-1〜D-3 の判断根拠を既存証跡（ThinkPad ローカル資料、EVO-X2 上の `C:\evox2-llm-experiments` 文書、および `C:\llama-build\_logs\manual\` 既存ログ）の読み取り専用照合で補完し、累積正式配置・有人 GPU 検証向けの最終運用者判断票 [OPERATOR-DECISIONS-R2.md](OPERATOR-DECISIONS-R2.md) および [CONSOLIDATED-OPERATOR-DECISIONS.tsv](CONSOLIDATED-OPERATOR-DECISIONS.tsv) を完成させた。

1. **D-1（12/19〜20 異常終了 2 回 + `atieclxx.exe 1000`）— 運用者記憶と実ログの直接一致を確認**:
   - EVO-X2 上で `qwen4-32k-20261220-005500.log`（`b13171 Vulkan llama-server.exe`, `UD-Q4_K_XL`, `mmproj-BF16.gguf`）を発見。`00:54:58 JST` 起動後、`task 7796 n_gen=146`（約 `01:00:37 JST`）で cleanup 行なく途絶し、直後の `01:07:41 JST` に再起動（`System 77980 KP 41` / `77959 6008`）。`6008` 本文の `0:47:50` は `atieclxx.exe`（`52906`）の起動時刻付近であり、実ログ継続時刻と矛盾する **不正確な時刻** と確定。
   - `C:\evox2-llm-experiments\benchmarks\qwen4-evox2-20261213\PHOTO-CULLING-20261220.md` にて写真選別試験の記録を確認。`2026-12-20 01:07 JST` 以降 R2 時点まで約 6 日間、同種再発 **0 件**。因果関係（非接続・ドライバ・Qwen4・エミュレータ効果）は **未確定のまま断定せず**、対象 5 レコード限定の履歴承認候補（`DEC-D1`）として整理。
2. **D-2（AMD 常駐 4 PID）— Boot `80475` 個体限定承認候補へ整理**:
   - R1 Toolhelp32・ディスク上 AMD 署名 `Valid` 3 件と、運用者の管理者 PowerShell 確認（全 4 PID: Session 1 / Owner `ai` / `CreationDate 2026-12-26 09:34:13 JST` / パス・コマンドライン）が完全整合。親 PID `10956` 終了済み・秒未満 `Creation FILETIME` 未取得・再生成時非継承・M-19 原判定 `HOLD` 維持を明記した上で個体限定承認候補（`DEC-D2`）化。
   - **新規注意**: R2 事前/事後に `powershell.exe` PID **`14264`**（WS `109.7 MiB`, Private `85.9 MiB`）が存在。運用者の管理者確認用シェルと推定されるが未確認のため、計測開始前に確認または終了が必要。
3. **D-3（`b13171` ROCm 異常終了 5 件 + `AppX 2562` 本文欠落 31 件）— 全件照合完了**:
   - `b13171` 異常終了 5 件（`49654, 49726, 49730, 49732, 49794`）の `ProcessCreationTime` を厳密換算し、2 件（`49726` PID `9060` / `49794` PID `9912`）が ChatGPT 確認済み RunId/PID と **完全一致**、残り 3 件（`49654` `02:41:15.878` / `49730` `09:09:01.062` / `49732` `09:13:10.262`）も `RESULTS.md` §3.1 の記録時刻と **秒単位一致** することを確認（`PARTIAL_RESULTS_MD_EXACT_SECOND` 留保）。`--no-host` による smoke 2 件・長文 12 件成功も `RESULTS.md` §3.2 で確認。
   - `AppX 2562` 31 件は R1 原 XML 確認事実を維持し、対象 31 件限定の履歴承認候補（`DEC-D3B`）として整理。
4. **R2 増分イベント・時刻同期・連続性（異常なし）**:
   - R1 監査終端（`System 80682` / `Application 55104`）との連続性 PASS（`OLD 43744/38964` 不変、欠損・消去・巻戻り 0）。
   - 増分は **4 件のみ**（`System 80683–80684`: `Time-Service 158` 2 件、`Application 55105–55106`: M-02 既知無害 `Security-SPP 16394/16384` 2 件）。**Level 1/2/3・新規 WER・NTP 同期成立（Event 35）・時刻ステップ（Kernel-General 1）はいずれも 0 件**。

---

## 2. R1 操作実績の整合確認（`Get-Disk` 待機・15 秒タイマー・手動承認）

R1 セッション記録（`transcript.jsonl` および `task-82.log`）をローカルで読み取り確認した結果は以下の通り（実機再現なし）。

| 区分 | R1 観測事実（記録照合） |
|---|---|
| SSH 接続タイムアウト | **0 回**（全 16 回で接続確立成功） |
| SSH コマンド全体のタイムアウト | **0 回**（全 16 回がリモート終了コードで完了） |
| リモート内部処理の待機・エラー | **`task-82`（`ssh06`）が `Get-PhysicalDisk` / `Get-Disk` 付近で待機し、所要 17 秒で自然終了（exit 1, `CimJob_BrokenCimSession` / アクセス拒否）** |
| ローカルタスク停止・15 秒タイマー | `WaitMsBeforeAsync=10000` 超過でバックグラウンド化後、15 秒の上限タイマー（`schedule`）を設定したが、`task-82` が先に自然終了したため **タイマーは自動キャンセル**（`kill` 未実行） |
| M-19 残留確認・RAM/commit 回復 | `task-82` 終了後の M-19 事後確認（`01:46:44Z`）で空き RAM `25.1616 -> 25.1872 GiB`、commit 余裕 `119.0827 -> 119.0881 GiB`、残留調査プロセス 0 件を確認 |
| 手動承認回数の区別 | R1 の SSH コマンドは規定オプション一致の自動承認経路で実行（`BypassSandbox: true` 16 回）。共有 handover 公開（`install -m 0640 -g evox2-handover`）のみ通常手動承認 **1 回**（`step 125`）。 |

---

## 3. R2 実機操作台帳・M-19 診断・回復確認

- **実機固定基準**: OS Boot `System 80475`（`2026-12-25T22:58:26.940Z`）、リポジトリ `HEAD a8b8a6ffd4e74f50de9d9d9a1704c47f38c3f959`（開始前・終了後とも `DIRTY=0`）、最新観測水位 `System 80684` / `Application 55106`。
- **操作件数**: **SSH 9 回、SCP 0 回、SSH 接続/コマンドタイムアウト 0 回、途中失敗 0 回（`evox2-llm-experiments` の `dubious ownership` は既知権限境界として読み取り直接参照へ切替、`safe.directory` 無変更）、実機ファイル書込み 0 件、設定/ACL/プロセス/サービス変更 0 件。**

| 時点 | UTC | exit | `memory_observation` | 空き RAM | commit 使用 | commit 余裕 | 候補 PID | 総合 |
|---|---|---:|---|---:|---:|---:|---|---|
| R2 事前 | `2026-12-26T02:13:51Z` | 2 | `complete` | `25.0901 GiB` | `8.7041 GiB` | `118.9431 GiB` | `12084` (`cmd`), `14264` (`powershell`), 自 SSH `10848` | `HOLD` |
| R2 事後 | `2026-12-26T02:15:03Z` | 2 | `complete` | `25.0886 GiB` | `8.7058 GiB` | `118.9414 GiB` | `12084` (`cmd`), `14264` (`powershell`), 自 SSH `3840` | `HOLD` |

- **調査由来残留プロセス**: **0 件**（事前の自 SSH `10848` は事後で不在確認。`12084` と `14264` は調査前から存在）。RAM 変動 `-1.5 MiB`、commit 変動 `+1.7 MiB` で安定回復。
- **アクセス制限により SKIP した項目**: `C:\evox2-llm-experiments` での `git log` / `git rev-parse 3e73ef6bed4e`（別ユーザー `ai` 所有の `dubious ownership` のため `safe.directory` 追加や権限変更を行わず SKIP。必要文書は直接読み取りで参照完了）。

---

## 4. 禁止事項・制約の遵守

正式配置、GPU 計測、モデルロード、推論、再現試験、製品ビルド、プロセス停止、サービス停止、Windows 設定変更、ACL 変更、強制時刻同期、公式カーソル更新、GitHub push、Codex 作業ディレクトリ/成果物変更、過去 HOLD 再分類、イベント一括除外、既存共有成果物上書き、機微情報/WER 原本混入はいずれも **0 件**。
