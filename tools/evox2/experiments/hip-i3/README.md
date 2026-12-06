# HIP-I3 設計・診断実装・外部安全監督・Windows非モデル検証 成果物一式

本ディレクトリは、HIP-I3-A〜C2-D4-B の独立レビュー済み成果物、オフライン検証ツール、および Windows 実機非モデル試験の原ログ一式を保存する。確定記録は [HIP-I3 確定記録](../../../../docs/evox2/B12651-ROCMFP4-HIP-I3ABC2-VALIDATION-20261130.md) を参照。

## ディレクトリ構成

| パス | 元アーカイブ | 元ZIP SHA-256 | 収録概要 |
|---|---|---|---|
| `design/hip-i3a/` | `HIP-I3A-REVIEW-20261129.zip` | `611cb91452b2f5fdf6557145aef996711b6c312da41d3772cfbbe87f50ede16e` | I3-A 設計文書・export表・予算CSV・target CSV（4件+SHA256SUMS） |
| `diagnostics/hip-i3b1-original/` | `HIP-I3B1-REVIEW-20261129.zip` | `5ea9dbc12fd7a6500fc4403b6e6d84ce2a28ac4daefa383996dafbb4a3929636` | B1 初版（patch, driver, audit.py, offline tests 等 20件） |
| `diagnostics/hip-i3b1-1/` | `HIP-I3B1-1-REVIEW-20261129.zip` | `db6b81d68f2bdd497530b9e1efe0ca06c04654557dad4b4b331b3ca3521bfeb2` | B1-1 修正版（audit.py 修正・35テスト 21件） |
| `supervisor/hip-i3b2-original/` | `HIP-I3B2-REVIEW-20261129.zip` | `2d45ca921a08083fb7e923f8a1ecb82dccb3803659b39e374672211fba25400e` | B2 初版（※同梱 B1-1 ZIP は重複のため省略、20件） |
| `supervisor/hip-i3b2-1/` | `HIP-I3B2-1-REVIEW-20261129.zip` | `a2f7afc658c4e4da1f75f660e41969690a7a2aa286a17eb5f8ebe52e66ad9b36` | B2-1 修正版（※同梱 B1-1 ZIP は重複のため省略、26件） |
| `results/hip-i3c2a/` | `HIP-I3-C2A-PREPARATION-20261129.zip` | `251cf9a9eb2286da894a26ac6226563267871993f45746b782186c6743b88281` | C2-A 準備・14ファイル転送照合（9件） |
| `results/hip-i3c2b/` | `HIP-I3-C2B-WINDOWS-NATIVE-20261129.zip` | `5b7e3f533815e65c2bb0a8ddb88923400d6c24fd508ffbf2cf3c440c97fbeda1` | C2-B `WindowsNative` 1/1 PASS・C2-A訂正記録（5件） |
| `results/hip-i3c2c/` | `HIP-I3-C2C-NORMAL-DUMMY-20261129.zip` | `6913180776dc4cc976a446780fe910f01c64d6b00418f153b40b84098034f658` | C2-C 通常 dummy `NON_MODEL_PASS` + 原ログ5件（15件） |
| `results/hip-i3c2d123/` | `HIP-I3-C2D123-DUMMY-FAULT-20261130.zip` | `25dd71cbcf66d4d9825cfeb1768dbf2f8c25fbf226dfc579f3bfda4fd8e69bcf` | C2-D1〜D3 故障注入 `3/3 DUMMY_FAULT_PASS` + 原ログ15件（39件） |
| `results/hip-i3c2d4a/` | `HIP-I3-C2D4A-DISCONNECT-20261130.zip` | `5762a247f457a783f21602c90afc91c3ada7925faf320b25b804a3dfc2a89d90` | C2-D4-A 全切断試験 予定 `UNCONFIRMED`（7件） |
| `results/hip-i3c2d4b/` | `HIP-I3-C2D4B-RECOVERY-20261130.zip` | `4f1c1cd0d36bf639a769515a50a6b8b682f7816d456ace87cd52c71187dc596f` | C2-D4-B 回収・実機確認・独立 `replay` PASS + 原ログ5件（10件） |

## B1/B2 の関係と重複同梱 ZIP の復元方法

- `supervisor/hip-i3b2-original/` と `supervisor/hip-i3b2-1/` の元 ZIP には `HIP-I3B1-1-REVIEW-20261129.zip`（SHA-256 `db6b81d68f2bdd497530b9e1efe0ca06c04654557dad4b4b331b3ca3521bfeb2`）が同梱されていた。容量と重複を避けるため Git 上では展開済み `diagnostics/hip-i3b1-1/` を共有し、同梱 ZIP 本体は省略している。
- 固定 B1-1 と B2-1 のテストを実行する場合は、`HIP_I3_B1_DIR` に `diagnostics/hip-i3b1-1/` の絶対パスを指定する。

## オフライン検証・独立 replay 実行方法

```sh
# B1-1 診断判定器テスト（32 PASS / 3 SKIP）
PYTHONPATH=tools/evox2/experiments/hip-i3/diagnostics/hip-i3b1-1 \
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover \
  -s tools/evox2/experiments/hip-i3/diagnostics/hip-i3b1-1/tests -p 'test_hip_i3b1.py' -v

# B2-1 外部安全監督テスト（57 PASS / 1 SKIP）
HIP_I3_B1_DIR="$(pwd)/tools/evox2/experiments/hip-i3/diagnostics/hip-i3b1-1" \
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover \
  -s tools/evox2/experiments/hip-i3/supervisor/hip-i3b2-1 -p 'test_run_hip_i3_load.py' -v
```

## 次工程（HIP-I3-C3）で再固定が必要な項目

1. ライブ監視アダプタ（`Monitor-LlamaProcess.ps1`, `Monitor-Evox2RamDetail.ps1`, `evox2-adlx-gpu-monitor.exe`）の接続設計・実装と `pins` 再固定。
2. 診断ビルド（`evox2-model-load-diag.exe`、累積 SHA `ce6ce3646d7da98b028447b8f42697c78f26f897` + `hip-i3b1.patch`）のビルド実行と実行ファイル・DLL ハッシュの確定。
3. 正常な周期的 `lease` 更新を複数回継続する非モデル試験の追加検証。
4. `HIP-I3-B2-1` の `hip_i3_contract.py` が参照する固定 SHA-256 契約との整合確認。

## HIP-I3-C3 採用成果物（2026-12-04 追記）

- [HIP-I3-C3 累積検証記録](../../../../docs/evox2/B12651-ROCMFP4-HIP-I3-C3-VALIDATION-20261204.md)
- `supervisor/hip-i3c3-b5/`: B-5 採用監督・ADLX tick 68 ms 限定修正（`hip_i3_live_adapter.py` `c9b3b996...`）・B-4-R1 `Monitor-LlamaProcess.ps1`（`1a1fc4e4...`）・WDDM probe ソース・pin manifest（実機固有 `adapter-binding.json` 非収録）
- `audit/r4-r4/`: R4-R4 時刻補正対応再開監査・GPU 再適格化手順・異常電源断復旧と性能健全性方針

## HIP-I3-B1-2〜B1-2E-E 採用成果物（2026-12-05 追記）

- [HIP-I3-B1-2〜B1-2E-E 累積検証記録](../../../../docs/evox2/B12651-ROCMFP4-HIP-I3-B1-2-VALIDATION-20261205.md) · [性能調査引き継ぎ](../../../../docs/evox2/ROCMFP4-FAST-PLE16-HIP-PERFORMANCE-HANDOFF-20261205.md)
- `diagnostics/hip-i3b1-2/`: B1-2 TheRock GPU 識別互換修正（`hip-i3b1-2.patch`）・診断オフラインテスト
- `diagnostics/hip-i3b1-2c-probes/`: HIP/DXGI/D3D12 probe・64 MiB 限定 GPU probe・B1-2C 監督候補
- `supervisor/hip-i3b1-2d-a/`: B-5 起点差分 overlay（`B5-to-B1-2D-A.patch`）・195 pin・限定 GPU メモリ契約
- `supervisor/hip-i3b1-2e-a/`: B1-2E-A driver/監督差分 overlay・`model_load_audit.py`・`fast-reference.json`・テスト
- `results/hip-i3b1-2-model-validation/`: B1-2A-R1〜B1-2E-E 検証報告・公開用計測計画例・`SOURCE-MANIFEST.tsv`（[詳細 README](results/hip-i3b1-2-model-validation/README.md)）
