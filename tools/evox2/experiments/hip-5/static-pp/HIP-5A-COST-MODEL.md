# HIP-5A PP コストモデル

## 入力と集計範囲

[固定 tensor 一覧](https://github.com/ariera-j/llama.cpp-evox2-windows/blob/6e0c36e2d1f9b551c07e2005adf85cdb970702c0/tools/evox2/experiments/hip-i3/design/hip-i3a/tensor-targets.csv) の FAST 50 件を使用。down は `K=640, M=2560, E=512, S=10, L=48`。HC down/up は `(K,M)=(10240,320),(320,10240)`。重み 1 行は `17K/32` B。down は 870,400 B/expert、445,644,800 B/layer。各 HC は 1,740,800 B。重みは payload であり、末尾の alloc-size padding と区別する。

`T` は当該 op の token 軸、`R=ST` は全 slot、`n_e` は expert e の有効列数、`U=count(n_e>0)`、`R_v=Σn_e`。通常 top-k は token 内の expert 重複なし、`n_e≤T`、`S≤U≤min(E,ST)`。基本表は `R_v=R`、device ID、連続 F32 device X/Y、legacy pool の定常時、単一 stream の op を仮定。pitch 2,048 B を主、compact 40 B を対照とする。端数は単純分割の `29557 mod 1024=885` と `61789 mod 1024=349`、ubatch 512 に対する追加端数 373。実 ubatch の切れ目、H（HC の列数）および最終 down の crop は保存済み tensor metadata だけでは確定できない。

## 算式

| 項目 | down の 1 非空 expert | down の 1 MUL_MAT_ID |
|---|---:|---:|
| Packed 重み読取 | `Q=17KM/32` | `UQ` |
| F32 展開書込 | `F=4KM` | `UF` |
| SGEMM A / B 読取・C 書込 | `F / 4Kn_e / 4Mn_e` | `UF / 4KR_v / 4MR_v` |
| X gather / Y reverse gather の read+write | 有効列への按分 `8Kn_e / 8Mn_e` | `8KR / 8MR` |
| 順・逆 map の論理参照 | 有効列への按分 `8n_e` | `8R` |
| ID D2H / map H2D | op 共有 | `(T−1)×pitch+4S / 8R` |
| CPU grouping | op 共有 | `ER` slot 比較 |
| 演算量（FMA=2 FLOP） | `2KMn_e` | `2KMR_v` |
| 明示 GPU kernels / SGEMM API | `1 / 1`、gather は op 共有 | `U+2 / U` |
| 明示 stream sync | op 共有 | `2` |
| 同時生存 device scratch（要求量） | `F` に op 共有分 | `F+4R(K+M)+8R` |
| 同時生存 host vectors（payload/capacity 要求） | op 共有 | `ID span + 12R + 4E` |

A/B は GEMM 入力行列を一度読んだ論理量。タイル再読・ハードウェア read 粒度・writeback を含まない。beta=0 の C はアルゴリズム上の出力 1 回。map 8R は両 vector を 1 回ずつの payload。実際の gather thread は同一 row ID を複数回読む場合がある。GPU 論理 payload の集計は packed/decode/GEMM/gather/map の和で、明示 D2H/H2D の別列を除く。dequant kernel の scale は同一 block 内で複数 thread が読むので、Q は distinct payload。SGEMM 内の GPU kernels は不明。CSV の `visible_non_blas_kernels` と `sgemm_api_calls` は別計数。copy API と memset の実装内部 dispatch も未確定。

Host vectors は ID span、forward+reverse を持つ一体 vector capacity 2R、別の reverse R、E counters。容量の実装依存余白、allocator metadata、runtime staging は外数。host ID は同じ span の memcpy と同期を行うので ID D2H 列を host memcpy に読み替える。host X/dst staging が別構成で成立した場合は `ggml_nbytes(X/Y)` の device 一時領域と方向別 copy、op 終端 sync 1 回を追加。固定版の host dst 制約は [ソース追跡](HIP-5A-SOURCE-TRACE.md) を参照。端数ケース `-1` のとき `R_v<R`、gather 対象と map サイズは R のまま、共有ゼロ行に `4M` B の memset を 1 API 追加。非空が 0 なら expert scratch はゼロ。通常 top-k 表では全 slot 有効。

通常 HC 1 op は `Q / F / F / 4KH / 4MH`、GEMM `2KMH`、変換 1 kernel、SGEMM 1 API、op 内固有 sync 0。F32 scratch は各 12.5 MiB、直列実行で共用可能。同じ T の 48 層では throughput カウンターを加算し、同時生存量は単一 stream の最大を取る。異なる層・Ubatches の場合は `ΣU_l`、`ΣR_l`、HC は実際の H で置き換える。初期出力なし・早期 crop の算例を CSV の `47_down_no_output` と `47_down_last1_hc1` に収録。後者の last1 は累積版または直接 dot OFF の F32 経路として計算した。参考の `48_down_hc1` は全 48 down に T 列の token 軸、HC のみに H=1 を仮定する集計で、crop 後の実行量を表すものではない。 [ID と F32 実装](https://github.com/ariera-j/llama.cpp-evox2-windows/blob/ce6ce3646d7da98b028447b8f42697c78f26f897/ggml/src/ggml-cuda/ggml-cuda.cu#L2866-L3028)

## T=1024 の代表値

- 1 非空 expert、`n_e=20` の場合は packed 870,400 B、展開と A が各 6,553,600 B、B 51,200 B、C 204,800 B、65,536,000 FLOP。列数が増えると B/C と FLOP が増える。首尾 2 回の gather は op 全体で行う。
- 1 down op、`U=512,n_e=20` の場合は packed 445,644,800 B、展開と A が各 3,355,443,200 B、B 26,214,400 B、C 104,857,600 B。gather の read+write は X 52,428,800 B、Y 209,715,200 B、map 参照 81,920 B。論理 device payload は **7,549,829,120 B**。GEMM は 33,554,432,000 FLOP。変換 512 + gather 2 kernel と SGEMM 512 API。CPU slot 比較 5,242,880 回。
- 同条件の ID D2H は pitched 2,095,144 B、compact 40,960 B。map H2D 81,920 B、同期 2 回。device scratch は 137,707,520 B（131.328 MiB、sorted X 25 MiB、sorted Y 100 MiB、map 80 KiB、F32 expert 6.25 MiB）、host vectors は 2,220,072 B（2.117 MiB、compact 165,888 B）。上乗せを各要求に適用した空 legacy pool の近似は device 137.9 MiB。恒常的な同時生存量と cached pool 容量の上限は別。
- 48 down + HC 2、`U=512,H=1` は CPU slot 比較 251,658,240 回、ID D2H 100,566,912 B（96 MiB 弱、compact 1,966,080 B）、map H2D 3,932,160 B、同期 96 回、変換 24,578 + gather 96 kernel と SGEMM 24,578 API。F32 展開往復は 322.175 GB/ubatch。全 FAST 重みを F32 常駐させると **150.024 GiB** の追加 payload。1 expert/層を F32 で保持するだけでも 300 MiB。従来の **6.344 GB/token** は TG の U=10、H=1 の F32 往復で、PP では非空 expert ごとに再計算する。

| T=1024 の routing 仮定 | U | n_e | 48 down + HC 2 の packed / 展開書込（GB） | 論理 device payload（GB） | SGEMM API |
|---|---:|---:|---:|---:|---:|
| 同じ 10 expert | 10 | 各1024 | 0.421 / 3.172 | 25.644 | 482 |
| 128 expert に均分 | 128 | 各80 | 5.351 / 40.292 | 104.813 | 6,146 |
| 512 expert に均分 | 512 | 各20 | 21.394 / 161.087 | 362.448 | 24,578 |
| 8 hot、残り2 slot均分 | 512 | 8×1024、残り4–5 | 21.394 / 161.087 | 362.448 | 24,578 |
| singleton 多数 | 512 | 8×1024、2×773、502×1 | 21.394 / 161.087 | 362.448 | 24,578 |

整数分布の均分は連続 slot を異なる expert へ巡回割当できる。hot 例の 8 expert は全 token に 1 slot ずつ、残りを 2 slot で埋める。singleton 例も残りの 2 expert を token 内で重複せず配分可能。U と総列数が同じでも small-N の SGEMM 効率、matrix tile の未使用列、GPU への発行間隔・packed cache 再利用は変わる。独立均等な 10-of-512 を仮定すると `E[U]=512(1−(1−10/512)^T)`。T=1024 では約 512 だが実 router の固定/回転/偏りを確認する必要がある。

| T | U=512 均分の n_e | pitched ID / map H2D（MiB/op） | device scratch（MiB/op） | 論理 device payload（GB/ubatch、U=10 /128 /512、H=1） | FAST GEMM（TFLOP/ubatch） |
|---:|---:|---:|---:|---:|---:|
| 349 | 6–7 | 0.680 / 0.027 | 48.88 | 13.199 / 92.368 / 350.004 | 0.549 |
| 373 | 7–8 | 0.727 / 0.028 | 51.81 | 13.642 / 92.811 / 350.446 | 0.587 |
| 512 | 10 | 0.998 / 0.039 | 68.79 | 16.204 / 95.374 / 353.009 | 0.805 |
| 885 | 17–18 | 1.727 / 0.068 | 114.35 | 23.081 / 102.250 / 359.885 | 1.392 |
| 1024 | 20 | 1.998 / 0.078 | 131.33 | 25.644 / 104.813 / 362.448 | 1.611 |
| 2048 | 40 | 3.998 / 0.156 | 256.41 | 44.522 / 123.691 / 381.326 | 3.221 |

U=512、T=1024 でのみ同じ layer 内の全 packed 重みを 1 回ずつ読む想定。48 層すべて U=512 を固定で仮定した例は上限側。48 down + HC 2 で H=1024 とした場合は H=1 に比べて HC の列計算だけ 13.409 GFLOP、activation+出力 86,423,040 B増える（CSV の整数差を参照）。PP 全体はこの層集計に FP3 PLE、dense、他 MoE、FA、recurrent、scheduler、sampling 側条件などが加わる。FP3 PLE の読取 payload は 16×70 B/token、16 dispatch/ubatch。逐次 CONCAT が全て materialize すると read+write は `2×640×Σ(2..16)=172800` B/token。これらは FAST CSV の外数。

## 時間換算

AMD のプラットフォーム公称 256 GB/s を尺度として、T=1024 の `48_down_hc1` で全論理 device payload が外部メモリを通る仮定なら U=10/128/512 で 0.100/0.409/1.416 秒。128 GB/s 仮定では倍。U=512 の F32 往復だけなら公称換算 1.258 秒。logical A/B がキャッシュで当たる、writeback が抑えられる、またはタイルが再読する場合に外部 traffic は変わる。小 N では launch/API/同期の固定費と行列エンジンの稼働率も変わる。これは DRAM throughput や性能改善倍率の測定値ではない。 [AMD のプラットフォーム仕様](https://www.amd.com/en/products/processors/desktops/ryzen/ryzen-ai-halo/ryzen-ai-max-plus-395.html)

1.611 TFLOP を持続実効 4/8/15 TFLOP/s で割った場合の演算尺度は 403/201/107 ms。比較用の単純な単発 FMA 発行モデル（40 CU、64 lane/CU、2.9 GHz、2 FLOP/FMA）では 14.848 TFLOP/s。dual issue や WMMA、rocBLAS の選択、電力、持続クロックは入力に含めない。算術・帯域の尺度を足して実行時間を予測しない。PP 全体の改善上限を議論するときは同一構成で計測した対象時間割合 f を使い、対象内の改善率 s に対して削減率 `f(1−1/s)` とする。

## 再現

同じディレクトリで `python3 hip5a_cost.py --output HIP-5A-COST.csv`。標準ライブラリのみ。1 非空 expert、HC、1 down、48 down と HC、47+crop の整数結果を収録。scope が集計行の場合の `selected_experts` と `n_min/n_max` は未 crop の代表 1 層の分布。scratch は要求量、B は byte、GB は 10^9 B、MiB は 2^20 B。CSV に理論秒・tok/s・DRAM 測定結果の列は設けていない。
