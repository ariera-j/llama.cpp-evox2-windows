# HIP-5C-2C-D5C 実験ツール・検証記録索引（2026-12-18 中間保存）

- **累積報告書**: [ROCMFP4-FAST-PLE16-HIP-5C-2C-D5C-INTERMEDIATE-20261218.md](../../../../docs/evox2/ROCMFP4-FAST-PLE16-HIP-5C-2C-D5C-INTERMEDIATE-20261218.md)
- **次工程引継**: [HANDOVER-NEXT.md](HANDOVER-NEXT.md)

## 保存ファイル一覧

| パス | 内容 |
|---|---|
| `convert_rocmfp4_mtp_gguf.py` | 原本無改変・3 テンソル名＋`compress_ratios[48]: 0->4` 変換＋34/34 テンソル個別 SHA-256 検証スクリプト |
| `test_convert_rocmfp4_mtp_gguf.py` | 合成 GGUF v3 + type `101` 単体テスト（3/3 PASS） |
| `derived-mtp.verify.json` | EVO-X2 実機で生成した派生 MTP GGUF（`16dc7ce2...`）の 34/34 テンソル個別 SHA-256 検証マニフェスト |
| `runs-summary-20261218.json` | 本日 8 試行（`d5c2a` 2 件＋`d5c3b` 6 件）の 144/144 SHA-256 照合済み集計 JSON |
| `d5c3b-attended-r1/` | `D5C-3B-R1`（64k 900s / RAM 監視 930s）適用済み有人ランチャー一式および差分（`d5c2a-to-d5c3b.diff`, `Invoke-D5CAttended.r1.diff`） |

※ 巨大な生ログ（`C:\Users\ai\AppData\Local\Evox2\D5C-3B` / `C:\llama-build\_logs\codex\d5c3b-raw-logs-20261218`）および派生 GGUF 本体（`2.28 GiB`）は GitHub に保存せず、EVO-X2 実機上に保全する。
