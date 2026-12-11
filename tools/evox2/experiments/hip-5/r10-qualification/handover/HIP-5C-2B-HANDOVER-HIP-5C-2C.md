# HIP-5C-2B → HIP-5C-2C 引き継ぎ文書（2026-12-11）

## 1. HIP-5C-2B 到達点と固定基準

- **HIP-5C-2B 判定**: R3 の正式 1 プロセス（旧監督版、`pp1`）と R4 の正式 2 プロセス（修正後監督版、`pp2`・`pp3`）で **PASS**。独立 3 プロセス・計 81 dispatch・steady 60 サンプルを確定ベースラインとして採用・保全済み。
- **P-MODE 修正正式採用**: `candidate-source/live/connect.py`（`7143dc7a...`）および `candidate-source/live/PModeTaskObservation.ps1`（`8b21eb37...`）を正本へ反映済み。
- **後続 A/B 比較用代表値**: プロセス中央値の中央値 **`46.4916 ms`**（`721.73 GFLOP/s`、`220,255 routed slots/s`）。全 60 点統合中央値 `46.45225 ms`、mean `46.376158 ms`、IQR `0.64745 ms`、標本 SD `0.501177 ms`、CV `1.081%`。
- **比較条件の拘束**: `balanced512-fixed`（`seed=1`, `T=1024`, `E=512`, `K=640`, `M=2560`, `10 slots/token`）、同計時境界（入力準備済み〜backend stream sync 復帰）。微小性能差の A/B 判定時は、**同じ監督版・同じ boot のペア**を揃えること（R3-1 は旧監督版、R4-2/R4-3 は修正後監督版で admission-refresh→初回 poll 間隔が異なるため。詳細は [HIP-5C-2B-REPORT.md](../HIP-5C-2B-REPORT.md)）。
- **実モデル全体との区別**: 本ベースラインは独立 PP-A0（単層 MoE down 相当 op）の基準値であり、実モデル全体の PP `tok/s` とは区別する。

## 2. HIP-5C-2C / 2A 候補の進行方針

`HIP-5C-2A`（[pp-optimization-2a/REPORT.md](../../pp-optimization-2a/REPORT.md)）の整理を引き継ぐ：

1. **第一候補（C-4/C-5 統合）**: **FAST MMQ**（既存 `MXFP4` 骨格＋`Q8_1`＋RDNA3.5 `gfx1151` WMMA＋GPU grouping）。負 ID（`-1` sentinel）処理、FAST 固有 LUT / UE4M3 スケール復号、K 境界、`Q8_1` 数値参照と元 F32 参照の二段階検証が必須。
2. **代替候補（C-1）**: **F16 展開＋混合精度 `hipblasGemmEx`**（F32 累積・出力）。
3. **低リスク先行候補（C-2 最小）**: **CPU grouping の `O(E+R)` 化**（ID D2H 転送自体や同期待ちとは区別して評価する）。

## 3. 区間別計測と直接 A/B 先行の選択肢

- **区間別計測を行う場合**: 最小限の instrumentation を **専用 DLL・専用出力** に適用し、clean 基準（`evox2-pp-a0.exe` / h3n `ggml-hip.dll`）とは明確に分離して評価する（`BL-CLK-05` の計器オーバーヘッド混同を防止）。
- **区間別計測の準備が長期化する場合**: 運用者判断により、**限定 FAST MMQ 試作と同形状（`balanced512-fixed`）の直接 A/B 比較を優先する選択肢**を維持する。
- **安全・数値契約の維持**: いずれの経路でも既存の安全契約（commit 上限、空き RAM 床、イベント監査、lease、回復 3 点、内部 census、両 lock 解放）および数値検証契約（FP64 1,546 点一致・全出力有限性、または `Q8_1` 参照＋F32 量子化誤差の分離評価）を緩和しない。

## 4. 旧 HOLD・BACKLOG の引き継ぎ

- R1/R3-2 の旧 HOLD 原本・両 lock の所在は `evidence/hip-5c-2b/r4-pass/evidence/old-holds-after-r4.json` に記録済み。
- R1 で観測された system commit 超過フレームの実測バイト値欠測（停止通知への置換）は BACKLOG へ保全済み（上限・メモリ計画は未変更）。
