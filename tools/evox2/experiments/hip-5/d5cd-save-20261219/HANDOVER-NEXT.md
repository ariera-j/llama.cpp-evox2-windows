# 次回作業の引継ぎ

1. **FAST MMQ 製品統合の品質ゲートから再開**。製品基準 `a650d641ee99198543697e1e3913c593059721f7`、製品候補 `119aeaaab1ad07490f0c1d499a34c42d2ef0bbed`、検証済み F-A01 修正版 `b77fb184453124bb4e0d7173417548b0d70f928f` を照合。MH-Hard の再現的退行 4 件を既存の固定ケースでレビューし、D4A02 PPL 3.9969→4.0015（+0.1151%、+0.5% ゲート PASS）の適用範囲を確認する。D4 は修正前実験版、D5B の数値・PP 非退行は別ゲート。製品候補で MMQ OFF/ON と MTP、32/64k、MH/MH-Hard、PPL・要約、CPU/Vulkan/ROCm、既定 OFF 等価性と回復の各条件を既存計画に沿って絞り込む。w73 の FAST 回帰、64k compute-buffer 警告は統合前残件。正式採用は HOLD、既定 OFF。
2. **TG 直接 dot 統合**。HIP-4 の 32k-on / 64k-off PASS、32k-off / 64k-on HOLD、全 48 層・長文品質・長コンテキスト・既存量子化との非干渉・OFF 等価性・累積回帰の残件を引き継ぐ。既定 OFF、製品未統合。
3. **ROCmFP4 MTP 有効時の PP 低下調査**。上の 2 統合工程後に着手。同一ビルド OFF/Dense/QSA、ROCm/Vulkan、draft 量子化、MTP prefill と MMQ 適用および区間別 profiling、必要時の 128k 以上を候補とする。
4. **PP・TG・MTP の累積性能・品質・安定性検証**。統合後の組合せで実行条件、反復、品質・回復判定を固定。

無人監視 `os.replace` / `WinError 5` は HOLD。WER 再掲の共通判定、安全停止と品質レビューの分離、区間別ロード計時は BACKLOG。今回の保存で監視ルールの有効範囲は変わらない。

[製品候補の累積回帰計画](../fast-mmq-d-e-20261213/e1-porting-candidate/CUMULATIVE-REGRESSION-PLAN.md) · [D5B の数値・品質記録](../../../../../docs/evox2/ROCMFP4-FAST-PLE16-HIP-5C-2C-D5-CUMULATIVE-20261215.md) · [D5C 確定](../../../../../docs/evox2/ROCMFP4-FAST-PLE16-HIP-5C-2C-D5C-FINAL-20261219.md) · [D5D](../../../../../docs/evox2/ROCMFP4-FAST-PLE16-HIP-5C-2C-D5D-20261219.md)
