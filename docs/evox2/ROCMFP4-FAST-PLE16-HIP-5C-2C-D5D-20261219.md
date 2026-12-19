# HIP-5C-2C-D5D Dense MTP 互換性と Unsloth 3 条件比較

## D5D-A/B ソースと GGUF

D5D-A の静的調査では、Unsloth の draft layer 48 が ratio 0 でも trunk の正の ratio からモデル全体の `indexer_kpool` は 4 になる。w72 の `graph_mtp` は indexer context と pool サイズから setter を登録する一方、attention 選択は層ごとの ratio を見る。Dense で消費されない indexer の `k_idxs`、pool 更新入力に対して登録済み setter が呼ばれ、未割当 buffer に到達する可能性がある。未修正 w72 で Unsloth 原本の ratio=0 問題を単独再現した証跡はない。

過去の r4 `e8f3be2e9`、r5 [f8d24494f](https://github.com/ariera-j/llama.cpp-evox2-windows/commit/f8d24494fcacee01f8c9858595c3e778a1698d11)、r6 S3 [befbc4538](https://github.com/ariera-j/llama.cpp-evox2-windows/commit/befbc45388ed9eee211c94becafaa4963fc3eb5a) にガードを確認。r6 統合版と w72 は merge-base `74bca3950054eed1795f525cb9cf06bfe796492d` から分岐。w72 はガードのない b12651 `f5e6915c2` 系から Stage 2 を選択移植し、MTP 互換性は当時の移植対象外。既存ガードを upstream の特定コミットが削除した証跡はない。[r5 Dense 互換性](R5-COMMON002-DENSE-MTP-COMPAT-2026-10-11.md) · [r6 S3 実装](R6-MTP-COMPAT-S3-IMPLEMENTATION-2026-10-25.md) · [b12651 Stage 2](B12651-STAGE2-ROCMFP4-VULKAN-20261124.md)

w73 / b12709、[08153a684da59ff3087802477802f380ccd7ec7f](https://github.com/ariera-j/llama.cpp-evox2-windows/commit/08153a684da59ff3087802477802f380ccd7ec7f)、tree `dc2988b76feac3130a29b98ecd84727d3a44ac5c`、親 w72 `b77fb184453124bb4e0d7173417548b0d70f928f`。実差分は `src/models/qwen4exp.cpp` の `graph_mtp` で下記の層 ratio 判定を足す 1 行のみ。

```cpp
if (mctx_hyb->get_idx() && hparams.indexer_kpool > 0 && hparams.dsv4_compress_ratios[il] > 0) {
```

ratio 0 で k-pool setter 登録を省く。正の ratio、trunk、MMQ、Draft KV／indexer allocation、TG 直接 dot の実装状態に差分なし。旧 HC 名フォールバック、EH projection flatten、Stage B は移植対象外。候補では下記短文・64k の双方で原本 Dense が正常終了・実採択・生成継続した。

Unsloth Q8_0 ドラフトの QSA 派生は `qwen4exp.attention.compress_ratios[48]`（int32、絶対 offset 2012）を 0→4。双方 4,137,429,120 bytes、51 metadata、34 tensors、alignment 32。原本の処理前後 SHA-256 一致、対象フィールド以外のヘッダ・全テンソル領域・padding がバイト一致し、34 テンソルの名前・形状・型・個別 SHA-256 も一致。原本 `cd87e5d1a4dadaeed63e35929f3b2f28d13e081b4cd32e00f2835095ec09351e`、派生 `58a47d6a216307e9b97172d5bfdc3436a8994b632f5e436b9bb6edf8951da8d1`。D5C の ROCmFP4 FAST 派生は ratio に加え旧 HC head 名 3 点も変更した別モデル。QSA は履歴を pool・選択する実験条件。[再現スクリプト](../../tools/evox2/experiments/hip-5/d5cd-save-20261219/prepare_qsa_gguf.py) · [全照合](../../tools/evox2/experiments/hip-5/d5cd-save-20261219/gguf-verification.json) · [入力モデル識別](../../tools/evox2/experiments/hip-5/d5cd-save-20261219/launcher/RUNTIME-MODEL-MANIFEST.json)

## D5D-C 短文

全件 52 入力 / 96 生成、context 8192、`LLAMA_TRACE=1`、`-lv 5`。12/19 Boot 77301、LUID `luid_0x00000000_0x0000d668`。

| Run ID | ビルド | PP | TG | 採択 | 全／部分／全棄却 | wall 秒 |
|---|---|---:|---:|---|---|---:|
| d5db-short-off-001 | w73 | 89.67 | 27.80 | — | — | 62.93 |
| d5db-short-dense-001 | w73 | 86.86 | 38.82 | 54/81 | 26／3／12 | 65.04 |
| d5db-short-qsa-001 | w73 | 85.03 | 37.19 | 54/81 | 26／3／12 | 191.01 |
| d5db-short-fast-001 | w72 | 44.38 | 11.88 | 56/77 | 25／7／7 | 73.02 |

INFO の採択行を 1 判定として数え、対応する DEBUG 行は重複除外。全採択には 1/1 が各 1 回。整数和は各 run の最終採択統計と一致。各 ON で棄却後も生成が継続。明示的な checkpoint restore/replay ログは未観測。KV や logits の内部等価性は未検証。FAST 対照は **w72**。w73 FAST 回帰は製品統合前の残件。

短文 QSA は 191.01 秒、OFF/Dense の 62.93/65.04 秒より長い。QSA の最初の target tensor load 開始ログは 0.370 秒、最初の compute reserve は 170.702 秒。差は PP/TG より前に多く現れたが、読込み・転送・初期化の内訳は未確定。[過去の IQ2_S ロード遅延調査](iq2-s-vulkan-matvec-20261125/README.md) も区間の同定が残件。

## D5D-D 64k

w73 / b12709、Unsloth IQ3 PLE16、61,789 入力 / 512 生成、context 65536、batch 2048 / ubatch 1024、seed 1234、temperature 0、reasoning off、ROCm0、no-host、MMQ OFF、TG 直接 dot 未統合。同一 boot/LUID で OFF→Dense→QSA 各 1 回。

| Run ID | PP | TG | 採択 | PP 秒 | TG 秒 | 合計 eval 秒 | wall 秒 |
|---|---:|---:|---|---:|---:|---:|---:|
| d5db-64k-off-001 | 408.82 | 21.61 | — | 151.14086 | 23.64856 | 174.78942 | 234.55 |
| d5db-64k-dense-001 | 386.00 | 31.13 | 296/429 (69.00%) | 160.07590 | 16.41622 | 176.49212 | 238.55 |
| d5db-64k-qsa-001 | 385.50 | 30.31 | 297/427 (69.56%) | 160.28085 | 16.85756 | 177.13841 | 238.70 |

OFF 比の PP は Dense −5.58%、QSA −5.70%、TG は +44.05%、+40.26%。Dense を分母とした QSA の差は PP −0.13%、TG −2.63%。この 64k では QSA の明確な速度優位を確認できなかった。各 1 回の探索比較であり、統計的同等性、有意差、日本語要約品質は未評価。

PP の追加コストは Dense +8.935 秒、QSA +9.140 秒。511 decode step の TG 差から 1 step あたり 14.153 ms、13.290 ms 短縮と推定。一定 TG を仮定した `PP差 / step短縮 + 1` の損益分岐は約 632、689 生成 tokens（整数で逆転する最初の点は 633、689）。512 生成時は合計 eval が OFF より 1.703 / 2.349 秒長かった。wall は前後処理・ロード等も含み、差は +4.00 / +4.15 秒。

終了時の警告は原文を保存。どちらも exit 0 で、回復が取れた範囲で探索性能に採用。原因、製品条件での影響、再現性を統合前に確認する。

```text
3.45.273.979 W ~llama_context:      ROCm0 compute buffer size of 412.0352 MiB, does not match expectation of 403.0314 MiB
3.45.814.481 W ~llama_context:      ROCm0 compute buffer size of 395.6100 MiB, does not match expectation of 388.0052 MiB
```

短文・64k の全7件で target 49/49、ON の draft 50/50 を ROCm0 に offload。Unsloth の GPU model buffer は target 77,657.12 MiB、draft 3,291.18 MiB、FAST 対照は 88,645.76 / 1,823.52 MiB。CPU model buffer も存在。全7件 exit 0、残留 PID 0、STOP なし、RAM/ADLX 回復 WithinTolerance、Boot/LUID と実行中イベントカーソルは各 run の前後で同一。監視 stderr、RAM native/process failures、ADLX 非ゼロ result は 0。Resource GPU per-process counter は各 run 2 行欠測。管理者イベント内容・転送確認の独立原本は今回の ZIP に含まれない。 [全条件・監視集計](../../tools/evox2/experiments/hip-5/d5cd-save-20261219/runs-summary.json)

## ROCmFP4 MTP の PP 低下と次の調査

| 条件 | MTP OFF PP | MTP ON PP | PP低下率 |
|---|---:|---:|---:|
| ROCmFP4 MMQ OFF | 236.39 | 124.19 | 47.46% |
| ROCmFP4 MMQ ON | 413.92 | 161.93 | 60.88% |
| Unsloth Dense | 408.82 | 386.00 | 5.58% |
| Unsloth QSA | 408.82 | 385.50 | 5.70% |

ROCmFP4 は [D3](ROCMFP4-FAST-PLE16-HIP-5C-2C-DE-CUMULATIVE-20261213.md) w71 / `c161aacf` の MTP OFF と [D5C](ROCMFP4-FAST-PLE16-HIP-5C-2C-D5C-FINAL-20261219.md) w72 / b12708 の QSA MTP ON を参照。いずれも FAST PLE16 系・64k 61,789 tokens・ubatch 1024。D5D は w73 の Unsloth IQ3 PLE16 と Q8_0 draft。同一 build・量子化・run 条件で揃えた横断比較ではない。D3 MMQ ON・MTP OFF は今回の Unsloth OFF と同等以上、MTP 有効時の PP 低下は FAST のほうが大きい。運用者の現時点の判断ではバージョン差や Dense/QSA 差だけでは説明しにくい。FAST 固有の演算経路、draft 処理、prefill の MMQ 適用状況は候補であり、原因確定やいずれかの要因の除外には至っていない。

順序は FAST MMQ 製品統合 → TG 直接 dot 統合 → ROCmFP4 MTP PP 低下調査 → 累積性能・品質・安定性検証。品質 HOLD と無人計測 HOLD は継続。 [引継ぎ](../../tools/evox2/experiments/hip-5/d5cd-save-20261219/HANDOVER-NEXT.md)
