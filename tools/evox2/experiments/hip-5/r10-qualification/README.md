# HIP-5B-3B-R10A 〜 R10B-R2 成果物・候補ソース（2026-12-07）

本ディレクトリは `HIP-5B-3B-R10A` から `HIP-5B-3B-R10B-R2` までの一次報告書、マニフェスト、パッチ差分、主要証跡、および `R10B-R2` 最終 `candidate-source` を保存する。

> **重要な境界（誤認防止）**:
> - 本ディレクトリの `candidate-source/` は **R10B-R2 時点の未完了候補ソース** であり、**PP-A0 用 connector（`live/connect.py`）への P-MODE タスク経路の最終配線は未適用** である。
> - **適格化済み実装ではない**。R10B-R2 の総合判定は **HOLD**（B3-2 反復 HOLD、PP-A0 独立 EXE 起動 0 回、実効 DLL・数値照合未実施、**HIP-5C 開始不可**）である。
> - R10A-R2 の `PASS_LIMITED` は GPU 観測を合成入力に分離した Windows 非 GPU 試験の判定であり、GPU 観測・PP-A0 実行の適格化を証明しない。
> - EXE、DLL、レビュー ZIP 本体、秘密情報は本ディレクトリに含めない。

## 収録構成

| パス | 内容 |
|---|---|
| `HIP-5B-3B-R10A-REPORT.md` 〜 `HIP-5B-3B-R10B-R2-REPORT.md` | 各工程の一次報告書（原レビュー ZIP からの無変更コピー） |
| `manifests/` | 各工程の `MANIFEST.json`（6 件） |
| `patches/` | `R10A-R1.patch`、`R10A-R1-to-R2.patch`、`R10B-to-R1.patch`、`R1-to-R2.patch` |
| `candidate-source/` | R10B-R2 最終候補ソース（`diagnostic/`、`live/`、`r1/`、`standard/`、PowerShell 全 12 ファイル UTF-8 BOM 維持） |
| `evidence/` | 主要な診断・試験サマリ証跡（14 ファイル） |
| `SHA256SUMS` | 本ディレクトリ内ファイルの SHA-256 一覧 |

## 関連正本文書

- 累積記録: [ROCMFP4-FAST-PLE16-HIP-5B-3-CUMULATIVE-20261207.md](../../../../docs/evox2/ROCMFP4-FAST-PLE16-HIP-5B-3-CUMULATIVE-20261207.md)
- GPU 観測設計の再評価: [ROCMFP4-FAST-PLE16-HIP-5B-3-R10-GPU-OBSERVATION-DESIGN-20261207.md](../../../../docs/evox2/ROCMFP4-FAST-PLE16-HIP-5B-3-R10-GPU-OBSERVATION-DESIGN-20261207.md)
- 現行ステータス: [STATUS.md](../../../../docs/evox2/STATUS.md)
