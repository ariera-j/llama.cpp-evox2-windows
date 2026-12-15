# HIP-5C-2C-D5 保存索引（2026-12-15）

- **累積記録**: [ROCMFP4-FAST-PLE16-HIP-5C-2C-D5-CUMULATIVE-20261215.md](../../../../docs/evox2/ROCMFP4-FAST-PLE16-HIP-5C-2C-D5-CUMULATIVE-20261215.md)
- **次工程引継**: [HANDOVER-NEXT.md](HANDOVER-NEXT.md)
- **原本対応・原ログ索引**: [RAW-LOG-INVENTORY.tsv](RAW-LOG-INVENTORY.tsv)

## 収録ディレクトリ

| ディレクトリ | 内容 | 状態・判定 |
|---|---|---|
| [d5a-independent-review/](d5a-independent-review/REPORT.md) | `D5A` 独立レビュー（Opus 5.5 Medium → Gemini 4 Neon Medium） | 数学・GPU・MH 分析 PASS（F-A01 要修正）、正式採用 HOLD |
| [d5b1-tiny-fix/](d5b1-tiny-fix/REPORT.md) | `D5B-1` `F-A01` 方式 A 限定修正（`b77fb184...`）・CPU 回帰 | CPU 境界 `0x02fe0000`・通常 244,533 一致・極小 292 ゼロ化 PASS |
| [d5b2a-build/](d5b2a-build/REPORT.md) | `D5B-2A` Windows Release ビルド（`w72`, `b12708`, `453.746s`）・静的 ISA 比較 | `BuildIdentity=Verified`, runtime 274/274 PASS |
| [d5b2b-gpu-regression/](d5b2b-gpu-regression/GPU-REGRESSION-SUMMARY.md) | `D5B-2B` 実 GPU 数値回帰（6/6 PASS, `tail-001` 安全 HOLD 別保存）・DLL 監査 | 数値 6/6 PASS（51,942,400 finite, 3,566 Stage 1）、DLL `PENDING_OPERATOR_REVIEW` |
| [d5b2b-pp-regression/](d5b2b-pp-regression/PP-REGRESSION-SUMMARY.md) | `D5B-2B-R1` 32k PP 性能回帰（`w71` `b12707` vs `w72` `b12708`, 6 試行） | 性能非退行 PASS（Old `506.330` vs Fixed `506.337` tok/s、ペア比中央値 `0.999526`） |
| [d5b2b-r1-pp-cursor/](d5b2b-r1-pp-cursor/REPORT.md) | `D5B-2B-R1` `Invoke-PP.ps1` 監査カーソル引継ぎ修正・検証 | PS 5.1 構文・UTF-8 BOM・引数伝播 PASS |

## 固定基準 SHA

- 修正前実験版 (`experiment/hip-5c-2c-c3-fast-mmq-20261212`): `c161aacf586d6c122795d955f48e7211e15bff12` (Tree `971522d7522d5081dec6ebbcffef4599229b95a6`)
- 修正版実験版 (`experiment/hip-5c-2c-d5b-tiny-fix-20261215`): `b77fb184453124bb4e0d7173417548b0d70f928f` (Tree `1b44f4dd4ae7993139f4b09256db0bf0ee3acb47`, `rocmfp4-fast-mmq.cu` blob `8afcd898439d80fe1ac1507473065575e3d0da69`)
- 製品移植候補 (`candidate/hip-5c-2c-e1-product-porting-20261213`): `119aeaaab1ad07490f0c1d499a34c42d2ef0bbed` (Tree `00559ec70549ddef2bd6e30b839a05f5fc676dee`) — 不変
- 現行製品 (`codex/vulkan-manifest-cpu-variants-20261124`): `a650d641ee99198543697e1e3913c593059721f7` — 不変
