# HIP-5A PP ソース追跡

## 固定版

| 用途 | GitHub で照合した ref / SHA |
|---|---|
| 文書・ツール・候補パッチ | `refs/heads/main` · `6e0c36e2d1f9b551c07e2005adf85cdb970702c0` |
| HIP-2/3 累積実装 | `refs/heads/codex/b12651-rocmfp4-hip3a-20261129` · `ce6ce3646d7da98b028447b8f42697c78f26f897` |
| 固定製品 | `refs/heads/codex/vulkan-manifest-cpu-variants-20261124` · `a650d641ee99198543697e1e3913c593059721f7` |
| Vulkan 32k / 64k 参考ソース | `1c3167fb6e0cf4ab16be49fe0b817fad0960cbdb`（b11588） / `bddcbf2f1be06a5b8121e89fc28f7cbfc80fe451`（b11561） |

以下の HIP ソース行は累積実装 SHA。直接 dot は文書基準に格納されたパッチの行番号を併記。GitHub main の `STATUS.md` 冒頭に記載された最終確認時点の SHA `621bcbb…` は文書内の履歴。取得に使用した ref は上表のとおり。 [文書基準](https://github.com/ariera-j/llama.cpp-evox2-windows/tree/6e0c36e2d1f9b551c07e2005adf85cdb970702c0) · [実装基準](https://github.com/ariera-j/llama.cpp-evox2-windows/tree/ce6ce3646d7da98b028447b8f42697c78f26f897) · [固定製品](https://github.com/ariera-j/llama.cpp-evox2-windows/tree/a650d641ee99198543697e1e3913c593059721f7)

## モデルと tensor 契約

| 対象 | GGML 順の shape と byte stride | 生成経路 |
|---|---|---|
| MoE down 重み、`blk.0..47.ffn_down_exps.weight` | FAST 101、`[640,2560,512,1]`、`nb=[17,340,870400,445644800]`。expert e の先頭は `base+e*870400` | `src/models/qwen4exp.cpp:305–325,517–573,1237–1252` の `build_layer_ffn` → `src/llama-graph.cpp:2666–2682` の `build_moe_ffn` → `build_lora_mm_id:1890–1918` → `ggml_mul_mat_id` |
| down の activation / dst | F32 X `[640,10,T,1]`、`[4,2560,25600,25600T]`。F32 Y `[2560,10,T,1]`、`[4,10240,102400,102400T]`。slot ごとに別の activation | `llama-graph.cpp:2534–2558,2610–2668` の gate/up と活性化の後。元の token/slot 順に戻した後に router weight と MoE 縮約。broadcast は主に gate/up の入口 |
| routed ID | I32 `[10,T,1,1]`、`nb[0]=4, nb[1]=2048` の標準 view。全 512 順位の I32 行から top-10 を参照。各行の先頭 40 B が有効。compact 代替は pitch 40 B | `llama-graph.cpp:2440–2456,2498–2516`、`ggml/src/ggml.c:1371–1393,5442–5455`。`ggml-cuda.cu:4938–5007` の top-k fusion は対応条件あり。random routing、MoE cache、CPU override は別構成 |
| 出力 HC | `output_hc_down` FAST `[10240,320,1,1]`、`[17,5440,1740800,1740800]`。up は FAST `[320,10240,1,1]`、`[17,170,1740800,1740800]`。各 X/Y は連続 F32 `[K,H,1,1]` / `[M,H,1,1]`、行 stride は `4K` / `4M` | `qwen4exp.cpp:189–191,375–405,545–552,575–597` の最終 `build_hc_mix`。norm/reshape → down → scale/SiLU → up。通常 `MUL_MAT`。crop が最終 down の前か後かは `llama-graph.h:1158–1166`。出力が 0 の形状は受理する実演算の対象外 |
| FP3 PLE16 | 16 tables、型 104、各 `[160,20000003..20000171,1,1]`、14 B/32 値、70 B/行。頭ごとの I32 `[T]`（stride 4）から F32 `[160,T]`（stride `[4,640]`） | `qwen4exp.cpp:1280–1388,1428–1451` の CPU n-gram index 作成、`ggml_backend_tensor_set`、16 GET_ROWS と 15 CONCAT。 `ggml-cuda.cu:3080–3194,6880–6895`、`getrows.cu:398–410,469–510`、`dequantize.cuh:32–50` |
| その他 | 対象一覧の FAST は上記 50 tensor。routed gate/up、shared MoE、通常 dense、層内 HC の重み、logits 投影、QSA/FA、linear attention は各 tensor の型と op で別 dispatch | `qwen4exp.cpp:274–334,517–573,969–1097,1237–1266,595–597`。FA の API 選択は `llama-graph.cpp` の attention builder、HIP は `ggml-cuda.cu` の `GGML_OP_FLASH_ATTN_EXT` から `fattn.cu`。FA 時間や fallback の発生頻度は未計測 |

重みの payload と stride は [固定 tensor 一覧](https://github.com/ariera-j/llama.cpp-evox2-windows/blob/6e0c36e2d1f9b551c07e2005adf85cdb970702c0/tools/evox2/experiments/hip-i3/design/hip-i3a/tensor-targets.csv) に対応。これは tensor metadata と配置候補の根拠。全 48 層を通過したことを個別に証明する証跡は未取得。 [モデル graph](https://github.com/ariera-j/llama.cpp-evox2-windows/blob/ce6ce3646d7da98b028447b8f42697c78f26f897/src/models/qwen4exp.cpp#L517-L597)

保存済み全 tensor 表の層 0 を例にすると、routed gate/up は Q4_K `[2560,640,512]`、shared down は Q8_0 `[640,2560]`、shared gate/up は Q6_K `[2560,640]`。層内 HC down は Q6_K `[10240,320]`、HC up は Q8_0 `[320,10240]`、logits は Q6_K `[2560,248320]`。gate/up が実 graph で結合される場合は結合 tensor を追う。非 FAST MM/ID は通常の型別 dispatch（`ggml-cuda.cu:2697–2754,2815–2859`）、FA は `ggml-cuda.cu:3503–3505,7254–7259` の独立分岐。

## HIP の分岐と作業領域

| ソース（`ggml/src/ggml-cuda/` 以下） | 内容 |
|---|---|
| `common.cuh:1329–1333`、`ggml-cuda.cu:2560–2684,6804–6813` | `rocmfp4_fast_supported`。Windows HIP、gfx1151、可視 device 1、ordinal 0。通常 device buft の重み、view/root/span と offset/割当の検査。F32 X/Y の全軸連続、routed の I32 pitch、`K%32==0`、`ne[3]==1` と int32/launch 上限。通常 MM は weight 1 slice。src1 精度未指定、acc 既定/F32、compute env は auto/f32/fp32。prealloc 支持照会と実行チェックを分ける |
| `ggml-cuda.cu:2687–2695,1920–2066`、`vendors/hip.h:43–49` | `ggml_cuda_mul_mat` の FAST 早期分岐から `ggml_cuda_mul_mat_cublas_impl<F32>`。A のみ F32 scratch へ展開。F32 X/dst はそのまま。2D 条件で `hipblasSgemm`、A=T/B=N、引数 `(M,N,K)`、`lda=ldb=K, ldc=M`、alpha=1、beta=0。HIP target は roc::hipblas と roc::rocblas にリンク（`ggml/src/ggml-hip/CMakeLists.txt:144`）。内部 Tensile 等の具体的カーネルは未取得 |
| `ggml-cuda.cu:1953–1982`、`convert.cu:8–41,252–265,553–563,622–632,688–698,749–759`、`dequantize.cuh:4–30`、`ggml/rocmfp4/rocmfp4.h:20–46` | `ggml_is_contiguously_allocated` で平坦 vs. stride 付き converter。1 thread が nibble pair を復号し F32 2 値を store。32値/17 B、align 1、byte 0..15 の低 nibble が lane j、高が j+16、byte 16 は全32値共通 scale。code の絶対値は `0,1,2,3,4,6,8,10`。b<8 は `(b&7)*2^-10`、8..126 は `ldexp(8+(b&7),(b>>3)-11)`、b>=127 はゼロ。code 0/8 は +0、負の非ゼロ code は scale 0 で -0。F16 変換も登録済み |
| `ggml-cuda.cu:2758–2864` | `ggml_cuda_mul_mat_id_needs_sync` は FAST で true。`ggml_cuda_mul_mat_id` は MMVQ、few-row MMQ、MMQ、MMF を迂回。T=1 でも PP でも累積版の FAST はこの経路 |
| `ggml-cuda.cu:2869–2956` | sorted X/dst、device の順・逆 map、host vector を確保。ID の `ggml_nbytes` span を D2H して stream sync。host ID は sync 後 memcpy。CPU は expert → token → slot を走査し、`token*X.ne[1]+slot%X.ne[1]` を forward map に格納、reverse map は `token*10+slot` で引く。重複 slot を保持、`-1` は共通ゼロ行。map を一括 H2D して 2 度目の stream sync |
| `ggml-cuda.cu:2958–3028`、`getrows.cu:398–410` | まず `get_rows_cuda` で X を expert 順に gather。非空 expert で W `[K,M,1,1]` を view、X/Y 連続 slice `[K,n_e]` / `[M,n_e]`。同じ F32 BLAS 実装を 1 回ずつ呼び、sorted 出力を reverse map の `get_rows_cuda` でもとの slot 配置へ戻す。expert 内の n_e 列は 1 展開を共有。次の op/ubatch では再展開 |
| `ggml-cuda.cu:528–660,854–865`、`common.cuh:1344–1385,1494–1503` | `ggml_cuda_pool_alloc` の RAII。1 expert の変換 scratch を返却して同一 stream のキュー順で再利用。sorted X/dst/map は op 終了まで生存。legacy pool は best-fit、256枠、miss の要求は約 5% 上乗せ後 256 B 丸め。OOM 復旧や pool 満杯の free、別 stream、BLAS workspace、cached high-water を要求量とは別に記録する |
| `ggml-cuda.cu:412,2579–2620,3031–3076,3197–3203,7284–7288` | `rocmfp4_fast_stage_host` は host X を一時 device buffer へ H2D。許容された host dst は一時 device buffer から D2H、最後に sync。固定版は内部 `integrated=false` のため適格な host dst 分岐は現在の初期化条件では成立しない。APU という実機分類とは独立。host ID の明示処理や host X を受理する backend API と、標準 scheduler の split コピーを区別 |
| `ggml-cuda.cu:3694–3742,5859–5865,5917–6045`、`graph.cuh:64–73`、`common.cuh:1397–1400` | `GGML_HIP_GRAPHS` build option、runtime 無効化、split 互換判定、形状安定化で capture/replay を選ぶ。非 view・非空の FAST MM/ID または FP3 GET_ROWS を含む HIP split は現行条件で明示除外。候補パッチはこの検査を変更しない。別 split の可否は個別の graph と設定による |

[HIP 演算 dispatch・guard・pool](https://github.com/ariera-j/llama.cpp-evox2-windows/blob/ce6ce3646d7da98b028447b8f42697c78f26f897/ggml/src/ggml-cuda/ggml-cuda.cu#L2559-L3076) · [解凍器](https://github.com/ariera-j/llama.cpp-evox2-windows/blob/ce6ce3646d7da98b028447b8f42697c78f26f897/ggml/src/ggml-cuda/dequantize.cuh#L4-L30)

## HIP-4 直接 dot を加えた場合

候補パッチは `ggml-cuda.cu` のみ変更。パッチ行 137–144 で host X/dst staging の後、通常 dispatch の前に FAST `MUL_MAT_ID` を試す。パッチ行 65–103 の guard は physical GPU 1、managed/unified 設定無効、累積版支持条件、wave32、W=`[640,2560,512,1]` と正確な packed stride、X 10 slot、dst 10 slot と **`dst.ne[2]==1`**、ID `nb[1..3]=2048`、4 tensor とも同一 device buffer の実体、非重複出力を要求。パッチ行 105–132 は環境変数の完全一致 `1` を初回キャッシュ、既定 OFF。成立時は 640×10 blocks、32×4 threads/block、4 出力行/block、F32 FMA と wave reduction。device ID を直接読んで 1 kernel、`-1` は +0、その他範囲外は qNaN。失敗時は通常の F32 経路。通常 FAST MM にはこの入口がない。

**`T>1` の routed op は expert 内が `n_e=1` でも guard 不成立。** 一方、PP の端数 `T=1` または PP 終端で最終層 FFN が出力 1 行に crop される場合は形状上成立し得る。placement・ID stride の条件も必要で、保存済み PP での発火は未証明。PP 全体の OFF/ON 単発差から PP 内の該当回数は求められない。TG-A0 と実モデルの one-shot marker は既存検証の範囲。診断 v2 は別パッチで、候補のイベント計測機能として扱わない。 [直接 dot パッチ](https://github.com/ariera-j/llama.cpp-evox2-windows/blob/6e0c36e2d1f9b551c07e2005adf85cdb970702c0/tools/evox2/experiments/hip-4/direct-dot/hip-fast-tg-direct-dot.patch) · [既存の検証記録](https://github.com/ariera-j/llama.cpp-evox2-windows/blob/6e0c36e2d1f9b551c07e2005adf85cdb970702c0/docs/evox2/ROCMFP4-FAST-PLE16-HIP-TG-DIRECT-DOT-VALIDATION-20261206.md)
