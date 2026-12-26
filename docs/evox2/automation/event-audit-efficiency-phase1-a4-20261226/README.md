# 管理者一括点検スクリプト Phase 1 A4 保存記録（`EVENT-AUDIT-EFFICIENCY-PHASE1-A4-SAVE-20261226`）

- **保存日**: `2026-12-26 JST`
- **基準リポジトリ**: `ariera-j/llama.cpp-evox2-windows` (`main`)
- **保存前基準 Commit / Tree**: `8d37e0fdf517a3f4a97fcd9d59d22dc12b0f1c8f` / `40faf022565e01d22a6ce2f1e239996c6ac634a5`
- **保存種別**: 保存専用工程（実装修正・A5・Phase 1-B・正式採用・実機配置は行わない）

---

## 1. 保存時の状態表記

- **A4**: **レビュー済み・未正式採用候補**（[`tools/evox2/admin-preflight/`](../../../tools/evox2/admin-preflight/README.md)）
- **A4 独立レビュー判定**:
  - GitHub 候補保存可否: **`READY_FOR_CANDIDATE_SAVE_WITH_CONDITIONS`**
  - Phase 1-B 移行可否: **`READY_FOR_PHASE1_B_WITH_CONDITIONS`**
  - 指摘内訳: **BLOCKER `0` / HIGH `0` / MEDIUM `0` / LOW `2`**（`A4-FIND-01`, `A4-FIND-02`）
  - 候補保存前の必須修正: **`0` 件**
  - A5 修正: **現時点では不要**
- **継続ステータス**:
  - Phase 1-B: **未実施、運用者承認待ち**
  - 管理者実行: **未承認**
  - 正式配置: **HOLD**
  - GPU 検証: **HOLD**
  - 承認済み GPU 計測ケース: **0 件**
  - `M-03`: **OPEN** / `M-19` 原判定: **HOLD**
  - 公式イベントカーソル: **`System 75226` / `Application 49460`**（未更新）
  - `TOOL-PINS`: **未更新**

> [!IMPORTANT]
> 静的検査・仕様モデル検証の PASS を Windows 実行 PASS と混同しない。Windows PS 5.1 本番関数直接テスト `28` 件、mutation test `11` 件、`Add-Type`/C#、Win32 Job Object、実 NTFS ACL/reparse、日本語 `w32tm`、DO 実コマンド型はいずれも **未検証（PASS 未計上）** である。

---

## 2. Phase 1 の目的・全体設計と運用位置づけ

- **目的**: 計測セッション開始前に必要となる管理者権限での点検（Windows Update / 全ユーザー BITS / DO / 時刻同期 / 指定 PID 照合 / 状態スナップショット）を、安全境界・タイムアウト・出力制限・fail-closed 設計を備えた単一の管理者スクリプトへ集約し、手動点検コストと監査漏れリスクを低減する。
- **計測運用上の位置づけ（3 種類共通）**:
  - **実績のある条件での手動計測**
  - **初回手動計測**
  - **自動計測**
  - 上記 3 種類とも、**一連の計測開始前の管理者点検**として使用する設計である。
  - **連続計測では原則として各セルごとに管理者一括点検を繰り返さない**。ただし、既存のセル単位の安全確認、監視、イベント差分確認、資源回復確認等を省略するものではない。
  - 再点検が必要な条件は既存設計・運用規則に従う。
- **配置・信頼境界**:
  - `C:\llama-build\automation` 配下からの管理者実行を禁止。
  - GitHub から取得したスクリプトを運用者が手動で保護配置先に配置する方針を維持（今回の保存工程では実配置しない）。
  - 第一候補: `C:\llama-build\admin-tools`（実機 ACL・祖先の安全性が確認できない場合は不採用）。
  - 代替配置先: `C:\Program Files\Evox2\AdminTools`（中間親 `C:\Program Files\Evox2` を含む確認必須）。
  - 固定出力先: `C:\ProgramData\Evox2\AdminPreflight`（非上書き・ACL 自動修正禁止）。
  - 通常点検から `CommandLine` / CIM / `owner_account` を完全除外。
- **設計文書**:
  - [ADMIN-DEPLOYMENT-PROCEDURE.md](ADMIN-DEPLOYMENT-PROCEDURE.md)
  - [SECURITY-BOUNDARY-DESIGN.md](SECURITY-BOUNDARY-DESIGN.md)
  - [TIMEOUT-AND-PROCESS-DESIGN.md](TIMEOUT-AND-PROCESS-DESIGN.md)
  - [PHASE1-B-NON-GPU-TEST-PLAN.md](PHASE1-B-NON-GPU-TEST-PLAN.md)

---

## 3. A1〜A4 の実装・レビュー経緯

| 段階 | 主な実施内容・レビュー結果 |
|---|---|
| **A1** | Phase 1 管理者一括点検スクリプトの初版実装・オフライン確認。独立レビュー判定 `REVISION_REQUIRED_BEFORE_PHASE1_B`（BLOCKER 2 / HIGH 6 / MEDIUM 4 / LOW 1、計 13 件 `FIND-01`〜`FIND-13`）。 |
| **A2** | `FIND-01`〜`FIND-13` の全 13 件に対応（保護配置境界化、CP932 生バイト復号・言語非依存 0 件判定、PS 5.1 直接テスト 14 件・mutation 9 件新設、ACL/reparse 厳格化、1 子プロセス化・Job Object・30s 予算、CommandLine/CIM/`owner_account` 削除、圧縮 JSON `-Compress` 等）。A2 独立レビューで `A2-FIND-01`〜`A2-FIND-08`（HIGH 3 / MEDIUM 4 / LOW 1）を指摘。 |
| **A3** | `A2-FIND-01`〜`A2-FIND-08` への限定修正（`InheritOnly` ACE 扱い、mutation ベースライン/分類強化、DO 残存接続 `ATTENTION_REQUIRED`、復号失敗 fail-closed、`GetOEMCP()` 優先、`ReadStreamBoundedAsync` 64 KiB 制限＋ドレイン、Leap Indicator 3、直接テスト 22 相当・mutation 11 件拡充）。A3 独立レビューで `A3-FIND-01`〜`A3-FIND-05`（HIGH 2 / MEDIUM 1 / LOW 2）を指摘。 |
| **A4** | `A3-FIND-01`（`Get-RecordField` による `OrderedDictionary`/`Hashtable`/`PSCustomObject` 統一処理）、`A3-FIND-02`（`MUT-02` 一意複数行アンカー化・全 11 件 `count==1`）、`A3-FIND-03`（`test_registry.json` 単一参照元導入・28 ユニーク ID / 11 mutation 統一）、`A3-FIND-04`（長音なし日本語「うるうインジケータ」等・`TryAssignProcessToJobObject` C# ラッパー）を修正、`A3-FIND-05`（LOW）を持越し。 |
| **A4 独立レビュー** | 判定 `READY_FOR_CANDIDATE_SAVE_WITH_CONDITIONS` / `READY_FOR_PHASE1_B_WITH_CONDITIONS`。BLOCKER 0 / HIGH 0 / MEDIUM 0 / LOW 2（`A4-FIND-01`, `A4-FIND-02`）、新規回帰 0 件、A5 不要。 |

---

## 4. 検証区分と入力証跡ハッシュ

| 入力レビュー ZIP | サイズ (bytes) | SHA-256 | 内部 SHA256SUMS |
|---|---:|---|---|
| `EVENT-AUDIT-EFFICIENCY-PHASE1-A4-REVIEW-20261226.zip` | `100,812` | `ff6a7237bb1cf479c01cd75115b807cd296bfc65c88d433bd675b3b7f0bb123d` | `24/24 PASS` |
| `EVENT-AUDIT-EFFICIENCY-PHASE1-A4-INDEPENDENT-REVIEW-20261226.zip` | `28,920` | `4f9ca65c5240dfc33c8b801e32d3119f8d754978addc4ea93a14abf8e05abc50` | `17/17 PASS` |

| 検証区分 | 状態 | 内容 |
|---|---|---|
| `STATIC_ANALYSIS` | **実行済み (`PASS`)** | BOM、`$`/`PS7`/禁止語 0 件、`Get-RecordField`、全 11 mutation LF/CRLF `count==1`、28 ユニーク ID（29 呼出箇所）/`test_registry.json` 整合、文書整合 |
| `SPEC_MODEL_CHECK` | **実行済み (`PASS`)** | 日本語 7 fixture CP932 往復、実スキーマ圧縮 JSON 0/8/16 PID = `6,715 / 9,291 / 11,868 B <= 16,384 B` |
| `PROTECTED_FILES` | **実行済み (`PASS`)** | 基準 `8d37e0f` 保護対象 `142/142` ファイル SHA-256 不変 |
| `ACTUAL_POWERSHELL_EXECUTION` | **未実行（Windows PS 5.1 待ち）** | 本番関数直接テスト `28` 件、mutation test `11` 件 |
| `WINDOWS_RUNTIME_VERIFICATION` | **未実行（Windows 実機待ち）** | `Add-Type`/C#、Win32 Job Object、実 NTFS ACL/reparse、日本語 `w32tm.exe`、DO 実コマンド型、`P1B-00`〜`P1B-09` |

---

## 5. 残存課題と対応必須時期

### Phase 1-B で確認必須
- 通常権限隔離環境での直接テスト `28/28 PASS`
- `PS51_EXPECTED_TEST_IDS_VERIFIED=28/28`
- mutation test `11/11 KILLED`
- 管理者用配置先・祖先・中間親の ACL、所有者、reparse、実効権限
- `ai` / `evox2-runner` からの変更不可
- 配布物 5 ファイルの SHA-256 照合
- 日本語 `w32tm.exe` 実出力と文字コード
- DO 実コマンド型
- `stdout`/`stderr` 64 KiB 超過・ドレイン
- 一時ファイル削除失敗
- 子・孫プロセス停止と残留確認
- Job Object 登録失敗記録

### 正式採用前または後続保守で対応
- `A3-FIND-05` の残存項目（`job_*` キー一部非統一、64 KiB/削除失敗実機確認、`nativeReady=false` フォールバック `Dispose` 競合余地）
- `A4-FIND-01`: `W32Time Stopped` 時の安全側 `exit 3` 昇格
- `A4-FIND-02`: `test_registry.json` の PS ランタイム自己重複検査

### 設計上の残存制約
- 起動前保護は運用者の手動配置・ACL/reparse/SHA-256 確認に依存
- ハードリンク数未検査
- `Process.Start`〜Job 登録間の競合窓
- Job 外 COM サービス
- Job 登録失敗時の孫プロセス残留可能性
- `OverallTimeoutSeconds` は処理予算であり、親プロセス内同期処理の厳密なハードタイムアウトではない

---

## 6. 収録ファイル索引

### 設計・運用計画
- [ADMIN-DEPLOYMENT-PROCEDURE.md](ADMIN-DEPLOYMENT-PROCEDURE.md)
- [SECURITY-BOUNDARY-DESIGN.md](SECURITY-BOUNDARY-DESIGN.md)
- [TIMEOUT-AND-PROCESS-DESIGN.md](TIMEOUT-AND-PROCESS-DESIGN.md)
- [PHASE1-B-NON-GPU-TEST-PLAN.md](PHASE1-B-NON-GPU-TEST-PLAN.md)

### A4 実装報告・検証証跡
- [A4-REPORT.md](A4-REPORT.md)
- [A3-A4-CHANGE-SUMMARY.md](A3-A4-CHANGE-SUMMARY.md)
- [A4-REVIEW-FINDINGS-RESPONSE.tsv](A4-REVIEW-FINDINGS-RESPONSE.tsv)
- [A4-TEST-RESULTS.tsv](A4-TEST-RESULTS.tsv)
- [A4-TEST-COVERAGE-MATRIX.tsv](A4-TEST-COVERAGE-MATRIX.tsv)
- [A4-TEST-ID-INVENTORY.tsv](A4-TEST-ID-INVENTORY.tsv)
- [A4-MUTATION-ANCHOR-VERIFICATION.tsv](A4-MUTATION-ANCHOR-VERIFICATION.tsv)
- [A4-MUTATION-TEST-RESULTS.tsv](A4-MUTATION-TEST-RESULTS.tsv)
- [A4-INPUT-VERIFICATION.tsv](A4-INPUT-VERIFICATION.tsv)

### A4 独立レビュー証跡・可否評価
- [INDEPENDENT-REVIEW-REPORT.md](INDEPENDENT-REVIEW-REPORT.md)
- [INDEPENDENT-REVIEW-FINDINGS.tsv](INDEPENDENT-REVIEW-FINDINGS.tsv)
- [INDEPENDENT-REVIEW-A3-FINDINGS-RESOLUTION.tsv](INDEPENDENT-REVIEW-A3-FINDINGS-RESOLUTION.tsv)
- [INDEPENDENT-REVIEW-A3-A4-DIFF-INVENTORY.tsv](INDEPENDENT-REVIEW-A3-A4-DIFF-INVENTORY.tsv)
- [INDEPENDENT-REVIEW-MUTATION-ANCHOR-VERIFICATION.tsv](INDEPENDENT-REVIEW-MUTATION-ANCHOR-VERIFICATION.tsv)
- [INDEPENDENT-REVIEW-TEST-REGISTRY-VERIFICATION.tsv](INDEPENDENT-REVIEW-TEST-REGISTRY-VERIFICATION.tsv)
- [INDEPENDENT-REVIEW-TEST-COVERAGE-MATRIX.tsv](INDEPENDENT-REVIEW-TEST-COVERAGE-MATRIX.tsv)
- [INDEPENDENT-REVIEW-SAFETY-INVARIANTS.tsv](INDEPENDENT-REVIEW-SAFETY-INVARIANTS.tsv)
- [INDEPENDENT-REVIEW-SOURCE-VERIFICATION.tsv](INDEPENDENT-REVIEW-SOURCE-VERIFICATION.tsv)
- [INDEPENDENT-REVIEW-INPUT-VERIFICATION.tsv](INDEPENDENT-REVIEW-INPUT-VERIFICATION.tsv)
- [INDEPENDENT-REVIEW-VERIFICATION-RESULTS.txt](INDEPENDENT-REVIEW-VERIFICATION-RESULTS.txt)
- [CANDIDATE-SAVE-READINESS.md](CANDIDATE-SAVE-READINESS.md)
- [PHASE1-B-READINESS.md](PHASE1-B-READINESS.md)
- [HANDOVER-NEXT.md](HANDOVER-NEXT.md)

### 配布対象コード（未正式採用候補）
- [`tools/evox2/admin-preflight/`](../../../tools/evox2/admin-preflight/README.md)（7 ファイル、UTF-8 BOM 維持・バイト単位一致）
