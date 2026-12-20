# TG-HISTORY-AUDIT-1：TG高速化目標・実績・候補の独立調査報告書（2026-12-20）

- **調査日**: `2026-12-20` JST
- **原調査アーカイブ**: `TG-HISTORY-AUDIT-1-20261220.zip`（SHA-256: `3bb7850471a8eb7d15b1eb367e0f496e69b8e541a58af858b59fb12ee7a4f635`）
- **対象リポジトリ基準コミット**: `55fa94f8b979fbf9f1e9c4fa95ef55733f2018e7`
- **関連 TSV 正本**:
  - [TG-TARGETS.tsv](../../tools/evox2/experiments/hip-5/e2c2-save-20261220/tg-history-audit-1/TG-TARGETS.tsv)
  - [TG-BENCHMARK-HISTORY.tsv](../../tools/evox2/experiments/hip-5/e2c2-save-20261220/tg-history-audit-1/TG-BENCHMARK-HISTORY.tsv)
  - [TG-OPTIMIZATION-CANDIDATES.tsv](../../tools/evox2/experiments/hip-5/e2c2-save-20261220/tg-history-audit-1/TG-OPTIMIZATION-CANDIDATES.tsv)
  - [SOURCE-REFERENCES.tsv](../../tools/evox2/experiments/hip-5/e2c2-save-20261220/tg-history-audit-1/SOURCE-REFERENCES.tsv)
- **製品統合方針との境界（2026-12-20 運用者判断）**: 本日の製品統合承認は **PP 高速化（FAST PP MMQ・既定 OFF）に関するものであり、TG 直接 dot の製品統合承認を意味しない**。TG 直接 dot は引き続き **未統合・既定 OFF** を維持する。

---

## 1. エグゼクティブサマリー

1. **過去のTG目標（厳密な数値目標は未設定）**:
   - リポジトリ全体を通じて、**ROCmFP4 FAST PLE16 HIP版に対する厳密な「数値TG目標（固定tok/s）」や「backend横断速度比目標」は正式設定されていない**（`SRC-11`: [B12651-ROCMFP4-HIP-VALIDATION-PLAN-20261128.md](B12651-ROCMFP4-HIP-VALIDATION-PLAN-20261128.md)）。
   - 最も明示的な当面の目標は、2026-12-05引き継ぎの **「同一比較条件で従来のFAST PLE16 Vulkan版と同等以上のPP/TG速度（TG重視）」**（参考値: R5 `b11588` 32k TG `27.18` / `b11561` 64k TG `26.12 tok/s`）である（`SRC-04`）。
   - 2026-12-06のHIP-4完了後には、**「長文TGの実用域（`20–22.5 tok/s`）への回復を達成」** としつつ、旧IQ3 ROCm（32k `24.88 tok/s`）およびFAST Vulkan R5（32k `27.18` / 64k `26.12 tok/s`）との差を改善余地として保持している（`SRC-05`, `SRC-06`）。
   - 一方、PPには段階的暫定目標（32k `350 / 422 / 495 tok/s`）が明示されており（`SRC-07`）、旧IQ3 PLE16 / Gemma 4 31Bには `b12709` 基準比 **-5%超低下で停止** という非退行ゲートがある（`SRC-11`, `SRC-12`）。
2. **HIP-4 TG direct dot の現状**:
   - `GGML_HIP_FAST_TG_DIRECT_DOT=1`（**既定 OFF、製品未統合**）。固定形状 `K=640, M=2560, E=512, slots=10, T=1`・`wave32`・物理GPU 1台・`unified_memory` 無効の条件でのみ適用される（`SRC-08`）。
   - 単体12独立プロセス反復計測で **`fixed 7.5138x`（`0.924200 -> 0.123000 ms/op`）、`rotate 6.1967x`（`0.951200 -> 0.153500 ms/op`）**（`SRC-10`）。
   - 実モデル `MTP OFF` では **32k TG `10.75 -> 22.56 tok/s`（`2.099x`、`PASS`）**、**64k TG `10.08 -> 20.16 tok/s`（`2.000x`、`64k-off` PASS / `64k-on` HOLD: Defender更新外乱可能性）**（`SRC-05`, `SRC-09`）。
   - **未検証6項目が残存**: ①全48層個別適用証明（`std::call_once` 1件のみ）、②長文品質・MH回帰、③128k/256k性能・メモリ、④既存量子化・PP非干渉、⑤OFF等価性・HIP-2/3累積回帰、⑥製品統合・既定値判断（`SRC-01`, `SRC-06`）。
3. **長コンテキストTG（128k / 256k）の重要なギャップ**:
   - HIP-5 D3（`direct dot` **未統合**・`MTP OFF`）では、ROCmFP4 FAST PLE16 のTGは **64k `10.04` / 128k `8.91-9.16` / 256k `3.95 tok/s`** まで急落している（`SRC-19`）。
   - `HIP-4 TG direct dot` は **256kでの倍率が未計測であり、2倍とは仮定できない**（`SRC-02` L45）。したがって、32k/64kだけでなく **128k/256kでの実測** と、QSA長文TGボトルネック対策（`COMMON-005` / `FA-T` `#30370`→`#32741`）の評価が不可欠である。
4. **HIP-5 PP MMQ との共存見通し**:
   - `HIP-4 TG direct dot` は **`T=1`（単一token decode）限定**、`HIP-5 FAST PP MMQ` は大batch prefill向けであり、**対象バッチ幅が分離**されている。ただし、**両者を同一バイナリで同時有効化した実測はまだ存在せず未確認**。

---

## 2. 過去のTG高速化目標と実績（区別ルール）

- **明示的な判定基準**: `b12709` 既存モデル回帰ゲート（`-5%` 超で停止）。
- **明示的な定性目標**: 「FAST PLE16 Vulkan版と同等以上」（2026-12-05、MTP OFF）。
- **参考値**: R5 Vulkan（32k `27.18`, 64k `26.12`）、旧IQ3 ROCm（32k `24.88`）、r6統合Vulkan 256k MTP ON（`25.08`）。
- **未設定**: ROCmFP4 FAST の backend 横断比率目標、コンテキスト長別（128k/256k）の数値TG目標、MTP ON時の数値TG目標、FAST Originalの目標。
- **実測値・目標値・推定値・HOLD計測値の区別**: 異なるモデル・バックエンド・ビルド・生成長・MTP有無の計測値を同条件として比較しない。全35レコードの履歴と比較可否は [TG-BENCHMARK-HISTORY.tsv](../../tools/evox2/experiments/hip-5/e2c2-save-20261220/tg-history-audit-1/TG-BENCHMARK-HISTORY.tsv) を参照。

---

## 3. 直接dot統合後の高速化候補・優先順位・依存関係

全16候補の根拠・期待効果・検証状況・参照元は [TG-OPTIMIZATION-CANDIDATES.tsv](../../tools/evox2/experiments/hip-5/e2c2-save-20261220/tg-history-audit-1/TG-OPTIMIZATION-CANDIDATES.tsv) および [tg-history-audit-1/REPORT.md](../../tools/evox2/experiments/hip-5/e2c2-save-20261220/tg-history-audit-1/REPORT.md) を参照。

1. **まず TG direct dot 統合後の実測ボトルネックを確定する**:
   - 32k / 64k / 128k / 256k（`MTP OFF`, `FAST PP MMQ` 統合環境）で再計測し、目標達成度（参考: 32k/64k `>= 25 tok/s`・128k `>= 18 tok/s`・256k `>= 12 tok/s` 程度）を確認する。
2. **目標未達時の候補選定（ボトルネックの再計測結果に基づく）**:
   - **Attention/KV 側（128k/256k 長文 TG 未達時）**: `OPT-02` **`COMMON-005` compact-KV gather (`FA-G`)** の b12651/FAST 適合性調査・PoC → 次いで `OPT-07` **`FA-T` / `FA-R`**（`#30370`→`#32741`）との同一条件比較（FA 周辺は TDR 既往のため限定テスト必須）。
   - **MoE 側（32k/64k 短文 TG 未達時）**: `OPT-08` **FAST direct dot 改善**（全 48 層適用率・`rotate` L2/MALL 局所性・gate/up 内訳・`OPT-16` device-side ID 処理 / D2H・H2D 残余確認）→ 必要に応じて `OPT-09` **`MMVQ-T`**（RDNA3.5 専用 `nwarps`/`rows_per_block`）。
   - **MTP ON フェーズ**: `OPT-03/04` **`MTP-DENSE-001` / `MTP-NOOP-001`** の重複監査、`OPT-10` **`FEW` / `MMVQ-B`**（`#32224`/`#28613`）の再評価。
   - **その他**: `OPT-11` HIP Graph capture 適用、`OPT-12` `FA-F` (`#32731`)、`OPT-15` `ROCm_Host compute buffer` 警告 / `graph reallocs` 解消調査。

---

## 4. 未確認事項・制約

- `HIP-4 TG direct dot` + `HIP-5 PP MMQ` 同時有効化時の実測 PP/TG・数値精度・品質・安全性は未確認。
- `HIP-4 TG direct dot` の 128k/256k 実測値、全 48 層個別適用証明、長文 MH 品質は未確認。
- `ROCmFP4 FAST Original`（非 PLE16）に対する目標・計測履歴は未確認。
- 本調査は読み取り専用調査であり、新規実装・ビルド・GPU 計測は実施していない。
