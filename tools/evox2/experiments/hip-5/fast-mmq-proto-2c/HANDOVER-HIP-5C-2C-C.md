# 次工程への引き継ぎ（HIP-5C-2C-C）

- **前提到達点**: `HIP-5C-2C-B-5` にて FAST MMQ 限定試作（`d53c2cb/runtime/evox2-pp-a0.exe`, SHA-256 `3e938a26e97a726e86c7a50d70abfb650ec814df3c6c9adb5bb73e506dffeadd`）が、同一 boot (`75002`)・同一監督版 (`d53c2cb3r3`)・P-MODE `Performance` にて既存 baseline (`d53r11c`, `b7f6ccbc...`) 比 **`7.1024×`**（代表値 `46.16050 ms` → `6.49930 ms`, steady 計 120 点）の正式 PASS を達成した。
- **固定比較基準としての保全**: 現在の FAST MMQ 試作実装（`tools/evox2/experiments/hip-5/fast-mmq-proto-2c/proto/`）および試作バイナリ（`d53c2cb`）は固定比較基準として変更せず保全する。

## 1. 未判定事項（混同禁止）

- **実モデル全体 PP `tok/s` 改善率**: 未計測（`7.1024×` は単一 MoE down 相当演算 `balanced512-fixed` の計時であり、実モデル全体ではない）。
- **製品品質**: 未判定（`Stage 1` PASS は `Q8_1` 量子化後の実装正当性であり、実モデル品質 PASS ではない）。
- **製品統合・汎用形状対応**: 未着手。

## 2. 次工程 `HIP-5C-2C-C` の優先順位

1. **実モデルで必要な shape・routing 分布・ubatch 条件の特定**
2. **必要最小限の追加 fixture による適用範囲確認**（例: 非 `balanced` 分布、`K != 640` / `M != 2560`、高 `max_expert_slots` 等）
3. **製品 `MUL_MAT_ID` への限定・opt-in 統合設計**
4. **既存 FAST 展開＋SGEMM への fallback 設計**
5. **TG（`GGML_HIP_FAST_TG_DIRECT_DOT` 含む）・既存量子化経路の回帰防止**
6. **実モデル PP 計測**
7. **Q8_1 追加量子化による実モデル品質評価**

※ VGPR 削減（現在 `VGPR=256`, `vspill=3`, `LDS=24,192 B`）、タイル最適化、F16 展開＋`GemmEx` 代替案は、**初回製品統合後の検討候補**として BACKLOG へ記録する。

## 3. 実機再開時の固定チェックポイント

- **最新正式終了カーソル（B-5 終了時点）**:
  - `OS`: `26300.10253`
  - `boot RecordID`: `75002` / `boot FILETIME`: `134415142975000000`
  - `LUID`: `luid_0x00000000_0x0000d86a`
  - `System`: `75226` / `Application`: `49460`
- 実機再開時は `tools/evox2/startup-check/configs/startup-manifest.hip5c2c-b5-daily.json` 等を用いて現在状態・boot・binding・候補 pin・P-MODE・安全条件と上記カーソル以降のイベント差分を必ず再確認する。
- 旧 HOLD 原本と両 lock は実機および `/srv/evox2-handover/` ZIP に保全済み（変更禁止）。
- 次工程の実機作業はすべて個別承認で扱う。
