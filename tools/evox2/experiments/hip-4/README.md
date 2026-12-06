# HIP-4：FAST PLE16 TG 単体プロファイリング・直接 dot 高速化 実験成果物一式

本ディレクトリは、**HIP-4A 〜 HIP-4C-4-R2**（2026-12-05 〜 2026-12-06 JST）の実験ソース・パッチ・検証ツール・集計結果を保存する。確定した累積検証報告は [ROCMFP4-FAST-PLE16-HIP-TG-DIRECT-DOT-VALIDATION-20261206.md](../../../../docs/evox2/ROCMFP4-FAST-PLE16-HIP-TG-DIRECT-DOT-VALIDATION-20261206.md) を参照。

- **基準ソース SHA**: `ce6ce3646d7da98b028447b8f42697c78f26f897`（HIP-2/3 累積実装）
- **固定製品 SHA（未変更）**: `a650d641ee99198543697e1e3913c593059721f7`
- **注意**: `diagnostics/`（HIP Event 計器 v1/v2）と `direct-dot/`（TG 直接 dot 採用候補）は**別系統かつ排他的な実験パッチ**である。実機性能検証済みの直接 dot 候補 DLL ソース（`direct-dot/hip-fast-tg-direct-dot.patch`）には診断計器を含まない。

## ディレクトリ構成

| パス | 内容 | 基準・備考 |
|---|---|---|
| `tg-a0-bench/` | TG-A0 単体ベンチ（`evox2-tg-a0.cpp`, `verify_reference.py`, `tg-a0-edges.patch`, PS1 ビルド/検証） | 対象演算のみの固定形状・ID スケジュール検証器 |
| `diagnostics/v1/` | HIP Event 診断計器 初版（`hip-fast-tg-profile.patch`, `analyze_tg4a.py`） | HIP-4B-4A / 4B-4B |
| `diagnostics/v2/` | HIP Event 診断計器 修正版（`hip-fast-tg-profile.patch`, `analyze_tg4a.py`, `tests/`, `evidence/`） | HIP-4B-4C / 4B-4D（`PARTIAL`・負値保全・ASan/UBSan モック・replay テスト） |
| `direct-dot/` | **採用候補**：FAST PLE16 単 token 直接 dot パッチ（`hip-fast-tg-direct-dot.patch`, `hip4c2_run_once.ps1`, `offline/`） | `ce6ce3646` 起点。`GGML_HIP_FAST_TG_DIRECT_DOT=1` で有効（**既定 OFF**） |
| `launchers/` | 計測・反復・実モデル Matrix 用ランチャーとイベントゲート修正差分 | `hip4b3_*`, `hip4c3_r1_*`, `hip4c4_*`, `hip4c4_r2_phase_b.py` + `phase-b-r2-event-gate.diff` |
| `results/` | 単体・反復（12 独立プロセス）・実モデル（32k/64k OFF/ON）・アーカイブ照合表 | `ARCHIVE-INVENTORY.tsv`, `OFF-ON-MODEL-PERFORMANCE.tsv` 他 |
| `SOURCE-MANIFEST.tsv` | 原本パス・SHA-256 と公開版パス・SHA-256 の対応表 | サニタイズ有無・理由を記録 |

## パッチ適用順序（排他構成）

1. **基準のみ（TG-A0 単体ベンチ）**: `ce6ce3646d7da98b028447b8f42697c78f26f897` 上に `tg-a0-bench/evox2-tg-a0.cpp` を配置して単体 EXE をビルド。
2. **詳細プロファイリング再現（診断系・性能計測不可）**: `ce6ce3646` に `diagnostics/v2/hip-fast-tg-profile.patch` を適用（`GGML_HIP_FAST_TG_PROFILE=ON`）。
3. **直接 dot 採用候補（clean 実装）**: `ce6ce3646` に `direct-dot/hip-fast-tg-direct-dot.patch` を適用（診断計器は適用しない）。`tg-a0-bench/tg-a0-edges.patch` は edge/compact fixture 用。

## オフライン検証コマンド

```sh
# 1. 診断 v2 offline tests（check_analysis / check_patches）
PYTHONDONTWRITEBYTECODE=1 python3 tools/evox2/experiments/hip-4/diagnostics/v2/tests/check_analysis.py
PYTHONDONTWRITEBYTECODE=1 python3 tools/evox2/experiments/hip-4/diagnostics/v2/tests/check_patches.py

# 2. 直接 dot C++ CPU 模擬テスト（offline/run.py）
PYTHONDONTWRITEBYTECODE=1 python3 tools/evox2/experiments/hip-4/direct-dot/offline/run.py
```

## 非公開成果物の保管方針

生成 EXE・DLL・GGUF・巨大生ログ・実機固有 `adapter-binding.json`・`r4c4_runtime_artifacts.json` 等は公開リポジトリへ収録しない。原本 RunId・ローカル保管先・ハッシュは [検証報告](../../../../docs/evox2/ROCMFP4-FAST-PLE16-HIP-TG-DIRECT-DOT-VALIDATION-20261206.md) および `results/ARCHIVE-INVENTORY.tsv` を参照。
