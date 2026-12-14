# HIP-5C-2C-D1 / D2 / D3 / E-0 / E-1 保存索引（2026-12-13）

- **累積記録本文**: [ROCMFP4-FAST-PLE16-HIP-5C-2C-DE-CUMULATIVE-20261213.md](../../../../docs/evox2/ROCMFP4-FAST-PLE16-HIP-5C-2C-DE-CUMULATIVE-20261213.md)
- **基準 `main`（親コミット）**: `05e004b7cf0294d23838d5759de3a4d931ae449d`
- **製品移植候補ブランチ**: `candidate/hip-5c-2c-e1-product-porting-20261213`（HEAD `119aeaaab1ad07490f0c1d499a34c42d2ef0bbed`, Tree `00559ec70549ddef2bd6e30b839a05f5fc676dee`）
- **現行製品ブランチ**: `codex/vulkan-manifest-cpu-variants-20261124`（`a650d641ee99198543697e1e3913c593059721f7`、不変）

## ディレクトリ構成

| パス | 内容 |
|---|---|
| `d1-32k-pp/` | D1 終了記録（OFF 1 回 `268.73`・ON 2 回 `507.77/507.82`, 試行 4 `transfer-heartbeat.json` `Permission denied` 停止・正式 6 試行未完了）および監視改善 BACKLOG |
| `d2-f1-official/` | D2 正式 F1 GPU 数値検証完了記録（`D-2F`, Stage 1 `1066/1066`, `26,214,400` 有限, `d5ce68deba999aa0`, 56 module census PASS）、`D2A-D2F-ARTIFACTS.tsv`、追加 26 System32 DLL 運用者承認 `OPERATOR-DLL-APPROVAL.json`（原監査 `exit 3` 保全） |
| `d3-mh-screening/` | 2026-12-13 合同 50 run のうち Qwen3.8 20 run の初期報告値記録（後の `d3-mh-3rep-longctx/` で独立検証完了） |
| `d3-mh-3rep-longctx/` | 初回 50 run＋夜間 46 run（計 96 run）独立検証・MH 3 反復厳密採点・64k/128k/256k 要約比較・品質判定 HOLD 報告 |
| `d4-ppl-validation/` | D4A 最小追加ビルド・D4A01 初回 HOLD・`-lv 4` 修正 (`Ppl-R1.ps1`)・D4A02 PPL 本計測 (`+0.1151%`, PASS)・独立集計 CSV |
| `e0-porting-design/` | E-0 現行製品移植設計（7 分類・`P1`〜`P4` 依存行列・案 A `CMakeLists.txt` blob `b34b2a42...`・Gate 0〜5 回帰計画・品質ゲート） |
| `e1-porting-candidate/` | E-1 案 A 審査用候補（`P1`〜`P4` パッチ、コミット・blob・差分記録、Linux PS 7.4.22 監査ログ、`HANDOVER.md`、`REVIEW.md`） |
| `HANDOVER-NEXT.md` | 2026-12-13 夜間 44 run 予定および翌日再開手順（1〜8） |
| `SHA256SUMS` | 本ディレクトリ配下全公開ファイルの SHA-256 |

## 原レビュー ZIP 保全先（`/srv/evox2-handover/`）

| 工程 | ファイル名 | SHA-256 |
|---|---|---|
| D1 終了記録 | `HIP-5C-2C-D1-CLOSEOUT-20261213.zip` | `565bf39bf076a99138dfa0c596e0bd224190ba178cec68e152669eee0a65a5c9` |
| D2 終了記録 | `HIP-5C-2C-D-2-CLOSEOUT-20261213.zip` | `529eed79329614ca22f372178d978b539e8165c1e422c7f4442ec59bff07fa1b` |
| E-0 移植設計 | `HIP-5C-2C-E-0-PORTING-DESIGN-20261213.zip` | `319bad56fac811788ad59a7fdbbf9cddeb75ee4b2c006364ffad76584810e7bd` |
| E-1 製品移植候補 | `HIP-5C-2C-E-1-PORTING-CANDIDATE-20261213.zip` | `e4f22a4a4025f4c4a18a2f98da4640f43316ffc6451d2f0b443812a10c44c89c` |
