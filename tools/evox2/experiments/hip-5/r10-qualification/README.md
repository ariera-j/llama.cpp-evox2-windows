# HIP-5B-3B-R10A 〜 R11D-2-R2E 成果物・候補ソース・後継 PP-A0 ソース（2026-12-07 〜 12-10）

本ディレクトリは `HIP-5B-3B-R10A` 〜 `R10B-R4`、R4 後の限定設計調査 4 件、および `HIP-5B-3B-R11A` 〜 `HIP-5B-3B-R11D-2-R2E`（13 工程）の一次報告書、マニフェスト、パッチ差分、試験コード・fixture、主要証跡、最新 `R2E` `candidate-source`、および後継 PP-A0 の最終 `pp-source`（`R11A`〜`R11C` 同一）を保存する。

> **重要な境界（誤認防止）**:
> - 本ディレクトリの `candidate-source/` は **R2E 最終候補ソース**（案 B 独立観測・SSH 切断対策・FILETIME 限定修正）である。R4・R11C・R2A 等の旧候補へ戻さない。
> - `pp-source/` は **R11A〜R11C の実ビルド入力と一致する後継 PP-A0（`evox2-pp-a0.exe`, `162,304 B`, SHA-256 `b7f6ccbc41768f389a1b63da0bc92e1da7a051c402d373a9e1448723c9196ff5`）の最終 C++ ソース**である。
> - **R2E の総合判定は HOLD（`unqualified event`）**: `small-2-valid` で後継 EXE が初回起動・実 GPU 演算 exit 0（`548 ms`）し、保存済み実出力のオフライン 51,200 点一致および 56 module 内部 census を確認したが、回復中の既知 WER 再掲 27 件（`48293`–`48319`）により HOLD。正式 run 内 census 監査・回復 3 点・P-MODE 終了監査・`terminal-confirmation` は未成立であり、**HIP-5C-1 未開始・PP 高速化効果未実証**。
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

- R11A〜R2E 累積記録: [ROCMFP4-FAST-PLE16-HIP-5B-3-R11-R2E-CUMULATIVE-20261210.md](../../../../docs/evox2/ROCMFP4-FAST-PLE16-HIP-5B-3-R11-R2E-CUMULATIVE-20261210.md)
- R10〜R4 累積記録: [ROCMFP4-FAST-PLE16-HIP-5B-3-CUMULATIVE-20261207.md](../../../../docs/evox2/ROCMFP4-FAST-PLE16-HIP-5B-3-CUMULATIVE-20261207.md)
- GPU 観測設計再評価: [ROCMFP4-FAST-PLE16-HIP-5B-3-R10-GPU-OBSERVATION-DESIGN-20261207.md](../../../../docs/evox2/ROCMFP4-FAST-PLE16-HIP-5B-3-R10-GPU-OBSERVATION-DESIGN-20261207.md)
- 現行ステータス: [STATUS.md](../../../../docs/evox2/STATUS.md)
