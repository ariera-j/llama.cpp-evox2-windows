# HIP-I3-B1-2〜B1-2E-E 実験ツール・検証結果一覧

本ディレクトリは、HIP-I3-B1-2A-R1 〜 B1-2E-E の診断パッチ・読み取り専用/限定 GPU probe・監督 overlay・検証レポートを保存する。累積検証記録は [B12651-ROCMFP4-HIP-I3-B1-2-VALIDATION-20261205.md](../../../../../../docs/evox2/B12651-ROCMFP4-HIP-I3-B1-2-VALIDATION-20261205.md) を参照。

## 1. ディレクトリ構成と元アーカイブ対応

| パス | 元アーカイブ | 元 ZIP SHA-256 | 収録概要 |
|---|---|---|---|
| `diagnostics/hip-i3b1-2/` | `HIP-I3-B1-2-AND-B1-2A-R2-BUILD-20261204.zip` | `93c646cacb265cd433a09fa405de9a3b04ee4a482e1adb711003b0f06a2b960c` | B1-2 GPU 識別互換修正・`hip-i3b1-2.patch`・`audit.py`・テスト |
| `diagnostics/hip-i3b1-2c-probes/` | `HIP-I3-B1-2C-LIMITED-GPU-VALIDATION-20261204.zip` | `068706ca4b14b8e7bcfd36e1afd434e7a1473699084c89dd883b8dcf194b0bce` | HIP/DXGI/D3D12 probe・64 MiB 限定 GPU probe・B1-2C 監督候補 |
| `supervisor/hip-i3b1-2d-a/` | `HIP-I3-B1-2D-A-MEMORY-AND-SUPERVISOR-REVIEW-20261204.zip` | `c520ff07bdcd12ffe16f3e2621e9882587b665630f0ff5feba3874dc7602cbb0a` | **差分 overlay**（B-5 起点 `B5-to-B1-2D-A.patch`）・195 pin・メモリ契約・テスト |
| `supervisor/hip-i3b1-2e-a/` | `HIP-I3-B1-2E-A-MODEL-LOAD-REVIEW-20261205.zip` | `eb666a94f9bf7f7aaf731615fd1400fa3e768ebe9f2639cd82c074360db9389b` | **差分 overlay**（`B1-2-R2-to-B1-2E-A-driver.patch`, `B1-2D-A-to-B1-2E-A-supervisor.patch`）・`model_load_audit.py`・`fast-reference.json`・テスト |
| `results/hip-i3b1-2-model-validation/` | B1-2A-R1 / B1-2B / B1-2D-B / B1-2E-B1〜E | 各報告・`SOURCE-MANIFEST.tsv` 参照 | 報告一式・公開用計測計画例（`.example.psd1`）・`SOURCE-MANIFEST.tsv`（元 SHA/公開 SHA 対応） |

## 2. 基準リビジョンと適用順序（D-A / E-A overlay の再構成手順）

`supervisor/hip-i3b1-2d-a/` および `supervisor/hip-i3b1-2e-a/` は既存 B1-1 / B-5 に対する **差分 overlay** である。完全な監督・診断ツリーを再構成する順序は以下の通り：

1. **診断ドライバ**: 固定 base `ce6ce3646d7da98b028447b8f42697c78f26f897` → `diagnostics/hip-i3b1-2/b1-2/hip-i3b1-2.patch` → `supervisor/hip-i3b1-2e-a/B1-2-R2-to-B1-2E-A-driver.patch`
2. **外部監督ツリー**: `supervisor/hip-i3c3-b5/`（B-5）→ `supervisor/hip-i3b1-2d-a/candidate-overlay/`（`B5-to-B1-2D-A.patch` 相当）→ `supervisor/hip-i3b1-2e-a/candidate-overlay/`（`B1-2D-A-to-B1-2E-A-supervisor.patch` 相当）

- **承認境界**: E-A 監督では通常の `model` プロファイルは `exit 3 / HOLD` を維持しており、実モデル試験には個別承認付き `model-experiment` プロファイルが必要である。公開版には承認済み実機カプセル・`adapter-binding.json`・SSH 鍵・内部 IP を含めていない。
- **非推奨スクリプトの除外**: B1-2E-C で後処理 `ConvertTo-Json` ハングを起こした `b12ec_run_short.ps1` は推奨ツールとして収録していない。長文計測には `tools/evox2/benchmark/Invoke-BenchmarkMatrix.ps1` を使用する。

## 3. 収録ファイルのオフラインテスト実行例

```sh
# B1-2 診断オフラインテスト
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover \
  -s tools/evox2/experiments/hip-i3/diagnostics/hip-i3b1-2/b1-2/tests -p 'test_hip_i3b1_2.py' -v

# B1-2E-A 監督・モデル配置監査オフラインテスト（B1-2D-A/E-A overlay 統合確認）
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover \
  -s tools/evox2/experiments/hip-i3/supervisor/hip-i3b1-2e-a/tests -p 'test_hip_i3_b12ea.py' -v
```
