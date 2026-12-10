# HIP-5B-3B-R10A 〜 R11D-2-R2F-B-R1・HIP-5C-1 成果物・候補ソース・後継 PP-A0 ソース（2026-12-07 〜 12-10）

本ディレクトリは `HIP-5B-3B-R10A` 〜 `R10B-R4`、R4 後の限定設計調査 4 件、`HIP-5B-3B-R11A` 〜 `HIP-5B-3B-R11D-2-R2F-B-R1`（`R2F-A` / `R2F-B` / `R2F-B-R1` 含む）、および `HIP-5C-1` の一次報告書、マニフェスト、パッチ差分、試験コード・fixture、主要証跡、最新 **`R2F-B` 最終適格化済み `candidate-source`**（`events.py` SHA-256 `89644998389b4fad39dd1678d8630cb192ec86390ed547ad806b7fb1a57ac44d`）、および後継 PP-A0 の最終 `pp-source`（`R11A`〜`R11C` 同一）を保存する。

> **重要な境界（誤認防止）**:
> - 本ディレクトリの `candidate-source/` は **`R2F-B` 最終適格化済み候補ソース**（`R2F-A` 既知 WER 限定分類 + `R2F-B` `StorePath` 単独行・重複識別子拒否修正）である。`R2F-A` 原版（`bd012dc0...`）との差分は `patches/r11d-2-r2f-a-events.patch` / `patches/r11d-2-r2f-b-events.patch` で区別保存している。R4・R11C・R2A・R2E 等の旧候補へ戻さない。
> - `pp-source/` は **R11A〜R11C の実ビルド入力と一致する後継 PP-A0（`evox2-pp-a0.exe`, `162,304 B`, SHA-256 `b7f6ccbc41768f389a1b63da0bc92e1da7a051c402d373a9e1448723c9196ff5`）の最終 C++ ソース**である。
> - **`R2E` および `R2F-B` の総合判定は HOLD**（保持、遡及変更なし）。**`R2F-B-R1`（`small-2-valid` 正式適格化）および `HIP-5C-1`（`balanced512-fixed` 初回正式 PP 性能計測）は PASS**。**`HIP-5C-2` は未開始、PP 高速化実装は未実施、PP 高速化倍率は未評価**。
> - `r4-checkpoint/` および `r2e-checkpoint/` に保存した `*.BLOCKED.json` / `*.UNAPPROVED.json` は **BLOCKED / 非実行用履歴資料**である。
> - EXE、DLL、レビュー ZIP 本体、生 dump、秘密情報、lease token、不要な生 XML は本ディレクトリに含めない。

## 収録構成

| パス | 内容 |
|---|---|
| `HIP-5B-3B-R10A-REPORT.md` 〜 `HIP-5B-3B-R11D-2-R2E-REPORT.md` | 各工程の一次報告書（原レビュー ZIP からの無変更コピー）および `HIP-5B-3B-R11D-2-R2B..R2E-{APPROVALS,RESUME}.md` |
| `HIP-5B-3B-R10B-R3B-HANDOVER.md`, `R3A-SOURCE-MAPPING.tsv`, `handover/` | 工程間引き継ぎ文書・DLL closure / internal census / Windows ビルド設計文書 |
| `manifests/` | 各工程の `MANIFEST.json`（R10A〜R10B-R4 の 9 件 + R11A〜R11D-2-R2E の 13 件） |
| `patches/` | R10A〜R3B パッチおよび R4→R11A〜R2D→R2E、R9→R11A/R11C 差分一式 |
| `candidate-source/` | **最新 R2E 候補ソース**（`diagnostic/`、`live/`、`r1/`、`standard/`、PowerShell 全 13 ファイル UTF-8 BOM 維持） |
| `pp-source/` | **後継 PP-A0 最終 C++ ソース**（`R11A`〜`R11C` 同一、`internal-census-v1` + `PinnedFileGuard`） |
| `pp-build/` | R11C 後継 EXE ビルド manifest（`PP-A0-BUILD-MANIFEST.json`）・静的検査出力・compile ログ（EXE 非同梱） |
| `tests/r3a/`, `tests/r11/` | R3A オフライン試験および R11A〜R2E 試験・fixture（R11C `tests/fixtures/recovery.json`、R2E `REPLAY.md` / `fixtures/r2d/` / `terminal-tests/` 含む） |
| `evidence/` | R10A〜R4 証跡、R11D-1-R1 切断 lease 要約（token redacted）、R2E `small-2-valid` 公開可能証跡（`small-runtime/`、`wer-historical-match.json` 等、生 XML 除外） |
| `r4-checkpoint/`, `r2e-checkpoint/` | R4 ドラフトおよび R2E `small-2-valid` 履歴チェックポイント（`*.BLOCKED.json`）・`HIP-5C-1-PREPARATION.md`・`hip-5c-1-allocation-plan.json`・`small-worker-offline-audit.json` |
| `design-investigations/` | R4 後の限定設計調査 4 件（`r4-audit/`、`dll-design/`、`recovery-design/`、`internal-census-design/`） |
| `SHA256SUMS` | 本ディレクトリ内全ファイルの SHA-256 一覧 |

## 関連正本文書

- PP 高速化入口文書: [ROCMFP4-FAST-PLE16-HIP-PP-OPTIMIZATION-20261210.md](../../../../../docs/evox2/ROCMFP4-FAST-PLE16-HIP-PP-OPTIMIZATION-20261210.md)
- R2F-A〜HIP-5C-1 累積記録: [ROCMFP4-FAST-PLE16-HIP-5B-R2F-HIP5C1-CUMULATIVE-20261210.md](../../../../../docs/evox2/ROCMFP4-FAST-PLE16-HIP-5B-R2F-HIP5C1-CUMULATIVE-20261210.md)
- R11A〜R2E 累積記録: [ROCMFP4-FAST-PLE16-HIP-5B-3-R11-R2E-CUMULATIVE-20261210.md](../../../../../docs/evox2/ROCMFP4-FAST-PLE16-HIP-5B-3-R11-R2E-CUMULATIVE-20261210.md)
- R10〜R4 累積記録: [ROCMFP4-FAST-PLE16-HIP-5B-3-CUMULATIVE-20261207.md](../../../../../docs/evox2/ROCMFP4-FAST-PLE16-HIP-5B-3-CUMULATIVE-20261207.md)
- GPU 観測設計再評価: [ROCMFP4-FAST-PLE16-HIP-5B-3-R10-GPU-OBSERVATION-DESIGN-20261207.md](../../../../../docs/evox2/ROCMFP4-FAST-PLE16-HIP-5B-3-R10-GPU-OBSERVATION-DESIGN-20261207.md)
- 現行ステータス: [STATUS.md](../../../../../docs/evox2/STATUS.md)
