# M-03 複数ケース連続計測上位コントローラー 候補保存・非 GPU 検証記録（2026-12-24）

- **状態**: **`OPEN`（実装候補保存・非 GPU 検証完了・正式採用保留）**
- **基準 GitHub `main`**: `e02075d4f9d436c80c4eb6d1cf95d0d946f38b3f`（tree `4f9a25b3913e54deb68c4e1cf9cc59cc0cbbfdc4`）
- **対象ファイル（新設 3 ファイル、+765 / -0 行、既存ソース変更 0 件、M-03-A1 と M-03-B でバイト単位一致、UTF-8 BOM 維持）**:
  - `tools/evox2/experiments/hip-5/e2c2-save-20261220/launcher/Invoke-AttendedBatch.ps1`（451 行、UTF-8 BOM、SHA-256 `728bf17649c1aea2716aba40bd19b4774c6c378ae81685ca4a3ecf5676a04270`）
  - `tools/evox2/experiments/hip-5/e2c2-save-20261220/launcher/tests/Dummy-InvokeAttended.ps1`（101 行、UTF-8 BOM、SHA-256 `d9f1fc33d4326a3f6ab82e74f4f2a3702fa9dd0d9b831e5a43d6e564604d03eb`）
  - `tools/evox2/experiments/hip-5/e2c2-save-20261220/launcher/tests/Test-M03AttendedBatch.ps1`（213 行、UTF-8 BOM、SHA-256 `4cdcb4168634bf0b3dca17162c769768106f300ded1965a2e871735c104140e9`）
- **入力レビュー ZIP**:
  - `M-03-A0-REVIEW-20261223.zip`（SHA-256 `94e03c85f95978741747e330683a32576965ac99e1f144e175e560c3f691c853`）
  - `M-03-A1-REVIEW-20261224.zip`（SHA-256 `08a9f2a5513e481289d6a4b8102f5847f239bb9876342918f63b1d9f31fab6a3`）
  - `M-03-B-REVIEW-20261224.zip`（SHA-256 `f8cfd3e78f226bcfe008bb13fcaf8d0358722a7521db37b655a8b1c9f7b1490a`）
- **M-03-B における候補ソース追加変更**: **なし（0 バイト差分）**。M-03-B の補足診断・試験用ハーネス（`test-support/`）は製品ツリー外であり本保存対象に含めない。
- **検証結果 TSV**: [m03-verification-results-20261224.tsv](m03-verification-results-20261224.tsv)
- **非公開情報境界**: 生ログ、個別 WER 明細、機微情報を含み得るイベント XML、秘密情報、`private/` ディレクトリの内容は本リポジトリに保存しない。

---

## 1. 工程経緯（M-03-A0 → A1 → B）

### 1.1 M-03-A0（調査・設計・Opus から Neon への引き継ぎ）

- **実施日**: `2026-12-23` JST
- **引き継ぎ**: Claude Opus（Phase 0〜Phase A F0〜F6）→ Gemini Neon（Phase A F7〜F10 補完、Phase B〜E、最終レビュー ZIP 公開）。
- **結論**: 既存の有人単一ケースランチャー `Invoke-Attended.ps1` を 1 セルずつ独立した `powershell.exe -File` 子プロセスとして逐次起動する薄い上位コントローラー（`Invoke-AttendedBatch.ps1`）を設計。既存 `M-01`・`M-02`・`M-19`・`TOOL-PINS.json`・製品ソースの変更 0 件。
- **重要発見（F1）**: 基準 `main`（`e02075d`）の `Invoke-Attended.ps1` L43 は `Read-PpEventDelta.ps1` のハッシュを旧 E2C2 版（`afe2b1268b0c29cfe943ef7e0e8f34920a0ed0dacf7b9f76bc3fb88907ab472d`）に固定しており、M-02 保存版（`a2d3d3c9594cccdd04362bf75885da88699b22eff9344c0b20415205bba99a1f`）と不一致。累積正式配置工程での整合が必須。

### 1.2 M-03-A1（実装・ThinkPad オフライン回帰）

- **実施日**: `2026-12-24` JST
- **実装規模**: 新設 3 ファイル（+765 / -0 行、既存変更 0 件、UTF-8 BOM / LF）。
  - `Invoke-AttendedBatch.ps1`（451 行）:
    - `-Mode Plan` は副作用ゼロで宣言順の `preparation_status`・`hold_reason`・`wall_seconds`・`run_id` を出力。既定上限 `MaxRuns=20`（指定範囲 `1`〜`50`）、重複禁止（`-AllowDuplicateCases` で明示許可）、`PauseSeconds` 既定 `0`（`0`〜`3600`）。
    - `-Mode Run` は `TargetLuid`・`ExpectedBootFileTime`・`ReviewedSystem`・`ReviewedApplication`・`OperatorReady`・`ExclusiveSessionConfirmed` を要求し、`batches/active` の `CreateNew` と上位専用 Mutex で排他を確保。
    - 実行前後ディレクトリ差分（新規 1 件のみ）で特定した `result.json` の安全不変条件（`OPERATOR_REVIEW_REQUIRED` と終了 0 の積、`released`、エラー/停止なし、`child_exit_verified/0`、`job_query_ok`、空 `residual_pids`、RAM/commit `16/16 GiB`、`pmode Performance`、WDDM 同一・増分 `4 GiB` 以内、boot 一致、RAM 詳細完了・`WithinTolerance`、ADLX/Resource 正常終了等）を独立再検証。機械通過の最終状態は `COMPLETED_REVIEW_REQUIRED`（自動 `PASS` なし）。
    - イベントカーソルは各セルの `event_cursor_effective_after` を次セルの `-ReviewedSystem` / `-ReviewedApplication` へ単調非減少で引き継ぐ（公式イベントカーソル書込みなし）。
    - `batch-state.json` は `FileStream.Flush($true)` + `[IO.File]::Move` / `[IO.File]::Replace` で原子更新。起動前に `DISPATCHING` を保存。`.bak` は自動採用しない。
    - 終了コード: `0`=`COMPLETED_REVIEW_REQUIRED`、`1`=入力/構成/排他/保存等の拒否、`2`=`HOLD`、`3`=運用者のセル間停止（`ABORTED_OPERATOR`）。
    - `Resume` は `stop` を解除した `ABORTED_OPERATOR` のみ許可。`BatchId`・`ApproveResume`・同一列/構成・有人承認・監査値・状態 SHA・prefix 全証跡・boot 一致を要求（カーソル前進時は `ConfirmReviewedCursorAdvance` と `AdvanceReason` 必須）。
    - 子プロセス待機期限は `wall_seconds + 300` 秒（`500 ms` 周期）。期限超過時は `UNKNOWN` を保存し、自動 kill せず M-19 確認へ渡す。
  - **主な設計判断（A1 `DECISIONS.md`）**: 明示配列 `-Cases`、別プロセス `-File` 起動、ディレクトリ差分＋JSON 照合、安全迂回スイッチ禁止、`AbandonedMutexException` は即 `HOLD` 停止、`.bak` 自動復元禁止、Skip/Retry 不採用。
- **ThinkPad オフライン回帰（Linux PowerShell 7.4.22）**:
  - M-03 追加回帰: **174 チェック PASS**（終了 0）。39 件の `HOLD` でダミー起動回数が確定済みセル数＋1 に一致。
  - 既存回帰: M-01 **54 チェック PASS**、M-02 **168 チェック PASS**、M-19 **23 チェック PASS**。

---

## 2. M-03-B Windows PowerShell 5.1 x64 非 GPU 隔離検証

- **実行環境**: Windows PowerShell Desktop `5.1.26100.10248` x64、通常権限、SSH セッション 0、`C:` NTFS、Boot System `79899`（FILETIME `134425798985000000`、`2026-12-24 18:58:18.500 JST`）、`luid_0x00000000_0x0000d876`（PCI `197:0:0`）、UMA `96 GiB`、driver `32.0.32029.2010`（前後不変）。
- **候補ソース変更**: **0 バイト**（A1 候補 3 ファイルをそのまま検証）。

### 2.1 回帰・補足試験結果

| 区分 | 結果 | 要旨 |
|---|---|---|
| Phase B（AST / BOM / Plan） | **PASS** | `B01b` 21 ファイル照合、`B03` Desktop 5.1 x64 AST・予約変数なし・UTF-8 BOM・3 セル `Plan`（2 READY + 1 HOLD、副作用なし）10 チェック PASS。子 `L43` pin 差を検出 |
| M-03（Windows A1 原ハーネス） | **174/174 PASS** | `C07`。37 件の異常系と停止後の 2 競合ケースで後続遮断を確認（`T14` 相当の named busy/abandoned は原ハーネス内では模擬、実プロセスは `C10` で補足） |
| M-01（監視ライフサイクル） | **54/54 PASS** | `C01`。原版変更なし |
| M-02（イベント監査） | **168/168 PASS** | `C02`。原版変更なし |
| M-19（独立診断オフライン） | **23/23 PASS** | `C03`。原版変更なし |
| M-01 WindowsResource | **3/3 PASS** | `C04R`（Normal exit 0、`samples_written=1`、`counter_calls=2`）・`C05`（AbnormalChild exit 9）・`C06`（IdentityMismatch 事前遮断）。3 件とも Job 照会成功・残留 PID 空 |
| 実子・待機期限・自然終了（`C10`） | **CHECKED / PASS** | 独立 Desktop 5.1 実ダミー子で `0`/`1`/`137` と stdout/stderr リダイレクト確認。短縮 `3.5` 秒期限で `3,740 ms` 付近に `HOLD`、子の `6` 秒自然終了（`137`）を待機し次セル `0`、`Resume` 拒否、`C25` で不在確認 |
| NTFS 原子更新・書込障害（`C18`） | **33/33 PASS** | `Flush`・`Move`・`Replace`・`.bak` を実 NTFS で観測。書込前・`Flush` 後・置換後・共有違反による実 `File.Replace` 失敗・確定状態保存自体の失敗の 5 群で次起動 `0`。`HOLD` 確定成功時は終了 `2`、確定不能時は終了 `1`・`active` 残置・自動再開不可 |
| 停止・`Resume`・`HOLD` 優先制御（`C22`） | **33/33 PASS** | 子実行中 `STOP`、検出後除去された `STOP`、子 `HOLD` 優先、休止中、`CreateProcess` 直前フック（隔離コピーのみ）で後続遮断。2 回の明示 `Resume` で `Application 20 -> 23`、運用者履歴 3、巻戻し拒否 |
| 実 Mutex 競合・放棄（`C10` / `C08R/S/T`） | **PARTIAL（制約あり）** | 同一セッション（Session 0）別プロセスでは実 `Global`/`Local` 一意名の保持（終了 `1`）・放棄（終了 `2`・launch `0`）・解放後再取得を確認。**運用者の既存 RDP Session 1 と SSH Session 0 の間では `Global` はアクセス拒否、`Local` は不可視（別空間）**。**全セッション間の排他は実装上保証されていない** |
| 残留・資源回復確認 | **PASS** | `D04`〜`D06` 証跡 169 件 SHA 照合。`D08` で 75 PID 一括照合（`16732` は別 `conhost` への PID 再利用を確認、`D09` で消失）。`D19` 76 ID＋追加照合は空配列。空き RAM / commit 余裕: `A27` `24.37 / 118.30 GiB` → `D18` `24.36 / 118.28 GiB` → `D27` `24.37 / 118.29 GiB`（前提 `18 / 110 GiB`）。隔離 2 箇所は `D27` で `BOTH ABSENT` |

### 2.2 補足ハーネスの途中失敗と再検証

以下はいずれも M-03-B の補足ハーネスまたは隔離手順側の事象であり、A1 候補 3 ファイルへの修正は **0 件**。また `C07` の `174/174` には加算していない。

- `C04`: 隔離先に基準 `Evox2.Benchmark.psm1` が未追補で Import 失敗。追補・SHA 再照合後に `C04R` で再実行 PASS。
- `C10`: 補足ドライバーが期待値 `1`（実際は `HOLD` 保存成功の `2`）を検査し全体 `FAIL` 記録（冒頭 42 チェックのみ採用）。
- `C12`: `-File` パス指定誤りで `NOT_RUN`（SSH rc 0 でも未実行）。`C13` で参照のみ修正。
- `C14`: 補足用 `Flush` 注入が `active` マーカーにも波及し中断。対象区間を 1 箇所に限定して再実施。
- `C16`: LF/CRLF 改行比較不一致で中断。注入側を LF に揃えて再実施。
- `C18`: NTFS 全 5 群（33 チェック）通過後、後段 STOP 試験のダミー初期化不足で中断。`C22` で停止群を独立実行し 33/33 PASS。
- `C20`: 停止フックが `Resume` 時にも `stop` を再生成（期待 `0` に対し `3`）。`Run` 時のみ生成するよう修正し `C22` で 33/33 PASS。
- `D20` / `D21` / `D22`: 隔離ルート削除時のカレントディレクトリ共有違反。空・再解析なしを確認後に親から削除し `D27` で不在確認。

### 2.3 実機操作・承認・運用者確認

- **実機操作合計**: **150 回**（**SSH 125 回**、**SCP 25 回**、複数ファイル一括を 1 と計上）
- **通信タイムアウト**: **0 回**（クライアント時間切れ・出力上限切断 0 回）
- **追加実機コマンド承認**: **0 回**（冒頭の非 GPU 範囲承認 1 件のみ）
- **運用者確認・協力**: **4 項目**
  1. 更新・配信停止・再起動待ちなし・単独 RDP の確認（`A12` で通常権限取得不能だった項目は `UNKNOWN` 維持）
  2. AMD 常駐プロセス等の署名・開始時刻の運用端末側確認（`10036` cmd → `17764` AMDRSServ → `17468` AMDRSSrcExt、`16316` RadeonSoftware、`16248` WindowsPowerShell）
  3. 起点イベント履歴（10,064 件、`safety_hold` 5,613 件、AppX メッセージ欠損 31 件、過去 `disk 11`・`Kernel-Power 41`）の非 GPU 隔離試験限定進行承認
  4. 既存 RDP Session 1（PID `17080`）からの有限時間 Mutex 保持協力（1 ラウンド）
- **M-19 観測**: 22 回採取、全件メモリ観測完全・生判定は `HOLD`（終了 `2`）。公式判定は変更せず保全。

---

## 3. 正式状態と未解決 HOLD

### 3.1 正式状態

| ID | 正式状態 | 備考 |
|---|---|---|
| `M-19` | **`CLOSED`（初期対策完了）** | 維持 |
| `M-01` | **`CLOSED`（修正採用・非 GPU 検証完了）** | 維持 |
| `M-02` | **`CLOSED`（修正採用・非 GPU 検証完了）** | 維持 |
| `M-03` | **`OPEN`（実装候補保存・非 GPU 検証完了・正式採用保留）** | 本工程で候補 3 本と検証記録を保存 |

### 3.2 イベント監査と未解決 `safety_hold`

起点は起動点検用 B5 daily manifest の `System 75226` / `Application 49460`（公式ファイルは読み取り専用維持、**公式イベントカーソル未更新**）。

| 区間 | System | Application | `safety_hold` | 既知 WER 再掲 | 許可情報 | 性能撹乱 |
|---|---|---|---:|---:|---:|---:|
| 事前（A 履歴） | `75227`–`80095` | `49461`–`54655` | 5,613 | 3,588 | 863 | 0 |
| 事後（A 後〜D25） | **`80096`–`80098`** | **`54656`–`54694`** | **3** | **39** | 0 | 0 |
| 通算 | 4,872 | 5,234 | 5,616 | 3,627 | 863 | 0 |

- **未解決 `safety_hold`（維持）**: System Record ID **`80096`**・**`80098`**（Time-Service ID `158`）、**`80097`**（DistributedCOM `10016`）。既存厳格ルールにより `safety_hold` を維持する。
- **Application 39 件**: 既知 WER 再掲（`known_wer_repost`）であり、上記 System 3 件の未解決 `safety_hold` および新規障害とは明確に区別する。
- **過去記録の不変**: 過去の HOLD は再分類しない。公式イベントカーソルは更新しない。
- **承認範囲の非拡張**: 非 GPU 隔離試験限定の運用者承認を、正式 GPU 運用の承認へ拡張しない。

---

## 4. 累積正式配置工程（`M-01`〜`M-03`）への引き継ぎ条件

現行の子と候補の組み合わせでは正式 `Run` は起動不可であり、**全セッション間の排他は実装上保証済みではない**。次工程（累積正式配置・有人 GPU 検証、本工程では未着手）では以下をすべて満たす必要がある。

1. **System 3 件のイベント詳細確認と HOLD 解消判断**: `80096`・`80097`・`80098` の原 XML 確認、および履歴内 AppX メッセージ欠損 31 件の扱い判断。
2. **公式イベントカーソルからの未処理範囲の監査**: 公式起点からの差分再照合と、Windows Update / BITS / 再起動要求 / Boot・LUID・メモリ等の再確認。
3. **`M-01` 監視ツールとランチャーの配置整合**: `Monitor-LlamaProcess.ps1` と実配置参照 `Monitor-LlamaProcess.M01.ps1` の照合、Job 安全・完了レシートスキーマ・固定 Safety モジュールの整合。
4. **`M-02` 保存版と子ランチャー内固定ハッシュの不一致解消**: `Invoke-Attended.ps1` L43 の旧 pin（`afe2b1268b0c29cfe943ef7e0e8f34920a0ed0dacf7b9f76bc3fb88907ab472d`）と `M-02` 保存実体（`a2d3d3c9594cccdd04362bf75885da88699b22eff9344c0b20415205bba99a1f`）の整合レビュー・再固定。
5. **`TOOL-PINS` と上位コントローラーの子ランチャーピンの整合**: `TOOL-PINS`、承認済みステージ manifest、上位コントローラー内の固定子ハッシュ、定義・点検・イベント各ファイルハッシュを一貫した順序で更新し、自己照合・`Stop`/`Resume` を再試験。
6. **単独 Run・Batch Run・別配置・別セッション間の専有条件**: 有人通常権限セッションで起動責任者 1 名、書込み所有ツリーと `batches/active` の正規パスを 1 つに限定し、別コピーおよび単独 Run と Batch Run の並行起動を全セッションで禁止。
7. **セッション間排他の実測制約**: RDP Session 1 と SSH Session 0 の実測で **`Global` Mutex はアクセス拒否、`Local` Mutex はセッション間不可視** であった事実を前提とする。`Global` 拒否後の安易な `Local` fallback は認めない。将来セッション横断の独立排他が必要なら ACL を含む専用設計承認を要する。
8. **`M-19` 独立診断と有人確認の運用**: スキーマ 2 独立診断、正規プロセスの名前除外禁止、各対象の同一性・系譜、期限超過時の短命子 `Creation FILETIME` 監督記録手順の具体化、終了後の RAM/commit 回復確認を維持。
9. **有人正式単独 Run による実 ADLX/WDDM 監視と終了証跡の確認**: 別途承認を得た上で、実 ADLX/WDDM・メモリ/熱・Job 同一性・イベント・子 watchdog・資源回復を確認。
10. **有人複数セル Run によるイベントカーソル引き継ぎ、停止、回復確認**: 最小の短い複数セル Run（別途承認）でカーソル単調引き継ぎ、別窓 `stop`・HOLD 優先・回復確認を実施し、`COMPLETED_REVIEW_REQUIRED` 後の運用者一括採点を確認。
11. **正式採用判定と `M-03` の `CLOSED` 条件**: 上記 1〜10 の確認および未解決 HOLD 解消判断を経て、運用者が正式採用可否および `M-03` の `CLOSED` 移行を判定する。
