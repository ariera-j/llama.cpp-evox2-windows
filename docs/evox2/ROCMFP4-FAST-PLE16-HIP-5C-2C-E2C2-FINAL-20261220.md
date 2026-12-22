# HIP-5C-2C-E2C-2 有人計測・品質評価・安全性監査・製品統合方針 確定記録（2026-12-20）

- **記録日**: `2026-12-20` JST
- **候補作業ツリー**: `C:\llama-build\automation\w74`
- **期待・実測コミット / Tree**: `4a71c0f10c0c5eb44caac1bdd2b9c876bd7eee32` / tree `a033b39be1ea250c71ea20f6088928d6435887d5`（計測終了後 clean 照合済み）
- **実機計測ディレクトリ**: `C:\llama-build\automation\e2c2-20261220\runs`
- **保存成果物・集計データ**: [e2c2-save-20261220](../../tools/evox2/experiments/hip-5/e2c2-save-20261220/README.md)

---

## 1. エグゼクティブサマリー

1. **有人計測（17/17 完走・事前 HOLD 4 件保持）**:
   - 実行可能 17 ケース（B03 OFF/ON、B04 OFF/ON、B05 OFF/ON、B07 4 入力×OFF/ON、B08 Gemma ROCm / Gemma Vulkan / FAST Vulkan）をすべて完走（全件 CLI 終了コード `0`、残留子プロセス `0`、GPU 回復許容内 `17/17`、RAM 回復許容内 `16/17`）。
   - 事前 HOLD 4 ケース（`b03-product-anchor`, `b06-off`, `b06-on`, `b08-original`）は未実施のまま保持。`b07-1113b-off-001` は事前点検 HOLD で推論未実施、再実行 `002` を採用。
2. **独立再計算と品質評価**:
   - 実機原本から独立に再計算した PP/TG・MTP 受理率・FAST PP MMQ ログ回数・B07 設問単位採点（`score-quality.py`）は ChatGPT 側集計と **全項目完全一致**。
   - 全 7 ペアで PP 改善（B03 `+91.38%`, B04 `+75.59%`, B05 `+30.60%`, B07 平均 `1.779×`）、TG 低下は最大約 `0.42%`。ペア内の CLI 引数は完全一致し、環境変数差は `GGML_HIP_FAST_PP_MMQ=0/1` のみ。
   - B07 採点は OFF `49/56` → ON `47/56` で、全 56 問の正誤パターンは D3 各側 3 回と完全一致（新規誤答化・OFF 変化なし）。代表入力選択のため、一般品質低下率としては扱わない。
   - B04/B05 は 4 ケースとも 512 トークン生成上限到達で文末未完結（B05 OFF のみ SO-score 数式明示）。要約の完全な品質非劣化は未証明。
3. **監視・監査ツール修正と残件**:
   - `R1D-R1` の `Invoke-Attended.ps1`（SHA-256 `f4082d7e...`）および `Read-PpEventDelta.ps1`（`afe2b126...`）を実運用反映済み（非 GPU 回帰 `34/34` PASS、既知 WER 39 件 XML 識別子 `39/39` 一致、ただし `Report.wer` 本体再読取り未実施制約を保持）。
   - 監視終了競合（`monitor_ended`）は `R1D-R1` 反映後も `1114a-off-001`（CLI OS 終了は STOP 判断の約 21.4ms 前）および `1025a-off-001`（約 18.3ms 後）で再発しており、**未解消**として保持。
4. **運用者による製品統合承認（2026-12-20）**:
   - FAST PP MMQ パッチの **製品統合を承認**。ただし **既定値 OFF 維持・TG direct dot OFF 維持・既知品質退行/HOLD/未検証ゲート保持・今回の保存工程では製品ソース統合未実施・常用版無変更・今後 upstream 入替と移植後に常用版入替検討**。

---

## 2. 17 ケース計測結果と独立再計算照合

詳細は [e2c2-runs-summary.tsv](../../tools/evox2/experiments/hip-5/e2c2-save-20261220/e2c2-runs-summary.tsv) および [e2c2-runs-summary.json](../../tools/evox2/experiments/hip-5/e2c2-save-20261220/e2c2-runs-summary.json) を参照。

| 比較 | 入力 / 構成 | OFF PP / TG (tok/s) | ON PP / TG (tok/s) | PP 比 / TG 差 | 備考 |
|---|---|---:|---:|---|---|
| **B03** | 32k (`29,557` tok, n=256) | `268.75 / 11.17` | `514.34 / 11.14` | `1.914× / -0.27%` | 49/49 layers |
| **B04** | 64k (`61,789` tok, n=512, MTP OFF) | `238.26 / 10.44` | `418.35 / 10.43` | `1.756× / -0.10%` | 512上限未完結 |
| **B05** | 64k (`61,789` tok, n=512, QSA4 MTP) | `125.03 / 11.57` | `163.29 / 11.60` | `1.306× / +0.26%` | MTP 受理 `303/413 (73.37%)` → `304/413 (73.61%)` |
| **B07-1110A** | 128k (`109,889` tok, n=512) | `166.83 / 9.54` | `296.88 / 9.52` | `1.779× / -0.21%` | 13/14 → 12/14 |
| **B07-1113B** | 128k (`109,854` tok, n=512) | `166.46 / 9.54` (`002`) | `296.83 / 9.50` | `1.783× / -0.42%` | `001` 事前HOLD、11/14 → 12/14 |
| **B07-1114A** | 128k (`109,947` tok, n=512) | `166.54 / 9.52` | `296.42 / 9.53` | `1.780× / +0.11%` | 11/14 → 9/14 |
| **B07-1025A** | 128k (`111,166` tok, n=512) | `166.60 / 9.52` | `295.36 / 9.50` | `1.773× / -0.21%` | 14/14 → 14/14 |
| **B08** | Gemma ROCm (短文) | `105.50 / 11.57` | — | — | `61/61` layers GPU |
| **B08** | Gemma Vulkan (短文) | `75.53 / 12.05` | — | — | `61/61` layers GPU |
| **B08** | FAST Vulkan (短文) | `26.28 / 25.64` | — | — | `49/49` layers GPU |

- **B07 平均 PP**: `166.61 → 296.37 tok/s`（約 `1.779×`）。
- **FAST PP MMQ ログ（B05）**: ON 側 `dispatch:eligible=2989`、小T fallback `fallback:tokens=11850`、shape fallback `fallback:shape=122`；OFF 側 `fallback:disabled=15012`。
- **B08 短文の位置付け**: 機能・層配置確認のみであり、長文性能の非劣化証明には使用しない。

---

## 3. 品質評価

### 3.1 B07（MH-Hard / MH-128K 検索品質）

`score-quality.py` および固定正答キー（`B07-KEYS/`）による再採点結果（詳細は [b07-question-comparison.tsv](../../tools/evox2/experiments/hip-5/e2c2-save-20261220/b07-question-comparison.tsv)）：

| 入力 | OFF | ON | ON で悪化 | ON で改善 | D3 各側 3 回比較 |
|---|---:|---:|---|---|---|
| `1110A` | `13/14` | `12/14` | `Q06` | — | 完全一致 |
| `1113B` | `11/14` | `12/14` | `Q08` | `Q05`, `Q06` | 完全一致 |
| `1114A` | `11/14` | `9/14` | `Q04`, `Q06` | — | 完全一致 |
| `1025A` | `14/14` | `14/14` | — | — | 完全一致 |
| **合計** | **`49/56`** | **`47/56`** | **4 問** | **2 問** | **56/56 一致** |

- 既知退行（4 問）は保持し、D3 の歴史的な HOLD を上書きしない。改訂計画に従い、既知退行の存在だけで今回の既定 OFF 限定採用を自動 HOLD としない。
- 代表入力は意図的に選択されているため、`49/56 → 47/56` を一般的な品質低下率として扱わない。

### 3.2 B04 / B05（日本語論文要約）

- 原入力 SHA-256（`2c06456c13b9b2b60292742bbff116d234805bfe88ce5765a83721c3ce2d4751`）の一致と入力切詰めなしを確認。
- 4 出力とも主要な問題・手法分類・評価表現辞書・PMI・周辺文脈・評価文書分類について概ね適切に記述。重大な事実誤認や全体的破綻は確認されなかったが、一部に強めの一般化や情報欠落がある。
- B05 OFF のみ PMI を使った SO-score 数式を明示。4 ケースとも 512 トークン生成上限に到達し文末未完結。要約の完全な品質非劣化は未証明（生成上限拡張検証を BACKLOG へ追加）。

---

## 4. 安全性と HOLD の記録

- **全体集計**: 計測完了 `17/17`、CLI 終了コード 0 `17/17`、残留子プロセスなし `17/17`、GPU 回復許容内 `17/17`、RAM 回復許容内 `16/17`、自動 `OPERATOR_REVIEW_REQUIRED` `12`、自動 `HOLD` `5`（＋事前点検 HOLD `1113b-off-001` 1 件）。
- **リソース極値**: 最小空き物理 RAM 約 `22.36 GiB`（`22.3647 GiB`, `b05-on-001`）、最小コミット余裕 約 `22.39 GiB`（`22.3854 GiB`, `b05-on-001`）、ADLX 観測最高 GPU 温度 `72 °C`（`b07-1025a-off-001`）。
- **HOLD 内訳と区分**: [hold-and-operator-decisions.tsv](../../tools/evox2/experiments/hip-5/e2c2-save-20261220/hold-and-operator-decisions.tsv) に、元判定・運用者判断・計測値採用・品質評価利用・安全性 PASS を分離記録（運用者による計測値採用を理由に元 HOLD や `AboveTolerance` を `PASS` に変更しない）。
- **最終 run 観測カーソル（`e2c2-b08-fast-vulkan-001` 終了時点）**: System `78669`、Application `53461`、Boot FILETIME `134422094525000000`、LUID `d7d0`（次回実機開始時に現在値と同一と仮定せず再取得すること）。

---

## 5. 監視・監査ツール修正と所有者側照合

- **修正履歴・回帰**: [R1D-R1 報告書](../../tools/evox2/experiments/hip-5/e2c2-save-20261220/monitor-audit/REPORT.md) および [stop-latency-summary.md](../../tools/evox2/experiments/hip-5/e2c2-save-20261220/monitor-audit/stop-latency-summary.md) を参照。
  - `Invoke-Attended.ps1`（SHA-256 `f4082d7ed8c4ec563353a4fdf86fa42362309520dbe12a273e374315406a45e1`）および `Read-PpEventDelta.ps1`（SHA-256 `afe2b1268b0c29cfe943ef7e0e8f34920a0ed0dacf7b9f76bc3fb88907ab472d`）を実運用反映。
  - 非 GPU 回帰 `34/34` PASS、既知 WER 39 件の XML 識別子一致 `39/39`（`Report.wer` 本体再読取り未実施制約を保持）。
  - 監視終了競合は `1114a-off-001`（CLI OS 終了が STOP 判断の約 21.4ms 前）および `1025a-off-001`（約 18.3ms 後）で再発したため **未解消**。
- **計測終了後の所有者側照合**:
  - `C:\llama-build\automation\w74`: HEAD `4a71c0f10c0c5eb44caac1bdd2b9c876bd7eee32` / tree `a033b39be1ea250c71ea20f6088928d6435887d5` / 作業ツリー clean。
  - `Invoke-Attended.ps1 -Mode Check` により、`b03-off`（ROCm0 `runtime_hashes_ok=274`）および `b08-gemma-vulkan`（Vulkan0 `runtime_hashes_ok=19`）で固定 DLL・外部依存（`23`）・監視/配置ツール（`132`）の SHA-256 全一致を確認。

---

## 6. 運用者による製品統合方針（2026-12-20）

- **FAST PP MMQ パッチ**: 製品統合を **承認**。
- **付帯条件（厳守）**:
  - 既定値 OFF を維持する（`GGML_HIP_FAST_PP_MMQ=0`）。
  - TG direct dot は OFF 維持（`GGML_HIP_FAST_TG_DIRECT_DOT=0`、今回の承認は PP 高速化のみであり TG direct dot の承認を意味しない）。
  - 既知品質退行・安全性 HOLD・未検証ゲート（B03 product anchor、B06 PPL OFF/ON 等）は保持し、今回の承認を未実施試験の PASS に置き換えない。
  - 今回の保存工程では製品ソースへの統合作業を行わず、現在の常用版も変更しない。
  - 今後 upstream を入れ替え、必要なパッチを移植してから常用版入れ替えを検討する。
- **Unsloth Original モデル**: upstream PLE16 未対応状態での参考比較用であり、常用モデルではないため今後の検証優先度を下げる。危険な既存メモリ配置条件（`--load-mode none`）の再試行は行わない。

---

## 7. 追補（2026-12-21 UMA64 有人計測との比較）

- 2026-12-21 に UMA64GB 環境で実施した B08 Original（mmap）および B04/B05（64k `load_mode=none`）のローカル有人計測結果、E2C2 UMA96 との比較、および残留 PowerShell 異常メモリ消費事例（`M-19` 追加）は [HIP-5C UMA64GB 比較記録](ROCMFP4-FAST-PLE16-HIP-5C-2C-UMA64-COMPARISON-20261222.md) を参照（本書の 2026-12-20 確定数値および判定は不変）。
