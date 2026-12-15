# HIP-5C-2C-D4：PPL 精度検証（2026-12-14）

- **PPL 検証報告書**: [D4-PPL-VALIDATION-REPORT.md](D4-PPL-VALIDATION-REPORT.md)
- **独立集計 CSV**: [ppl_d4a02_summary.csv](ppl_d4a02_summary.csv)（2026-12-15 追記: `chunks` 列が `0` となっていた不備を原ログ照合値 `2, 2, 48, 48, 48, 48` に修正。原因は集計スクリプト `parse_chunk_ppls()` が `[idx]val` 形式のみに一致し、`stdout.log` の空白区切り `offset ppl mean_nll std_nll` 形式に一致しなかったため。原ログ・既存 PPL 判定は不変）
- **計測スクリプト**:
  - 初回版 [Ppl.ps1](Ppl.ps1)（SHA-256 `1f87b5e20efc90f2c79a0a6d40db369a7a5f5f3ad96288f309ea0e9db5102658`）
  - 修正版 [Ppl-R1.ps1](Ppl-R1.ps1)（SHA-256 `d274ab9c2d66e141021c845eaa97707911b6556f66c1b73d1edc1aacb538d92a`、UTF-8 BOM 付き、`-fa on -lv 4 --fit off`）
- **原ログ・準備記録台帳**: [D4A-RAW-LOG-INVENTORY.tsv](D4A-RAW-LOG-INVENTORY.tsv)
