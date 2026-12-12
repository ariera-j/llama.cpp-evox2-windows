# HIP-5C-2C-C-1〜C-4-R7: FAST MMQ 製品統合・初回実モデル探索性能 保存索引

- **工程**: `HIP-5C-2C-C-1`（適用範囲調査・設計）→ `C-2`（限定統合実装・CPU 模擬試験）→ `C-3 HOLD`（依存監査停止）→ `C-3-R1`（依存監査採用・Windows ROCm Release ビルド PASS）→ `C-4 HOLD` / `R1`〜`R6`（F1・監督・起動ゲート改善）→ `C-4-R7`（在席 32k 実モデル OFF/ON 探索計測完了）
- **基準 `main`**: `488f82991294752c56fc5a7b361bcd52814b8960`（Tree `39ba1432dc26529d0d2ef01c8d2b0304d4971e79`）
- **実験保存ブランチ**: `experiment/hip-5c-2c-c3-fast-mmq-20261212`
  - 実装基点: `ce6ce3646d7da98b028447b8f42697c78f26f897`（Tree `1328d4e0afec26d294c5d0db3c3830efc5efaf47`）
  - 統合コミット: `8f0a1a823ae1722a8ee182aca0f4c8c74ffaf820`（Tree `ac36fb89455c047c7a8e5f194dd5368e2318e049`）
  - 依存監査更新後コミット: `c161aacf586d6c122795d955f48e7211e15bff12`（Tree `971522d7522d5081dec6ebbcffef4599229b95a6`）
  - 固定 worktree: `C:\llama-build\automation\w71`
  - 固定 runtime: `C:\llama-build\automation\w71\build-r-fmmq1\bin\Release`
- **位置づけ**: **探索的性能評価完了**（正式性能採用・製品品質 PASS・現行製品ブランチ `a650d641...` への直接統合は未実施）。

---

## 1. 初回実モデル探索性能（C-4-R7、在席 32k OFF/ON）

- **モデル**: `Qwen3.8-Flash-Next ROCmFP4 FAST PLE16`（93,484,237,760 B、全 49 層 GPU 配置）
- **実行環境**: 同一バイナリ（`C-3-R1`）、同一モデル、同一実入力（`29,557` tokens）、boot `75002`、P-MODE `Performance`、UMA `96 GB`
- **共通引数**: `ctx 32768`, `batch 2048`, `ubatch 1024`, `threads 4`, `KV f16`, `MTP OFF`, `seed 42`, `dispatch ログ OFF`

| 指標 | FAST MMQ OFF | FAST MMQ ON | 比較 / 備考 |
|---|---:|---:|---|
| 実入力トークン | 29,557 | 29,557 | 同一実入力 |
| PP (`tok/s`) | 268.68 | 508.33 | **1.891953 倍（+89.195%）** |
| PP 処理時間 (s) | 110.01004 | 58.14494 | **約 47.15% 削減** |
| TG (`tok/s`) | 10.90 | 10.90 | 生成長が異なるため厳密比較対象外 |
| 生成長 (tokens) | 614 | 567 | — |
| CLI 壁時間 (s) | 214.5505 | 167.9254 | — |
| 最小空き RAM (GiB) | 22.90 | 22.94 | 安全床余裕あり |
| 最小 commit 余裕 (GiB) | 27.30 | 27.34 | — |
| CLI exit / Matrix | exit 0 / 1/1 OK | exit 0 / 1/1 OK | 回復正常、残留なし |
| 管理者転送監視サンプル | 55 件 | 46 件 | 全件 BITS 転送 0・更新プロセス 0（サンプル間短時間活動は排除不可） |

> **単体演算との区別**: `HIP-5C-2C-B` における単体演算 `balanced512-fixed` の **7.1024 倍** と、実モデル全体 PP の **1.892 倍** は明確に区別する。

---

## 2. 発火・数値・品質の現在状態

- **R5 短文スモーク（`ctx 4096`, 27 tokens, dispatch ログ ON）**:
  - PP `41.83` → `90.08 tok/s`
  - `blk.0..46` の 47 層で eligible dispatch を確認、`blk.47` は出力行絞り込みによる `T=1` で設計どおり正常 fallback。
  - R5 イベント監査 HOLD（`System 75238`）は原判定のまま保全。
- **F1 正式 GPU 数値検証**: **未完了**（R4 起動は `backend_setup` 中に監視鮮度切れで停止し演算・数値未到達。R5 で起動前プロセス作成・所有権確定区間の遅延 `2,288 ms` まで絞り込んだが根本原因未確定）。
- **未実施項目**: 実モデル品質評価、PPL、検索、要約、MTP ON、64k、性能再現性確認（各条件複数回）。

---

## 3. ディレクトリ構成

| パス | 内容 |
|---|---|
| `c1-design/` | `C-1` 適用範囲調査・統合設計・fixture 計画・検証計画・引継書 |
| `integration/` | `C-2` 統合ソース 4 ファイル・`integration.patch`、`C-3-R1` 依存監査更新 2 ファイル・`audit-update.patch`・ビルド/ISA/BuildIdentity 証跡 |
| `hold-cumulative/` | `C-3 HOLD`, `C-4 HOLD`, `R1`〜`R6` HOLD 累積記録、R5 dispatch 抜粋、R6 patch |
| `exploratory-32k-r7/` | `C-4-R7` 32k OFF/ON 探索計測結果、BITS 7040 限定処置・原 XML、回復・転送監視証跡 |
| `HANDOVER-NEXT.md` | 次工程引継書（再現性・MTP ON・F1・品質・製品移植判断・運用方針・探索環境用マニフェスト案） |
| `SOURCE-MANIFEST.tsv` | 原本 SHA-256、公開コピー SHA-256、巨大生ログ等の除外項目対応表 |
| `SHA256SUMS` | 本ディレクトリ配下全公開ファイルの SHA-256 |

---

## 4. 原本レビュー ZIP 保全先（`/srv/evox2-handover/`）

| 工程 | ファイル名 | 外側 SHA-256 |
|---|---|---|
| C-1 設計 | `HIP-5C-2C-C-1-REVIEW-20261212.zip` | `4b83775ab334e206466a8d4afc5799ca15f3a50b7b1c3377c82afa9685228e34` |
| C-2 限定統合 | `HIP-5C-2C-C-2-REVIEW-20261212.zip` | `2b537c059ea52c9d277927968abd5750a6d1f58dcc6cb28bc716f8fd26f42b18` |
| C-3 HOLD | `HIP-5C-2C-C-3-HOLD-20261212.zip` | `849745c6b0a13e48908ece8b27e3f14f252711ac34a7a5392d976429635ba15d` |
| C-3-R1 ビルド | `HIP-5C-2C-C-3-R1-REVIEW-20261212.zip` | `3e9d2d7ceda8edeb5485b7dce2b72af8c0965017d5c751937e2259b1107058a2` |
| C-4 HOLD | `HIP-5C-2C-C-4-HOLD-20261212.zip` | `d5d818d12d84cbc51e88d173d078d9b79ec7f4193c7b28bf8b96e5fa1ca5b1e0` |
| C-4-R1 HOLD | `HIP-5C-2C-C-4-R1-HOLD-20261212.zip` | `bf71040eabd6e189925f071608eaf11b0a15c10afb3c15138173c3e411aa2e97` |
| C-4-R2 HOLD | `HIP-5C-2C-C-4-R2-HOLD-20261212.zip` | `75664b10ff476c3a54dee8528875a980331ffa43f0334b4e7d7125849f5dfced` |
| C-4-R2 WIN HOLD | `HIP-5C-2C-C-4-R2-HOLD-WINDOWS-20261212.zip` | `45a45ceb5279cf1aa36d4c43d8bf7511d028a4433b3588486ed1b730a6a67ab0` |
| C-4-R3 HOLD | `HIP-5C-2C-C-4-R3-HOLD-20261212.zip` | `32148139f7ee3885c83fdfa8270a74aa77eaa610230e590f0a5819442efe8e26` |
| C-4-R4 HOLD | `HIP-5C-2C-C-4-R4-HOLD-20261212.zip` | `ee7261b207dde3ebbd0bc4438453acbbed9c6acab2a78ee0cf308778e1d316d7` |
| C-4-R5 HOLD | `HIP-5C-2C-C-4-R5-HOLD-20261212.zip` | `460a07ffbb7c7c46f4be52d625a55e66a30dfa276431fc33a7fa15c92eacb228` |
| C-4-R6 HOLD | `HIP-5C-2C-C-4-R6-HOLD-20261212.zip` | `0e78734aa4e4c7af2038679477b08684d3ab6b378be3619ba3f55dcd0485d8c3` |
| C-4-R7 探索完了 | `HIP-5C-2C-C-4-R7-REVIEW-20261212.zip` | `6a87b01c6fe4bdbfde8d2d32d8682640d539c9f3b626b65ba33a922d9244dc8c` |
