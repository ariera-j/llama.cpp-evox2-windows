# HIP-5C-2C-D5A: FAST MMQ 数値精度・実装品質 独立レビュー総合報告

- **作成日**: 2026-12-15
- **実施形態**: 静的コードレビューおよびローカル CPU オフライン数値検証のみ（EVO-X2 SSH・GPU起動・Windowsビルド・ソース変更・GitHub push 各 0 件）
- **担当・引継ぎ経緯**:
  - **先行**: Claude Opus 5.5 (Medium)（19:19–19:33 JST、5時間利用制限到達により中断）
  - **後続**: Gemini 4 Neon (Medium)（19:34 JST 引継ぎ、CP0 再確認〜CP6 完了）
  - 詳細は §7「エージェント交代経緯および再確認範囲」を参照。
- **正式採用ステータス**: **HOLD 維持**（C-1 事前固定基準「MH 再現的退行 0 件」を書き換えず、PPL PASS を理由とした自動解除を行わない）

---

## 1. 固定基準と参照ソース照合結果

| 対象 | コミット SHA | Tree SHA | 確認結果 |
|---|---|---|---|
| `origin/main`（最新照合 19:22 JST） | `c45b12794df858952f1a9aa2427ce265782b76b1` | `07c4a4d2f69b1df88626d279411f56d4b0e9843b` | 前回保存済み `main` と完全一致（運用者追加変更なし） |
| 実験版 `experiment/hip-5c-2c-c3-fast-mmq-20261212` | `c161aacf586d6c122795d955f48e7211e15bff12` | `971522d7522d5081dec6ebbcffef4599229b95a6` | 公開リポジトリから read-only 取得し Tree 一致確認 |
| 製品移植候補 `candidate/hip-5c-2c-e1-product-porting-20261213` | `119aeaaab1ad07490f0c1d499a34c42d2ef0bbed` | `00559ec70549ddef2bd6e30b839a05f5fc676dee` | Tree 一致確認。`rocmfp4-fast-mmq.cu/.cuh` は実験版と完全同一 blob |
| 現行製品 `codex/vulkan-manifest-cpu-variants-20261124` | `a650d641ee99198543697e1e3913c593059721f7` | `f4128aceb1c21881f8cb2ad1db07de11fad789c1` | 不変確認 |

- 実験版 (`c161aac`) と製品候補 (`119aeaa`) の `ggml/` 差分は、`GGML_HIP_ROCMFP4_TEST` ハーネス関連 50 行削除のみで、FAST MMQ 本体・ガード・コンパイルオプションは **100% 同一**。

---

## 2. 最終レビュー判定（独立 7 項目）

| 項目 | 判定 | 要約・根拠と不確実性 |
|---|---|---|
| **A. 数学的実装の正しさ** | **PASS（軽微修正推奨: F-A01）** | 重み decode（UE4M3 / LUT / `v_perm_b32`）は従来経路とビット完全一致。OFF 経路との誤差の **99.997% 以上は意図された `Q8_1` 活性値量子化そのもの**であり、二重除算（`~3.5e-8`）や FP32 累積順序（`~8.8e-8`）の寄与は 5 桁小さい。ただし有限極小活性値（`0 < amax <= 3.732e-37`）で `inv=+Inf -> __trap()` となるエッジバグ（F-A01）あり。 |
| **B. GPU 実装の正しさ** | **PASS（軽微修正推奨: F-A01）** | `rocmfp4-fast-mmq.cu` 全 336 行、`mma.cuh` の RDNA3 wave32 WMMA レイアウト、K/M タイル、expert grouping、空/高頻度/重複 ID、scatter、stride/alias/overflow、stream ordering、pool alignment、T=16..2048 ガード、既定 OFF 非干渉、TU 限定コンパイルオプションを監査。誤演算・競合・範囲外アクセスなし。 |
| **C. 既存 F1 数値検証の十分性** | **HOLD / PARTIAL** | 正式 F1 の直接 FP64 比較は `1,066 / 26,214,400` 点（`0.0041%`）のみだが、**独立 CPU スカラーモデル `model_full` の全出力ハッシュ `d5ce68deba999aa0` が実機 GPU D-2F とビット完全一致**しており、F1 条件での GPU 実装正当性の裏付けは強い。一方、実 GPU 試験は一様分布・`T=1024`・`sentinel=0`・`pitch=2048B` の 1 ケースのみで、heavy-tail/外れ値分布や sentinel/compact-pitch/極小値は未検証（F-C03）。 |
| **D. MH-Hard 品質差の説明可能性** | **PASS（残余不確実性あり）** | 退行 4 件・改善 5 件の **9/9 件すべて** が回答形式崩れ・幻覚 0 件の「設計上の部分一致ディストラクタ SRC 混同」であり、D4A02 の 48 チャンク別 $\Delta\text{NLL}$（平均 `+0.001162`、標準偏差 `0.005734`、悪化 29 / 改善 19）と完全に整合する。実装不具合ではなく `Q8_1` 量子化による narrow-margin 決定境界の対称的反転として説明可能。ただし最終出力ログだけでは層別・生成位置別の logit margin を確定できない。 |
| **E. 追加精度改善の必要性** | **HOLD（大規模改修不要、F-A01 のみ修正推奨）** | scale 精度や丸め改善の効果は 5 桁小さく無意味。2 倍の PP 高速化を維持する opt-in 実験機能としては現行 `Q8_1` 実装で妥当。将来「既定 ON かつ再現的退行 0 件」を要求する場合にのみ、FP16 WMMA 等を別設計で検討すべき。 |
| **F. MTP ON 検証への移行可否** | **PASS（進行可）** | `T < 16` fallback（`T=2..3` 検証ステップへの非干渉）および GPU 実装の健全性を確認済み。Gate 3（MTP ON 実測）へ進行可能。 |
| **G. 既定 OFF 実験機能として製品候補のビルド・回帰検証へ進む可否** | **PASS（条件付き進行可）** | **正式採用 HOLD は維持**し、既定 OFF（未設定時オーバーヘッド実質ゼロ）・速度/精度トレードオフ明示の opt-in 実験機能として、`119aeaa` の Windows ビルドおよび累積回帰検証（Gate 0〜5）へ進むことは妥当。F-A01 は製品昇格前または次パッチでの修正を推奨。 |

---

## 3. 主要な発見事項（要約）

詳細は [FINDINGS.tsv](FINDINGS.tsv) および各個別レポートを参照。

1. **[F-A01 / MEDIUM] 有限の極小活性値ブロックでの意図しない `__trap()`**:
   - `rocmfp4-fast-mmq.cu:163-164` で `inv = a > 0 ? __fdiv_rn(127.f, a) : 0.f; if (!__builtin_isfinite(inv)) { __trap(); return; }` としている。
   - ローカル C++ 検証の結果、`0 < a <= 3.732194564e-37f`（`0x02fe0000`、`FLT_MIN` の `31.75` 倍までの正当な有限正規化 float および全サブノーマル float）で `inv` が `+Inf` へオーバーフローし `__trap()` で GPU カーネルが異常終了する。従来 SGEMM では正常に 0 付近を返すため仕様非互換。
   - **推奨**: `a` が有限で `!__builtin_isfinite(inv)` の場合はゼロブロック（`d=0, q=0`）として安全処理する。
2. **[F-C02 / INFO] F1 正式 GPU 出力と独立 CPU スカラーモデルの全 26.2M 要素ビット一致**:
   - 正式 F1 の直接 FP64 比較は 1,066 点（0.0041%）に留まるが、C-2 の独立 CPU スカラーモデル `model_full`（`offline.log:50`）の出力ハッシュ `d5ce68deba999aa0` が D-2F 実機 GPU 出力ハッシュ（`worker.stdout:8`）と **全 26,214,400 要素でビット完全一致**している。これにより F1 条件における WMMA・grouping・tile mapping・scatter の誤動作は強く否定される。
3. **[F-C03 / MEDIUM] F1 活性値分布（一様分布）の非代表性と未検証 GPU 経路**:
   - オフライン C++ 検証により、Q8_1 相対 RMS 誤差は一様分布 `0.383%`（`cos=0.99999266`、F1 実測 `0.99999328` と一致）に対し、heavy-tail（Student-t df=3）で `0.836%`、1要素 20 倍外れ値ありで **`1.214%`（3.2 倍）** へ増大する。また sentinel 混在・compact pitch `40 B`・端数 `T` は実 GPU 未実行。
4. **[F-D01 / INFO] MH-Hard 退行 4 件 vs 改善 5 件の完全対称性および PPL チャンク分布との整合**:
   - 9/9 件すべてが形式正常・幻覚 0 件の「同一 `site` または同一 `material` を持つディストラクタ SRC 混同」。
   - D4A02 の 48 チャンク別 $\Delta\text{NLL}$ は平均 `+0.001162`、標準偏差 `0.005734`（悪化 29 / 改善 19、範囲 `-0.0155`〜`+0.0148`）。微小な決定論的摂動が競合設問の狭い logit margin を両方向へ反転させる挙動と完全に整合する。

---

## 4. 厳密な品質同等性と opt-in 採用可能性の区別

- **厳密な品質同等性（正式採用・既定 ON）**: **不成立（HOLD 維持）**。`Q8_1` 活性値量子化は F32 活性化と数学的に非同等であり、PPL `+0.1151%` の平均差であっても MH-Hard のような狭マージン多段検索では再現的な正誤反転（今回 4 件退行 / 5 件改善）を起こす。事前固定の「再現的退行 0 件」基準は満たしていない。
- **任意 ON（既定 OFF）の実験機能としての採用可能性**: **有望（条件付き PASS）**。実装不具合による破綻は認められず、既定 OFF 時は従来経路への干渉ゼロ、ON 時は 32k/MH/PPL で `1.80〜2.00` 倍の PP 高速化と PPL `+0.1151%`・MH 総正答率非劣化（`372/420 -> 375/420`）を達成している。F-A01 修正および速度/精度トレードオフ明示を前提に、既定 OFF の opt-in 機能として候補ビルド・回帰検証へ進む判断は妥当である。

---

## 5. 関連成果物一覧

- [NUMERICAL-REVIEW.md](NUMERICAL-REVIEW.md): 演算式導出、誤差分離、GPU 実装監査、F1 検証評価
- [QUALITY-ANALYSIS.md](QUALITY-ANALYSIS.md): MH-Hard 9 件対称分析、D4A02 48 チャンク NLL 解析
- [NEXT-VALIDATION.md](NEXT-VALIDATION.md): 必要最小限の追加検証計画と優先順位
- [FINDINGS.tsv](FINDINGS.tsv): 指摘事項一覧（重大度・根拠・成立条件・推奨対応）
- [SOURCE-MANIFEST.tsv](SOURCE-MANIFEST.tsv): 固定コミット・Tree・blob・参照アーカイブ SHA-256
- [PROGRESS.md](PROGRESS.md) / [RESUME.md](RESUME.md): チェックポイント進捗および引継ぎ記録
- [notes/review-a-facts.md](notes/review-a-facts.md): 先行エージェント（Opus）の途中調査メモ原本

---

## 6. レビュー上の制約と未取得証拠

- 今回は静的レビューおよびローカル CPU 数値検証に限定したため、実モデル（Qwen3.8-Flash-Next）各層の実活性値分布（外れ値倍率）や、MH-Hard 反転 9 設問の teacher-forced logits / logit margin は未実測である。
- D3/D4 の原ログ・入力ファイルおよび D-2F / C-2 の公式アーカイブはすべてローカル取得・検証済みであり、欠落による重大な制約はなかった。

---

## 7. エージェント交代経緯および再確認範囲

- **19:19–19:33 JST（Claude Opus 5.5 Medium）**: 作業ディレクトリ作成、運用規則・主要設計書確認、`origin/main` (`c45b127`) 確認、公開リポジトリから固定 3 コミット（`c161aac`, `119aeaa`, `a650d64`）を `scratch/fetch.git` へ取得、`src/{exp,cand,prod}` へ展開、`rocmfp4-fast-mmq.cu` および `ggml-cuda.cu` dispatch を読み `notes/review-a-facts.md` を保存した時点で 5 時間利用制限に到達。
- **19:34 JST〜完了（Gemini 4 Neon Medium）**:
  - **Opus 成果の独立再確認**: `scratch/fetch.git` の全 3 コミット Tree SHA、`rules-main` HEAD、`src/{exp,cand}` の主要ファイル SHA-256、および `notes/review-a-facts.md` の全数式・主張を固定ソースとローカル C++ プログラムで独立再検証。
  - **Neon による追加調査**: 累積記録・D2F/C2 公式アーカイブ展開・D3/D4 レポート読解（CP0 完了）、全 $2^{23}$ 仮数部・`v_perm_b32`・UE4M3・極小値 `__trap()` 境界・5 分布誤差分離の C++ 数値検証（CP1）、`rocmfp4-fast-mmq.cu` 全行・`mma.cuh` RDNA3 WMMA 仕様・プールアライメント・`CMakeLists.txt` 監査（CP2）、`fixture.cpp`/`model.cpp` 監査および D-2F/C-2 の 26.2M 出力ハッシュ完全一致の発見（CP3）、MH-Hard 退行 4 件＋改善 5 件の全 9 件ディストラクタ SRC 特定および D4A02 48 チャンク別 $\Delta\text{NLL}$ 解析（CP4）、改善候補評価（CP5）、最終判定・全成果物・ZIP 作成（CP6）。
