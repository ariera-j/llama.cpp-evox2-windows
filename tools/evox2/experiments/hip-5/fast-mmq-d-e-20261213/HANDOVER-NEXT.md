# HIP-5C-2C-D4 次工程引継書（独立レビュー・MTP ON・E-1 累積回帰・次期 TG 高速化）

- **作成日**: `2026-12-14`（`HIP-5C-2C-D4-SAVE`）
- **基準 `main`**: `05e004b7cf0294d23838d5759de3a4d931ae449d`（本保存コミットの親）
- **製品候補ブランチ**: `candidate/hip-5c-2c-e1-product-porting-20261213`（HEAD `119aeaaab1ad07490f0c1d499a34c42d2ef0bbed`, Tree `00559ec70549ddef2bd6e30b839a05f5fc676dee`）
- **現行製品ブランチ**: `codex/vulkan-manifest-cpu-variants-20261124`（`a650d641ee99198543697e1e3913c593059721f7`、不変）
- **現在の判定**: PPL ゲートは **`PASS`**（`+0.1151% <= +0.5%`）、ただし MH-Hard 再現的退行 4 件が残存するため **FAST MMQ 正式採用は `HOLD` 維持**。

---

## 1. 翌日の再開：Neon または Opus による独立レビュー

レビュー完了前に正式採用を確定しない。以下の 9 項目を独立レビュー対象とする：

1. `Q8_1` 活性値量子化の数値精度
2. 量子化・scale・丸め・補正項の正しさ
3. WMMA 積和・累積順序
4. expert grouping と出力対応
5. F1 の参照検証範囲
6. PPL `+0.1151%` と MH-Hard の再現的正誤変化（改善 5 件・退行 4 件）の整合性
7. 追加量子化による想定内の変化か、実装上の問題か
8. 追加品質改善の余地
9. 既定 OFF の実験機能としての採用可否

---

## 2. 後続検証計画（維持）

1. **MTP ON 実測**（Gate 3：受理率・PP/TG・`16 <= T <= 2048` fallback 挙動）
2. **E-1 候補の Windows ビルド・Gate 0 残試験**（Windows PowerShell 5.1 で `Test-Evox2RuntimeDependencies.ps1`, `Test-Evox2VulkanCpuAllVariants.ps1`, `Test-Evox2DependencyInputs.ps1` を再試験後、`-Worktree -SourceCommit 119aeaaab1ad07490f0c1d499a34c42d2ef0bbed -PreflightOnly -Offline` → Release ビルド）
3. **製品累積回帰（Gate 2〜Gate 5）**（移植版 DLL での正式 F1・32k 正式 6 試行 ABBA・`COMMON-001` / `ROCM-002` / Original / Gemma 4 / Vulkan 退行確認）

---

## 3. 次期 TG 高速化の調査項目追加（FAST MMQ 統合完了後）

今回の FAST MMQ 統合完了後、`HIP-4` TG 直接 dot の統合および追加高速化（特に長コンテキスト TG 性能）を優先調査項目として進める。

- **既存実測参考値**（異なる工程・計測条件の参考値であり、直接比較の制約あり）:
  - `HIP-4` 32k: `10.75 → 22.56 tok/s`
  - `HIP-4` 64k: `10.08 → 20.16 tok/s`
  - `D3` 128k（FAST MMQ ON、直接 dot なし）: `8.91 tok/s`
  - `D3` 256k（FAST MMQ ON、直接 dot なし）: `3.95 tok/s`
- **今後の調査計画**:
  1. 統一条件下で `32k / 64k / 128k / 256k` の直接 dot OFF/ON を比較する。
  2. FAST MMQ との併用時の品質・性能・MTP 受理率を確認する。
  3. 長コンテキストでの残存 TG ボトルネックについて、expert 演算と Attention・KV アクセス・GPU 同期等を切り分ける。
  4. **注記**: 256k での直接 dot 高速化率は未計測であり、2 倍になると仮定しない。
