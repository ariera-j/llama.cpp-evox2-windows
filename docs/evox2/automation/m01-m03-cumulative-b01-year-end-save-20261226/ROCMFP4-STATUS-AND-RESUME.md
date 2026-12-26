# ROCmFP4 高速化の現在地と再開条件（2026-12-26 正式記録整理）

本書は、監視・計測環境の整備（A4 Phase 1-B・イベント監査効率化・必要な B01 検証）後に ROCmFP4 高速化開発へ戻るための短い再開用文書である。数値・採否はすべて GitHub `main` 上の正式記録に基づき、確認できない事項は「未確認」と記載する。

> **参照正本**: [STATUS.md](../../STATUS.md) · [E2C2 確定記録](../../ROCMFP4-FAST-PLE16-HIP-5C-2C-E2C2-FINAL-20261220.md) · [UMA64 比較記録](../../ROCMFP4-FAST-PLE16-HIP-5C-2C-UMA64-COMPARISON-20261222.md) · [TG-HISTORY-AUDIT-1](../../TG-HISTORY-AUDIT-1-20261220.md) · [PP 高速化入口](../../ROCMFP4-FAST-PLE16-HIP-PP-OPTIMIZATION-20261210.md)

---

## 1. 正式な現在地（4 軸分離）

| 対象 | ブランチ / Commit | 状態 |
|---|---|---|
| **固定製品ブランチ（未公開）** | `codex/vulkan-manifest-cpu-variants-20261124` (`a650d641ee99198543697e1e3913c593059721f7`) | `COMMON-001` / `ROCmFP4 Vulkan` / `ROCM-002` 採用済み（11/28 回帰 4/4 PASS）。**HIP FP4 は未統合** |
| **FAST PP MMQ 移植候補（未採用）** | `candidate/hip-5c-2c-e1-product-porting-20261213` (`w74`: `4a71c0f10c0c5eb44caac1bdd2b9c876bd7eee32`, Tree `a033b39be1ea250c71ea20f6088928d6435887d5`) | **E2C2 有人計測 17/17 完走・2026-12-20 製品統合承認（既定 OFF・TG direct dot OFF 維持）**。製品ソースへの統合は未実施 |
| **TG direct dot（HIP-4）** | `GGML_HIP_FAST_TG_DIRECT_DOT=1`（実験ブランチ、**未統合・既定 OFF**） | 32k/64k（`MTP OFF`）で `2.099× / 2.000×` 観測。**製品未統合・PP MMQ との共存実測なし** |
| **実機常用版** | — | 文書上は無変更。現在の実機配置・稼働状態は**未確認** |

---

## 2. 承認済み事項と制約

- **FAST PP MMQ（2026-12-20 運用者承認）**:
  - 製品統合を承認。ただし **`GGML_HIP_FAST_PP_MMQ=0`（既定 OFF）維持**。
  - **TG direct dot は未承認・既定 OFF 維持**（PP 高速化の承認は TG direct dot の承認を意味しない）。
  - 既知の品質退行（B07 `49/56 → 47/56`、MH-Hard 再現的退行 4 問）・HOLD・未検証ゲート（B03 product anchor, B06 PPL OFF/ON 等）を保持。
- **Unsloth Original モデル**:
  - `UMA96GB / --load-mode none` での無人再計測禁止（`B1-2E-E` で空き RAM `4.36 MiB`）。
  - `UMA64` でも最小空き RAM `7.79 GiB < 16 GiB` のため今後の検証優先度を下げる。

---

## 3. 主要な実測ベースライン（E2C2 確定記録・`UMA96GB`）

| 比較 | 構成 | OFF PP / TG (tok/s) | ON PP / TG (tok/s) | PP 比 / TG 差 |
|---|---|---:|---:|---|
| B03 | 32k (`29,557` tok, n=256) | `268.75 / 11.17` | `514.34 / 11.14` | `1.914× / -0.27%` |
| B04 | 64k (`61,789` tok, n=512, MTP OFF) | `238.26 / 10.44` | `418.35 / 10.43` | `1.756× / -0.10%` |
| B05 | 64k (`61,789` tok, n=512, QSA4 MTP) | `125.03 / 11.57` | `163.29 / 11.60` | `1.306× / +0.26%` |
| B07 平均 | 128k (4 入力平均, MTP OFF) | `166.61 / 9.53` (参考: 個別 9.52–9.54) | `296.37 / 9.51` (参考: 個別 9.50–9.53) | 約 `1.779×` |

- **HIP-4 TG direct dot（`MTP OFF`, PP MMQ 未統合）**: 32k TG `10.75 → 22.56 tok/s`（`2.099×`, PASS）、64k TG `10.08 → 20.16 tok/s`（`2.000×`, `64k-on` HOLD）。
- **128k/256k TG（HIP-5 D3, direct dot 未統合, `MTP OFF`）**: 64k `10.04` / 128k `8.91–9.16` / 256k `3.95 tok/s`（256k の direct dot 倍率は**未計測**）。
- **UMA64（2026-12-21）**: B04/B05 の MMQ 効果は維持したが、Shared GPU Memory 使用と `Balanced-like` 電力分類を伴う絶対性能低下が発生（原因調査は将来課題）。

---

## 4. 速度目標（正式記録における区別）

- **PP 32k 暫定目標**: 第 1 目安 `350 tok/s` / 第 2 目安 Vulkan R5 相当 `422 tok/s` / 参考上限候補 旧 IQ3 ROCm 相当 `495 tok/s`（E2C2 B03 ON で `514.34 tok/s` 到達）。
- **TG 数値目標**: リポジトリ全体で **固定数値の正式目標は未設定**。定性目標は「同一比較条件で従来の FAST PLE16 Vulkan 版と同等以上」（参考値: Vulkan R5 32k `27.18` / 64k `26.12 tok/s`、旧 IQ3 ROCm 32k `24.88 tok/s`）。
- **非退行ゲート**: `b12709` 基準モデル（旧 IQ3 PLE16 / Gemma 4 31B）比 `-5%` 超低下で停止。

---

## 5. 未完了事項と次の実験候補

1. **MMQ と TG direct dot の共存検証（最優先）**:
   - 同一バイナリで `GGML_HIP_FAST_PP_MMQ=1` と `GGML_HIP_FAST_TG_DIRECT_DOT=1` を同時有効化した実測は**未確認**。
   - 32k / 64k / 128k / 256k（`MTP OFF`）で PP・TG・品質・安全性を計測する。
2. **TG direct dot の未検証 6 項目**:
   - ①全 48 層個別適用証明、②長文品質・MH 回帰、③128k/256k 性能・メモリ、④既存量子化・PP 非干渉、⑤OFF 等価性・HIP-2/3 累積回帰、⑥製品統合・既定値判断。
3. **TG 目標未達時の追加高速化候補**（再計測ボトルネックに基づく選定）:
   - 長文（128k/256k）Attention/KV 側: `COMMON-005` compact-KV gather (`FA-G`)、`FA-T` / `FA-R`（TDR 既往のため限定テスト必須）。
   - 短文（32k/64k）MoE 側: FAST direct dot 改善（全 48 層適用・`rotate` 局所性・device-side ID 処理）、`MMVQ-T`。
4. **MTP ON/OFF への影響確認・PP 低下調査**:
   - QSA4 MTP ON 時の PP 低下原因（同一ビルドでの OFF/Dense/QSA・ROCm/Vulkan・draft 量子化・区間計時）。
5. **品質・長文条件の回帰検証および製品版統合**:
   - 日本語要約の生成上限拡張（512 超）、B06 PPL、製品比較アンカー、既定値判断と製品ブランチ統合。

---

## 6. 再開条件（未確認事項の扱い）

- 監視・計測環境の全バックログ解消は高速化開発再開の必須条件にしない。
- ただし、実機 GPU 計測再開前には長期停止後再点検・必要なイベント確認・承認済み計測ケースの個別承認を省略しない。
- 今回の年末保存工程では、新規性能計測・ソース調査・ビルドは実施していない。
