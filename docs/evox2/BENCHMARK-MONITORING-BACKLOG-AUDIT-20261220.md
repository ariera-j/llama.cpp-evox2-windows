# 計測・監視・監査ツール バックログ棚卸し報告書（2026-12-20）

- **タスク ID**: `BENCHMARK-MONITORING-BACKLOG-AUDIT-20261220`
- **基準コミット**: `51ec3b18c04de80e55f753def02b03f4b046f0de`
- **実施区分**: 読み取り専用調査（ツール実装・ビルド・GPU 計測・権限変更・製品統合は未実施）
- **運用者承認状況**: **A〜D 群の優先順位は承認済み**。個々のツール実装はまだ **未承認・未実施**。

---

## 1. 目的と基本方針

- 高速化開発を最優先とする方針を維持しつつ、今後の開発・検証工数を削減するために必要な監視・監査・自動計測関係の修正を選定する。大規模なツール再設計自体を目的としない。
- 元台帳 **42 件**（`OPEN=13`, `PARTIALLY_RESOLVED=15`, `LOCAL_FIX_ONLY=12`, `RESOLVED=0`, `NOT_VERIFIED=2`）および §7.1〜§7.12・2026-12-19・2026-12-20 追記分の新規／派生項目を棚卸しし、**18 統合項目（`M-01`〜`M-18`）** に整理した。
- 元台帳の 42 件 ID と過去の経緯は一切削除せず、[original-42-mapping.tsv](backlog-audit-20261220/original-42-mapping.tsv) および [consolidated-backlog.tsv](backlog-audit-20261220/consolidated-backlog.tsv) で追跡可能に保持する。

---

## 2. A〜D 群の優先順位分類と根拠（運用者承認済み）

> 2026/12/27〜2027/01/04 の旅行・開発休止予定、高速化最優先、Qwen4 対応 upstream の早期常用化、FAST PP MMQ 既定 OFF 承認済み・TG direct dot 未統合／未承認、今後の MMQ × direct dot 共存検証を考慮した分類。

| 群 | 統合項目 | 想定工数計 | 根拠 |
|---|---|---|---|
| **A. 次の高速化作業前に修正** | `M-01`, `M-02`, `M-03` | **1.5〜2.5 日**（非 GPU 回帰含む） | E2C2 の自動 HOLD 5 件＋事前点検 HOLD 1 件の直接原因の大半が `M-01`/`M-02`。`M-03` がないと TG direct dot × MMQ 共存検証で毎回手動起動・確認が必要となり開発速度を直接落とす。 |
| **B. 近日中の高速化開発と並行** | `M-04`, `M-05`, `M-06`, `M-07` | **1.0〜2.0 日** | 毎回の運用者確認（WER 39 件照合・RAM `AboveTolerance`・集計転記）を削減する。安全停止基準自体は維持する。 |
| **C. upstream 移植前後に修正** | `M-08`, `M-09`, `M-10`, `M-11`, `M-12`, `M-13`, `M-14` | **3.5〜6.0 日** | Qwen4 対応 upstream 入替・常用化のタイミングで標準ツール側へ統合し二重保守を解消する。 |
| **D. 当面保留** | `M-15`, `M-16`, `M-17`, `M-18` | 凍結 | 有人計測優先の方針下で高速化をブロックしない。大規模再設計や権限拡大を伴い工数対効果が低い。 |

---

## 3. 統合 18 項目（`M-01`〜`M-18`）一覧

詳細な構造化データは [consolidated-backlog.tsv](backlog-audit-20261220/consolidated-backlog.tsv) を参照。

### A 群（次の高速化作業前に修正）

- **`M-01`: `monitor_ended` 競合の根本解消**（現状: **未解決**、工数: `0.5〜1.0 日`、GPU 検証: 不要）
  - **発生原因・確定度**: 確定（構造）＋一部未確定（時刻差）。[Monitor-LlamaProcess.ps1](../../tools/evox2/benchmark/Monitor-LlamaProcess.ps1) だけが `$child.Pid` を直接監視し終了検知即 `exit 0` する（`adlx` は `ram_detail` 追従）。[Invoke-Attended.ps1](../../tools/evox2/experiments/hip-5/e2c2-save-20261220/launcher/Invoke-Attended.ps1) の `GraceTimeoutMs=50` は `1025a-off-001`（`+18.3 ms`）で不足し得る。`1114a-off-001`（`-21.4 ms`）は OS 終了後に `cli_still_running` と誤認する経路（ハンドル／`stop_decision_utc` 記録差は未確定）。
  - **影響**: 安全 高 / 手動承認 高 / 高速化 高。依存: なし。
  - **修正案**: 下記「§4 運用者方針」に従い、正常終了と監視異常終了を区別し、監視プロセス異常終了やハングを見逃さない終了ライフサイクル設計を進める。
- **`M-02`: 既知正常イベントの厳密限定追加**（元 ID: `BL-EVT-02`, `BL-EVT-03` ＋ E2C2 `SecurityCenter 15`, `edgeupdate 0`／現状: **部分解決**、工数: `0.5 日`、GPU 検証: 不要）
  - **発生原因・確定度**: 確定。[Read-PpEventDelta.ps1](../../tools/evox2/experiments/hip-5/e2c2-save-20261220/launcher/Read-PpEventDelta.ps1) が `Security-SPP` 以外をすべて `unqualified` 扱い。
  - **影響**: 安全 中〜高 / 手動承認 高 / 高速化 高。依存: なし。
  - **修正案**: 既存 XML 厳密検証パターンを踏襲し、`SecurityCenter ID 15`（`Level=4`・Windows Defender `SECURITY_PRODUCT_STATE_ON` 完全一致のみ、`STATE_OFF` 拒否）および `edgeupdate ID 0`（`Level=4`・`Service stopped` 完全一致のみ）を追加。プロバイダー単位許容は禁止。
- **`M-03`: 複数ケース連続計測の上位コントローラー**（元 ID: E2C2 追記 A／現状: **未解決**、工数: `0.5〜1.0 日`、GPU 検証: 最小限要［短文 2 ケース疎通］）
  - **発生原因・確定度**: 確定。`Invoke-Attended.ps1` は単一ケース専用、`Invoke-BenchmarkMatrix.ps1` は `Evox2LocalSafetyChild`・厳密イベント監査・`w74` pin 照合と未統合。
  - **影響**: 安全 高 / 手動承認 極高 / 高速化 極高。依存: `M-01`, `M-02`（先行推奨）。
  - **修正案**: 下記「§4 運用者方針」に従い、既存 r6 `Invoke-BenchmarkMatrix.ps1` の操作体系・ケース管理・ラウンド制御・結果管理等を参考にした上位コントローラーを設計。

### B 群（近日中の高速化開発と並行）

- **`M-04`: 既知 WER 39 件再掲の共通照合**（`BL-EVT-07`, 2026-12-19 追記, `R11D-2-R2F-A`／現状: **部分解決**、工数: `0.5〜1.0 日`、GPU 検証: 不要）
  - XML の `ReportId`・`StorePath`・`EventName`・`P1` 完全一致による読み取り専用照合ツール。自動 PASS にはせず `known_wer_repost` として要約・証跡化。欠測・不一致・新規障害は HOLD 維持。`Report.wer` 本体の権限制約は保持。依存: `M-02`。
- **`M-05`: RAM 回復判定の診断強化・基準整理**（`BL-MEM-06`, D5C `p2-off-002`, E2C2 `b07-1110a-on-001`／現状: **未解決**、工数: `0.25〜0.5 日`、GPU 検証: 不要）
  - [Evox2.RamDetail.psm1](../../tools/evox2/benchmark/Evox2.RamDetail.psm1) の `PostSeconds=5` 最終 1 点判定（`baseline + 128 MiB`）に対し、E2C2 で `-138.82 MiB`〜`+182.96 MiB` の揺れを観測（原因自体は未確定）。閾値は緩めず、終了直前・直後・5 秒後の `SystemCacheBytes`/`UsedRAM`/`CommitTotal` と時系列要約を `result.json` に併記。依存: なし。
- **`M-06`: 結果集計・突合自動化＋`Preflight HOLD` JSON 保全**（`BL-EVT-06`, D5B `Invoke-D5B.ps1`, `parse_chunk_ppls`／現状: **部分解決**、工数: `0.5 日`、GPU 検証: 不要）
  - `runs/` の `result.json` / `events*.json` から summary TSV と `sys_diff`/`app_diff` 件数突合を自動生成。新規ラッパーでは Preflight HOLD 時の JSON 削除を禁止。依存: `M-03`。
- **`M-07`: `BL-EVT-09` 事前手動更新チェック手順の固定**（`BL-EVT-09`／現状: **未解決** `NOT_VERIFIED`、工数: `0.1 日`、GPU 検証: 不要）
  - セッション開始前のチェックリスト 1 行化（Windows 設定・サービス停止禁止）。依存: なし。

### C 群（upstream 移植前後に修正）

- **`M-08`: 既存計測ツール間の重複処理整理・標準統合**（`Invoke-Attended` vs `Measure-LlamaCli`/`Matrix`/`startup-check/deps/`／**未解決**、`1.5〜2.5 日`、GPU 検証: 要）。依存: `M-01`〜`M-06`。
- **`M-09`: 4 GiB RAM 床・大口割当の標準監視統合**（`BL-MEM-01`〜`05`／**部分解決**、`1.0〜1.5 日`、GPU 検証: 要）。依存: `M-08`。
- **`M-10`: PowerShell 5.1 既知落とし穴・環境継承の共通化**（`BL-PSB-01`〜`04`, `BL-OPS-01`〜`03`, `BL-OPS-07`, D-2F 環境継承／**部分解決**、`0.5〜1.0 日`、GPU 検証: 不要）。依存: `M-08`。
- **`M-11`: 安全停止と品質レビューの正式 3 層分離**（`BL-EVT-01`, `BL-EVT-08`, 2026-12-19 追記／**部分解決**、`0.5〜1.0 日`、GPU 検証: 不要）。依存: `M-02`, `M-04`。
- **`M-12`: Defender 更新イベントの厳密相関**（`BL-EVT-04`／**部分解決**、`0.5 日`、GPU 検証: 不要）。依存: `M-11`。
- **`M-13`: `ROCm_Host` compute buffer 警告・`PerfMon Partial` 切り分け**（E2C2/D5D/D4A02 共通／**未解決**、`0.5 日`、GPU 検証: 要）。依存: なし。
- **`M-14`: 再起動後 boot/LUID 再適格化 1 コマンド化**（`BL-OPS-04`, `BL-OPS-05`／**部分解決**、`0.5 日`、GPU 検証: 要）。依存: `M-08`。

### D 群（当面保留）

- **`M-15`**: 無人監視 `eval-verdict.json` / `transfer-heartbeat.json` 置換競合（`RETEST4` `WinError 5` / `D1-R2`）、新規遠隔監督基盤、`BL-OPS-06`（**未解決**／保留理由: 有人計測優先方針）。
- **`M-16`**: 管理者 WER 一括読み取り（`Read-Evox2WerLimited.ps1` HOLD）、`Report.wer` 原 FILETIME 全件再取得、`BL-EVT-05` DCOM 10016 gap 基準（**未解決 / HOLD**／保留理由: 権限変更禁止下で費用対効果低）。
- **`M-17`**: 時計ドメイン統合・ADLX 短時間高頻度化・欠測統合仕様（`BL-CLK-01`〜`07`）、`IsolatedUserMode ID 5` 原因調査、DO 残存接続自動判定、`R8` ABI 正規表現再現（**部分解決 / 未解決**／保留理由: 現行 PP/TG 計測の主ブロッカーではない）。
- **`M-18`**: 搬送梱包自動化・エージェント評価テンプレート・公開 CI/fixture 整備（`BL-PSB-05`〜`08`, `BL-AGT-01`〜`05`）、`startup-check` 未承認動詞警告・孫プロセス終了（**部分解決 / 未解決**／保留理由: 周辺改善であり高速化・upstream 移植のブロッカーではない）。

> **別軸（監視ツール改修外の性能・品質・製品検証残件）**: `B06 PPL`（`w74`）、`B03 product anchor`、日本語要約 512 上限拡張、FAST MMQ VGPR/タイル最適化、`Unsloth Original` 参考比較（低優先度・`--load-mode none` 禁止）、`TG direct dot` 未検証 6 項目。

---

## 4. `M-01`・`M-03` に関する運用者方針（2026-12-20）

- **`M-01` 終了ライフサイクル設計方針**:
  - 正常終了と監視異常終了を明確に区別する。
  - 監視プロセスの異常終了やハングを見逃さない終了ライフサイクルの設計を進める（単純な猶予時間延長だけで回避しない）。
- **`M-03` 連続計測機能設計方針**:
  - 既存 r6 の `Invoke-BenchmarkMatrix.ps1` の操作体系、ケース管理、ラウンド制御、結果管理等を参考にする。
  - 現行の厳格な有人計測・監査・安全停止機能（事前点検、終了監査、Job 無残留確認、RAM/VRAM 回復、温度、イベント確認）を省略せずに維持する。
  - **安全性確認済み構成の範囲を明示**し、未検証バイナリ・モデル・実行設定・コンテキスト長での連続計測を自動許可しない。
  - 安全性 HOLD や監査不能時には後続ケースを起動せず、運用者判断を待つ設計とする。

---

## 5. 依存関係

```text
M-01 (monitor_ended 根本解消) ─┐
                               ├─> M-03 (連続計測上位コントローラー) ─> M-06 (集計・突合自動化)
M-02 (厳密イベント分類追加) ───┼─> M-04 (既知 WER 39件共通照合)
                               └─> M-11 (安全停止/品質3層分離) ─> M-12 (Defender厳密相関)

M-05 (RAM回復判定の診断強化) ──> M-03 との併用（独立して着手可能）

M-01..M-06 ─> M-08 (既存ツール重複整理・標準統合) ─┬─> M-09 (4GiB床・大口割当統合)
                                                     ├─> M-10 (PS5.1落とし穴共通化)
                                                     └─> M-14 (再起動後1コマンド適格化)
```

---

## 6. 推奨する作業分割と実施順序（暫定計画）

1. **Step 1（`M-01` / 0.5〜1.0 日・非 GPU）**: 正常終了と監視異常終了・ハングを区別する終了ライフサイクル設計・修正・ダミー子回帰試験。
2. **Step 2（`M-02` / 0.5 日・非 GPU）**: `Read-PpEventDelta.ps1` へ `SecurityCenter ID 15` / `edgeupdate ID 0` の厳密 XML 限定追加・否定故障注入試験。
3. **Step 3（`M-03` / 0.5〜1.0 日・非 GPU＋最小実機疎通）**: 既存 r6 `Invoke-BenchmarkMatrix.ps1` を参考にした上位コントローラー最小版＋安全性確認済み範囲の明示検証。
4. **Step 4（高速化開発と並行・B 群）**: `M-04` → `M-05` → `M-06`（＋`M-07` 文書固定）。
5. **Step 5（upstream 移植前後・C 群）**: `M-08`〜`M-14` を段階統合。

---

## 7. 追補（2026-12-22 `HIP-5C-UMA64-SAVE` / `M-19-SAVE`：`M-19` 初期対策完了・`CLOSED`）

2026-12-21 の B08 過去ログ調査中に発生した残留 PowerShell 異常メモリ消費事例（PID `7448`, WS `28.418449 GiB`, Private `43.244728 GiB`, CPU `2420.265625` 秒）を受け、既存の `M-01`〜`M-18` を維持したまま優先度 A の新規項目 **`M-19`** を [consolidated-backlog.tsv](backlog-audit-20261220/consolidated-backlog.tsv) に追加し、`M-19-A` / `M-19-B` / `M-19-B-R1`（全 Phase PASS）を経て初期対策完了として **`CLOSED`** とした（[M-19 記録](automation/M-19-INVESTIGATION-SAFETY-20261222.md)）。

- **`M-19`（A 群 / `CLOSED`（初期対策完了））: 実機調査コマンドの安全性改善**
  - 独立診断ツール（スキーマ 2）および `AGENT-RULES.md` / `BENCHMARK-RULES.md` / `RUNBOOK.md` の安全規則を正式採用。既存 `Evox2.Memory.psm1`・正式ランチャー・安全閾値・HOLD 条件は無変更。
  - **残存課題**: PID `7448` 根本原因、SSH タイムアウトとの因果関係、別ユーザー・保護プロセスの同一性取得制限、有人通常権限での実機検証、単発採取での短命プロセス見落とし、正式ランチャー統合（`M-01`〜`M-03` との依存境界を後続レビューで決定）。
- **更新後の A 群実施順序**: **`M-01`（`monitor_ended` 競合修正・非 GPU ダミー子回帰）→ `M-02`（既知無害イベント厳密分類）→ `M-03`（連続計測上位コントローラー）**。共有 GPU メモリ使用時の性能低下原因調査は将来課題として保持する。

## 8. 追補（2026-12-23 `M-01-SAVE`：`M-01` 修正採用・非 GPU 検証完了・`CLOSED`）

- **`M-01`（A 群 / `CLOSED`（修正採用・非 GPU 検証完了））: `monitor_ended` 終了競合の根本解消**
  - `M-01-A`（決定的 54 件・旧基準 28 件 PASS）および `M-01-B`（Windows PS 5.1 x64 非 GPU `D1`〜`D7` 全 PASS、既存固定ツール `132/132` 一致）を反映してソース・テスト・文書を GitHub `main` へ保存（[M-01 記録](automation/M-01-MONITOR-LIFECYCLE-20261223.md)）。
  - 過去事例の通知順序・時刻差の根本原因は未確定であり、過去の HOLD・既存安全閾値・監視間隔・EventAudit・回復条件は維持。
  - **未完了事項**: 正式ランチャー・監視ツールの実機配置・有効化、`TOOL-PINS` 更新、有人対話セッションでの正式 Run、実 ADLX/WDDM GPU 計測、GPU 計測後の EventAudit/回復確認、監視プロセス生存ハングへの heartbeat 対策（M-01 対象外）。
- **次工程**: **`M-02`（`OPEN` / 既知無害イベントの厳密分類）→ `M-03`（`OPEN` / 連続計測上位コントローラー）→ `M-01`〜`M-03` 累積検証（正式配置・有効化・GPU 実測）**。

## 9. 追補（2026-12-23 `M-02-SAVE`：`M-02` 修正採用・非 GPU 検証完了・`CLOSED`）

- **`M-02`（A 群 / `CLOSED`（修正採用・非 GPU 検証完了））: 既知無害イベントの厳密 XML 分類**
  - `M-02-A`（オフライン回帰）および `M-02-B`（Windows PS 5.1 x64 非 GPU: 候補 168 / 基準 167 チェック、M-01 両版各 54 チェック、旧 WER 39 テスト、実ログ 6 件監査、保存済み実 XML 陽性 PASS、実ログ陽性 SKIP、無残留・RAM/commit 回復 PASS）を反映し、GitHub `main` へ保存（[M-02 記録](automation/M-02-KNOWN-BENIGN-EVENTS-20261223.md)）。M-02-B での候補ソース追加変更はなし。
  - E2C2 当時の `Record ID 53455`〜`53457` 原 XML 未照合、過去の HOLD 未再分類。正式配置・有効化・`TOOL-PINS` 更新・有人正式 Run・GPU 実測は `M-01`〜`M-03` 累積検証へ引き継ぐ。
- **AMD 常駐プロセス確認の追加記録（`M-19` 関連）**: 2026-12-22 および 12-23（同種確認 2 回）の `cmd.exe` 経由 `AMDRSServ.exe`（例: PID `6584`）について、署名・親子関係未照合のため停止・無効化・全体除外せず確認継続。M-19 正式ランチャー統合または M-08 後続レビューで検討（[KNOWN-ISSUES.md](automation/KNOWN-ISSUES.md)）。
- **次工程**: **`M-03`（`OPEN` / 連続計測上位コントローラー）→ `M-01`〜`M-03` 累積検証（正式配置・有効化・`TOOL-PINS` 更新・GPU 実測）**。

## 10. 追補（2026-12-24 `M-03-SAVE`：`M-03` 候補保存・非 GPU 検証完了・正式採用保留・`OPEN` 維持）

- **`M-03`（A 群 / `OPEN`（実装候補保存・非 GPU 検証完了・正式採用保留））: 複数ケース連続計測上位コントローラー**
  - `M-03-A0`（Opus→Neon 引き継ぎ）・`M-03-A1`（ThinkPad オフライン回帰）・`M-03-B`（Windows PS 5.1 x64 非 GPU: M-03 174 / M-01 54 / M-02 168 / M-19 23 / WindowsResource 3、NTFS 33、Stop/Resume 33、実 Mutex 同一セッション確認、実機 150 操作・タイムアウト 0）を反映し、候補 3 本（+765 / -0 行、既存変更 0）を GitHub `main` に保存（[M-03 記録](automation/M-03-ATTENDED-BATCH-20261224.md)）。
  - System `80096`–`80098` `safety_hold` 未解決（Application 39 件は既知 WER 再掲）、全セッション間排他未保証（`Global` アクセス拒否・`Local` 不可視）、子 `L43` pin 不一致、公式カーソル未更新のため正式採用保留。`M-19`・`M-01`・`M-02` は `CLOSED` 維持。
- **次工程**: **`M-01`〜`M-03` 累積正式配置・有人 GPU 検証（別途承認）**。
