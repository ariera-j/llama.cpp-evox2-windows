# HIP-5C-2C-C-3 HOLD〜C-4-R7 累積記録（HOLD 経緯・監督改善・BITS 限定処置）

本書は、`HIP-5C-2C-C-3` から `C-4-R7` までの HOLD 原因と対処を累積整理した記録である。過去の HOLD 判定、旧 lock、既存の正式監督原本はすべて無変更で保全している。

---

## 1. 工程別サマリー

| 工程 | 状態 | 主な事象・原因 | 対処・次工程への引き継ぎ |
|---|---|---|---|
| `C-3 HOLD` | HOLD | `Invoke-CodexBuild.ps1 -PreflightOnly -Offline` で `VerifyDependencies` が新規 `ggml/src/ggml-hip/CMakeLists.txt` blob（`9a308d92...`）を未レビューとして拒否 | `C-3-R1` で CMake 差分レビュー・監査モジュール/テスト更新・Isolated 回帰 PASS 後にビルド完了（`c161aacf5`） |
| `C-4 HOLD` | GPU 起動前 HOLD | 最小 `f1-host.exe` ビルド PASS（`1149a3ce...`）したが、F1 を受け入れる正式安全監督接続・メモリ上界契約が未確立 | `SUPERVISOR-CONNECTION.md` と `MEMORY-PLAN.md` に最小接続案を整理 |
| `C-4-R1 HOLD` | GPU 起動前 HOLD | B-5 終了カーソル（System `75226` / App `49460`）からの正式 `EventAudit` で 9 件中 3 件（`IsolatedUserMode` 2/5, `Edge` 256）が `safety_hold` | 個別イベント処置承認と専用受付・環境・census 配線へ |
| `C-4-R2 HOLD` | GPU 起動前 HOLD | F1 専用受付・census・オフライン 13/13 PASS、R11C 22/22 PASS したが Windows 隔離配置・証跡版ビルド・非 GPU 適格化待ち | `Windows-stage.zip`（`6a249233...`）を保全 |
| `C-4-R2 WIN` | GPU 起動前 HOLD | 証跡版ホスト配置・ビルド後、F1 の根拠付きメモリ予算と正式 observer 連結下の資格が未成立 | `MEMORY-DECISION.md` に予算整理 |
| `C-4-R3 HOLD` | GPU 起動前 HOLD | 現 boot `75002` の P-MODE/WDDM/presence 確認、PlanOnly 4 セル展開。R2 `qualify` と実 F1 `connector` の observer 差により F1 資格未成立 | F1 在席試験と実モデル手順を分離 |
| `C-4-R4 HOLD` | F1 演算前 HOLD / 4k OFF HOLD | ① **F1**: `backend_setup` 中 `admitted -> worker_bound` 間 `2,328 ms` 空白で `resource sample missing` ラッチ（演算未到達）。② **4k OFF**: `PP 41.83 tok/s` 完走も Matrix 中に `System 75236`（BITS 7040）発生し `safety_hold` | F1 は spawn 前同期計測へ、モデルは起動直前停止連携へ |
| `C-4-R5 HOLD` | F1 未起動 / 4k ON HOLD | ① **F1**: 非 GPU 計時でプロセス作成・所有権確定区間 `2,288 ms` まで絞り込み（待機契約なしのため未起動）。② **4k ON**: `PP 90.08 tok/s`（`blk.0..46` 発火、`blk.47` T=1 fallback）も Watch 停止通知（`System 75238`）後に CLI が起動し HOLD | R6 で Windows Job・STOP 連携を実装 |
| `C-4-R6 HOLD` | 32k OFF 開始前 HOLD | R6 起動ゲート（初期スレッド停止作成＋解放直前監査＋Win32 Job 回収）が `System 75244`（BITS 7040）を検出し、0.481 秒で所有 CLI を解放せず回収 | 待機 PID 作成前にも既存 Assert を置く `followup-pre-create-gate.patch` を保全し R7 へ |
| `C-4-R7` | 探索計測完了 | R6 基盤を維持し、BITS 7040 往復 2 件のみ限定処置＋管理者転送/更新監視（5 秒周期）併用で 32k OFF/ON 完走 | R7 限定処置は通常 `EventAudit` に恒久採用しない |

---

## 2. 論点別の区別記録

1. **F1 専用監督接続**:
   - `PP-A0` 契約の形式借用を行わず、`ExternalLease`・実 PID/Creation FILETIME・親 QPC・`module-census`・raw stdout/stderr SHA へ拘束する専用接続を設計・実装した。
   - ただし R4 で `backend_setup` 中の監視鮮度切れ（`2,328 ms` 空白）により停止し、R5 でプロセス作成・パイプ初期化・所有権確定区間（`2,288 ms`）の遅延と特定したが、無害 CPU 子では再現せず根本原因は未確定（待機機構導入が要るため F1 正式 GPU 数値検証は未完了）。
2. **メモリ上界問題**:
   - `C-4`〜`R3` で `f1-host.exe` の device/host 予約各 `2 GiB` とモデル側 `RAM/commit 16 GiB` 停止床・開始時 `commit 110 GiB` 上限を区別して設計した。
3. **P-MODE・監視鮮度**:
   - P-MODE `Performance`（boot `75002`, Method ID 2）と Watch heartbeat 5 秒・鮮度期限（`15` 秒 / F1 側既存期限）を維持し、期限緩和を行わずに運用した。
4. **R5 の Watch 停止後にも CLI が起動した問題**:
   - Matrix 準備中の `System 75238` 発生に対し、Watch の STOP 通知から手動停止までの間に `8.536` 秒差で CLI が起動した（内部 exit 0 だが監査は HOLD）。
5. **R6 の Windows Job・STOP 連携修正**:
   - `Model-Child.cs` 等により初期スレッド停止状態で CLI を作成し、解放直前監査で `System 75244` を検出して解放せず Win32 Job ごと `0.481` 秒で回収・遮断できることを実機実証した（起動前にも遮断する `followup-pre-create-gate.patch` を併せて保存）。
6. **R7 の BITS 7040 限定処置**:
   - R7 の 2 セル専用 receipt に限定し、原 `EventAudit` で `safety_hold` となった System SCM `7040`（Level 4, `param4=BITS`, 手動⇄自動の往復）2 件（OFF 実行中の `75247` / `75248`、および開始前記録の `75244` / `75245`）について、原 EventAudit 判定・原 XML・RecordID・時刻を保全した上で R7 停止数から差し引いた。
   - **恒久変更ではない**: 通常 `EventAudit` の恒久ルールには組み込んでいない。
7. **管理者による転送・更新監視**:
   - 管理者 PowerShell で `Get-BitsTransfer -AllUsers` と対象更新プロセスを 5 秒周期監視（15 秒鮮度）し、OFF `55` サンプル・ON `46` サンプルすべてで BITS 転送ジョブ `0`・対象更新プロセス `0` を確認（サンプル間の短時間活動は原理上排除できない）。
   - 最新終了観測カーソルは **System `75248` / Application `49579`**。
