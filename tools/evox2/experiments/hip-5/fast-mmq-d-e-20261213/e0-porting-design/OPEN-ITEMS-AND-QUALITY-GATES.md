# OPEN-ITEMS-AND-QUALITY-GATES: 未確定事項・品質結果待ち事項・独立 BACKLOG

- **工程**: `HIP-5C-2C-E-0`（2026-12-13）
- **位置づけ**: 現行製品への移植着手・採用確定の前に解消が必要な **品質結果待ち事項**、**未完了検証項目**、**設計上の未確定判断**、および **独立 BACKLOG 移管事項** を明確に分離して記録する。

---

## 1. 品質結果待ち事項（現在 EVO-X2 で進行中）

| 項目 | 現在の状態 | 結果による分岐 |
|---|---|---|
| **Qwen4 Vulkan ＋ Qwen3.8 ROCm FAST MMQ OFF/ON 合同品質計測（50 run）** | EVO-X2 にて実行中（`origin/main` `7c78766d`: `qwen4-qwen38-mh128k-mhh-fmmq-20261213.psd1` 系、MH-128k・MH-Hard 対象） | **合格（OFF 比で有意な品質劣化なし）**: 移植実装（Astra 引継）および累積回帰 Gate 0〜5 へ進む（ただし既定値は OFF 維持）。<br>**劣化・異常出力あり**: `Q8_1` 量子化誤差または長文固有の数値差の原因調査を先行し、現行製品移植を保留する。 |

> **制約**: 本計測の完了・独立確認前に、FAST MMQ の製品採用または既定 ON 変更を確定してはならない。

---

## 2. 未完了の技術検証項目（製品採用前の必須ゲート）

| # | 未完了項目 | 現状の根拠 | 解消予定ゲート |
|---|---|---|---|
| 1 | **PPL 検証（OFF vs ON）** | 未実施（`D-2F` は単体 op の F1 数値検証であり、実モデル全層累積の PPL ではない） | `CUMULATIVE-REGRESSION-PLAN.md` **Gate 3 (G3-4)** |
| 2 | **MTP ON 実測（OFF vs ON）** | 未実施（`C-4-R7`, `D1-R2` はすべて `MTP OFF`）。`rocmfp4-fast-mmq.cu` は `16 <= T <= 2048` のため `T=2..3` 検証ステップは fallback する設計だが、実機での MTP 受理率・PP/TG 挙動は未確認 | **Gate 3 (G3-2)** |
| 3 | **32k PP/TG 正式 6 試行再現性（D1 未完了分）** | D1-R2 は OFF 1 回（`268.73`）・ON 2 回（`507.77 / 507.82`）まで PASS、試行 4 が `transfer-heartbeat.json` `Permission denied` で停止し 5・6 未実施。また OFF/ON で生成長（`614` vs `567`）が異なり TG 厳密比較が未成立 | **Gate 3 (G3-1)**（移植版バイナリで同生成長 ABBA 6 試行を実施） |
| 4 | **長コンテキスト（64k / 128k / 256k）での FAST MMQ ON 動作・メモリ** | `C-4-R7` / `D1-R2` は `32k` のみ（`64k` 以上の FAST MMQ ON は進行中の品質計測または移植後ゲートで初確認） | **Gate 3 (G3-5)** |
| 5 | **製品累積回帰（Vulkan / ROCm / CPU / Original / PLE16 / Gemma 4 / ROCM-002）** | 現行製品基準 `a650d641` 上での統合ビルドおよび全モデル横断回帰は未実施 | **Gate 1, Gate 4** |

---

## 3. 設計・運用上の未確定判断事項（運用者判断待ち）

| # | 判断事項 | 選択肢と推奨 | 影響箇所 |
|---|---|---|---|
| 1 | **製品ブランチにおける `GGML_HIP_ROCMFP4_TEST` の扱い** | **案 A（推奨：純粋製品版）**: 実験ハーネス（`hip2a/*`, `hip3a/*`）と `#ifdef GGML_HIP_ROCMFP4_TEST` を除外し、`CMakeLists.txt` blob `b34b2a4239ec9978c004e62b021c9c221c034336` を監査登録。<br>**案 B（ハーネス併載版）**: `c161aacf5` のまま `9a308d9276d1661d61402dd3afeef936f690a416` を登録（既定 OFF）。 | `ggml-cuda.cu`, `getrows.cu`, `getrows.cuh`, `ggml-hip/CMakeLists.txt`, `Evox2.DependencyCache.psm1` |
| 2 | **FAST MMQ 既定値（初期採用時）** | 品質合格後も初回製品統合では **`GGML_HIP_FAST_PP_MMQ` 既定 OFF（明示的 opt-in）** を維持することを推奨。既定 ON への昇格は全累積回帰（PPL・MTP ON・64k/128k・既存モデル退行確認）完了後の別判断とする。 | `rocmfp4-fast-mmq.cu`（変更不要） |
| 3 | **`fast_mmq_quantize_q8_1` 内の `__trap()` 設計の扱い** | 現行実装（`8f0a1a823`）は不正ルーティング ID または NaN/Inf 活性値で `__trap()` を呼ぶ。通常推論では到達しないが、既知の `FLASH_ATTN_EXT` 事例と同様に GPU 例外を誘発し得るため、初回移植では検証済み `8f0a1a823` 実装をそのまま維持するか、異常値毒化のみ（`__trap()` 除去）へ緩和するかを確認。**推奨**: 検証済み F1 実装（`8f0a1a823`）を無改変で維持し、異常入力テスト禁止規則を継続。 | `ggml/src/ggml-cuda/rocmfp4-fast-mmq.cu` |
| 4 | **D1 / D2 終了記録の GitHub `main` 保存タイミング** | D1・D2 終了記録は現在 `/srv/evox2-handover/` に保全済みで GitHub `main` 未反映。後続チェックポイント保存時に本 `HIP-5C-2C-E-0` 成果物と合わせて `main` へ保存する方針を確認。 | `docs/evox2/`・`tools/evox2/experiments/hip-5/` |
| 5 | **既存 `main` と製品ブランチ間の `Evox2.DependencyCache.psm1` 同期** | `origin/main` の `Evox2.DependencyCache.psm1` は現在 `aa9d2956...`（HIP-3）まで登録済みで、`c161aacf5`（`9a308d92...`）および案 A（`b34b2a42...`）は未登録。`AGENT-RULES.md` の「共通ビルドツールは GitHub `main` を正本とする」方針に従い、製品移植確定時に `main` 側にも同一の `Evox2.DependencyCache.psm1` / `Test-Evox2DependencyInputs.ps1` を反映する手順を確認。 | `tools/evox2/build/Evox2.DependencyCache.psm1`, `Test-Evox2DependencyInputs.ps1` |

---

## 4. 独立 BACKLOG 移管事項（今回の製品移植スコープ外）

1. **HIP-4 TG 直接 dot（`GGML_HIP_FAST_TG_DIRECT_DOT=1`）**: 未検証 6 項目（全 48 層適用証明、長文品質/MH、128k/256k、既存量子化/PP 非干渉、OFF 等価性/累積回帰、既定値判断）が残存。FAST MMQ と同時有効化した場合の相乗・干渉も未検証。
2. **上流 `b13171` 以降への再ベース**: `B13171-QWEN38-PP-TG-COMPARISON-20261213.md` の参考計測を踏まえ、今回の `b12651` 製品移植完了後に独立プロジェクトとして検討（Gemma 4 PP・MTP ON・r6 `COMMON-005`/`VULKAN-002` の再評価含む）。
3. **FAST MMQ カーネル追加最適化**: `VGPR=256`、`VGPR spill=3` の削減、タイル調整、`T < 16`（特に MTP ON 時の小バッチ）対応、F16 代替案の評価。
4. **`amdhip64_7.dll + 0x472fd0` クラッシュと 4 環境変数（`TEMP`, `TMP`, `LOCALAPPDATA`, `USERPROFILE`）の個別必須性調査**（D-2 終了記録より移管）。
5. **D1 監視ファイル競合（`transfer-heartbeat.json` `Permission denied`）および無人遠隔監督の改善**（D1 `MONITORING-BACKLOG.md` より移管）。
6. **標準計測経路の 4 GiB 物理 RAM 安全床自動強制停止（`BL-MEM-01` / `BL-MEM-02` `OPEN`）**: 旧 IQ3 `UnslothOriginal` `UMA96GB / --load-mode none` 無人再計測禁止を維持。
