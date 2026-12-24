# 次工程への引き継ぎ（2026-12-20 E2C2-SAVE 後）

## 1. 製品統合方針（2026-12-20 運用者決定）

- **FAST PP MMQ**: 製品統合 **承認**。ただし以下を厳守する：
  - 既定値 OFF 維持（`GGML_HIP_FAST_PP_MMQ=0`）。
  - TG direct dot は **OFF 維持・未承認**（今回の承認は PP 高速化のみ）。
  - 既知品質退行（MH-Hard 4 問）、安全性 HOLD、未検証ゲート（B03 product anchor, B06 PPL OFF/ON 等）は保持し、未実施試験の PASS に置き換えない。
  - 現在の常用版は変更しない。今後 **upstream を入れ替え、必要なパッチを移植してから常用版入れ替えを検討**する。
- **Unsloth Original モデル**: upstream PLE16 未対応状態での参考比較用であり、常用モデルではないため検証優先度を下げる。危険な `--load-mode none` 条件の再試行は禁止。

## 2. 最終観測実機状態（参考・次回開始時要再確認）

- **実機基準（`e2c2-b08-fast-vulkan-001` 終了時点）**:
  - System `78669` / Application `53461`
  - Boot FILETIME `134422094525000000`
  - LUID `d7d0`
- 次回実機作業時は上記を現在値と仮定せず、必ず再取得・再確認すること。

## 3. 優先 BACKLOG 項目

1. **複数ケース連続計測機能（`M-03`：`OPEN`・実装候補保存済み／正式採用保留・実機配置未実施）**: 安全性確認済みバイナリの同等以下コンテキスト長での逐次実行（事前点検・終了・Job無残留・RAM/VRAM回復・温度・イベント確認を省略しない上位コントローラー候補 `launcher/Invoke-AttendedBatch.ps1`）。非 GPU 検証完了（[M-03 記録](../../../../../docs/evox2/automation/M-03-ATTENDED-BATCH-20261224.md)）。System `80096`–`80098` `safety_hold` 未解決、全セッション間排他未保証（`Global` アクセス拒否・`Local` 不可視）、子 `L43` pin 不一致、公式カーソル未更新。累積正式配置・有人単独/複数セル GPU 実測後に `CLOSED` 判定。
2. **監視終了競合の根本調査（`M-01`：`CLOSED`・ソース保存済み／実機配置未実施）**: `R1D-R1` 反映後も `1114a-off-001` / `1025a-off-001` で再発したが、`M-01-A/B` にて保持ハンドルと完了証跡を照合する修正を採用・保存した（[M-01 記録](../../../../../docs/evox2/automation/M-01-MONITOR-LIFECYCLE-20261223.md)）。過去時刻差の根因は未確定・過去 HOLD 維持。実機正式配置・有効化・`TOOL-PINS` 更新・有人正式 Run・GPU 実測は `M-01`〜`M-03` 累積検証で実施。
3. **イベント分類の改善候補（`M-02`：`CLOSED`・ソース保存済み／実機配置未実施）**: `SecurityCenter ID 15`（Windows Defender `SECURITY_PRODUCT_STATE_ON`）、`edgeupdate ID 0`（`Service stopped`）の厳密 XML 分類条件を採用・保存した（[M-02 記録](../../../../../docs/evox2/automation/M-02-KNOWN-BENIGN-EVENTS-20261223.md)）。M-02-B での候補追加変更なし、実ログ陽性 SKIP・保存済み実 XML 陽性 PASS、E2C2 当時の `Record ID 53455`〜`53457` 原 XML 未照合、過去 HOLD 維持。正式配置・有効化・`TOOL-PINS` 更新・GPU 実測は `M-01`〜`M-03` 累積検証で実施。
4. **TG 直接 dot 統合と再計測**: `TG-HISTORY-AUDIT-1` に基づき、統合後の 32k/64k/128k/256k 実測ボトルネックに応じて `COMMON-005` / `FA-T` / `FAST direct dot 改善` 等を選定。
5. **その他**: RAM 回復 AboveTolerance 原因調査、`ROCm_Host` compute buffer 警告調査、B06 PPL、製品比較アンカー、日本語要約の生成上限拡張。
