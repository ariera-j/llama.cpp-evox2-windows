# HIP-5B-3B-R10A 〜 R4 成果物・候補ソース・限定設計調査（2026-12-07 〜 12-08）

本ディレクトリは `HIP-5B-3B-R10A` から `HIP-5B-3B-R10B-R4` までの一次報告書、マニフェスト、パッチ差分、試験コード、主要証跡、`R4` 最終 `candidate-source`（R3B 最終と同一）、および R4 後の 4 件の限定設計調査を保存する。

> **重要な境界（誤認防止）**:
> - 本ディレクトリの `candidate-source/` は **R3B 実機修正を含む R4 保存時点の最終候補ソース** である（案 A の限定実装・B3-2 実機 PASS）。**R9 後継 EXE による内部 DLL 採取や SSH 切断対策はまだ実装されていない**。
> - **R4 の総合判定は HOLD**（PP-A0 演算起動 0 回、HIP-5C 開始不可、PP 高速化効果未実証）。
> - R10A-R2 の `PASS_LIMITED` は GPU 観測を合成入力に分離した Windows 非 GPU 試験の判定、R3A の `PASS` は Linux オフライン試験の判定、R3B の `PASS` は現 boot `72414` における B3-2 連続 3 点の Windows 実機適格化判定であり、PP-A0 実行の適格化を証明しない。
> - `r4-checkpoint/` に保存した `capsule.UNAPPROVED.json` および `connection.BLOCKED.json` は **BLOCKED / 未承認・非実行用ドラフト** である。
> - EXE、DLL、レビュー ZIP 本体、秘密情報は本ディレクトリに含めない。

## 収録構成

| パス | 内容 |
|---|---|
| `HIP-5B-3B-R10A-REPORT.md` 〜 `HIP-5B-3B-R10B-R4-REPORT.md` | 各工程の一次報告書（原レビュー ZIP からの無変更コピー） |
| `HIP-5B-3B-R10B-R3B-HANDOVER.md`, `R3A-SOURCE-MAPPING.tsv` | R3A から R3B への引き継ぎ文書・ファイル対応表 |
| `manifests/` | 各工程の `MANIFEST.json`（R10A〜R10B-R2, R3A, R3B, R4 の 9 件） |
| `patches/` | `R10A-R1.patch`〜`R1-to-R2.patch`、`R2-to-R3A.patch`、`R3A-to-R3B.patch`、`R3B-initialize-trace.patch`、`R3A-to-R3B-boot-pins.patch` |
| `candidate-source/` | R4 最終候補ソース（R3B 最終と 0 差分。`diagnostic/`、`live/`、`r1/`、`standard/`、PowerShell 全 13 ファイル UTF-8 BOM 維持） |
| `tests/r3a/` | R3A オフライン試験（`run_existing_regression.py`、`test_r3a_option_a.py`、`Test-R3A-WindowsPS51Syntax.ps1`） |
| `evidence/` | R10A〜R10B-R2、R3A（`r3a/`）、R3B（`r3b/`）、R4（`r4/`）の主要な診断・試験サマリ証跡 |
| `r4-checkpoint/` | R4 実行準備資料（未承認 `capsule.UNAPPROVED.json`、起動不可 `connection.BLOCKED.json`、`boot-qualification.json`、`process-env-proposed.json`、`COMMANDS.md`） |
| `design-investigations/` | R4 後の限定設計調査 4 件（`r4-audit/`、`dll-design/`、`recovery-design/`、`internal-census-design/`）およびオフライン試験 32 件の再現手順 |
| `SHA256SUMS` | 本ディレクトリ内ファイルの SHA-256 一覧 |

## 関連正本文書

- 累積記録: [ROCMFP4-FAST-PLE16-HIP-5B-3-CUMULATIVE-20261207.md](../../../../docs/evox2/ROCMFP4-FAST-PLE16-HIP-5B-3-CUMULATIVE-20261207.md)
- GPU 観測設計の再評価: [ROCMFP4-FAST-PLE16-HIP-5B-3-R10-GPU-OBSERVATION-DESIGN-20261207.md](../../../../docs/evox2/ROCMFP4-FAST-PLE16-HIP-5B-3-R10-GPU-OBSERVATION-DESIGN-20261207.md)
- 現行ステータス: [STATUS.md](../../../../docs/evox2/STATUS.md)
