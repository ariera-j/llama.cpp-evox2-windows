# HIP-5C-2C-C-2 限定統合

**ルート1のオフライン実装・CPU模擬試験を完了。Windows、実GPU、実モデル品質・採用は未判定。** Bの7.1024倍は試作単一演算の既報値。実モデルの改善率は未測定。

## 基点

- ariera-j/llama.cpp-evox2-windows の固定 main 488f82991294752c56fc5a7b361bcd52814b8960（tree 39ba1432dc26529d0d2ef01c8d2b0304d4971e79）で AGENTS、STATUS、AGENT-RULES、RUNBOOK、BENCHMARK-RULES と保存済み proto を確認。最新 main は参照専用に取得。両入力 ZIP は作業領域で外側 SHA-256、CRC、内部各6件照合（inputs.log）。C-1 の REPORT、HANDOVER、MODEL-SHAPE-AND-ROUTING、MINIMAL-FIXTURE-PLAN、PRODUCT-INTEGRATION-PLAN、MODEL-VALIDATION-PLAN を確認し今回の指定を優先。
- 実装はローカルに揃っていた ce6ce3646d7da98b028447b8f42697c78f26f897（tree 1328d4e0afec26d294c5d0db3c3830efc5efaf47）から別 clone 内 hip-5c-2c-c2 に展開。既存 clone の作業差分は引き継いでいない。現行製品 a650d641ee99198543697e1e3913c593059721f7 は変更なし。commit/push、実機接続、Windows ビルド、GPU 起動は未実施。
- 元 ggml-cuda.cu は blob d5fb35b66efb9d9e83387a6634a2be49ccedeb33。2623 supported、3038 stage_host、3197 compute_forward、3705 graph_check_compability を照合。TG direct dot はなく、追加もしていない。変更4ファイルは ggml/ に実体を同梱。integration.patch を未変更の基点から作った別 Git index に git apply --check --cached、git apply --cached で適用し、作業ファイルと一致。patched-tree.txt は適用結果の tree ID。SOURCE-REFERENCES.tsv は対象 revision、Git blob と SHA-256 一覧。status.log は隔離作業ツリーの差分概要。

## 実装範囲

新規 rocmfp4-fast-mmq.cu/.cuh、ggml-cuda.cu の include と dispatch、ggml-hip/CMakeLists.txt の新規 TU 限定フラグ。既存 mmq.cu、mmid.cu、quantize.cu、CPU、Vulkan、正式監督、起動時点検、PP-A0 原本は無変更。保存 proto/pp-source/fast_mmq_proto.hip の quantize、LUT、half-scale、perm、load_tiles、fragment、WMMA と直接 writeback を移植。VGPR・タイル形状調整なし。変更点は任意分布対応、エラーガード、製品資源・dispatch・ログ連携。C-1 擬似コードと異なり host staging 判定より前で試行する。標準 device buffer 以外は理由を記録可能にして従来の staging 判定へ戻す。既存 static の supported と unified 判定を関数ポインタで共有する。

Windows HIP で GGML_HIP_FAST_PP_MMQ が完全一致の 1 のみ有効。GGML_HIP_FAST_PP_MMQ_LOG も同様で別設定。初回に環境をキャッシュするのでプロセス単位に切替える。対象は gfx1151 wave32 物理・論理各1、device 0、unified memory 無効、BLAS 強制なし、FAST MUL_MAT_ID、K640/M2560/E512/S10、F32 x/y、I32 IDs、16≤T≤2048。T下限は暫定。4テンソルを同一標準 device buffer type、正規 stride、アドレス範囲の全組非重複、既存 view・root・精度検査で限定。ID は2048または40 B pitch のみ。計算開始前に不適合なら従来経路。通常計測は診断 OFF でログ、カウンタ、診断同期なし。48層の形状はC-1確認済み、実際の発火層数は未確認。

## Linux 検証

|合成 fixture|hot / 空 / sentinel|実タイル / 容量|全有限検査|Stage 1 点数|最大境界比|Stage 2 RMS|
|---|---|---|---:|---:|---:|---:|
|F1 T1024|735 / 160 / 0|570 / 832|26,214,400|1,066|0.026620|0.282059|
|F2 T512|368 / 220 / 0|308 / 672|13,107,200|886|0.025370|0.282810|
|F3 T349|129 / 300 / 175|221 / 622|8,934,400|648|0.025799|0.269393|
|F4 T64|65 / 490 / 16|29 / 532|1,638,400|78|0.017879|0.271085|

4件とも mismatch、nonfinite、sentinel_mismatch は0。F4 はさらに全slotから16行おきに102,400点検査（標準点との重複あり）。Stage 2 は標準点のみ。F2 最大相対差13.66、p99約0.468を含むため、cosine だけで品質を判定しない。mmq-numeric.json は CPU 模擬統計専用。実機の監督証跡には使用不可。

- offline.log は ASan/UBSan。実装から直接抽出した grouping・meta・tile・sentinel 処理、guard と layout を使用。全slotの一意対応と欠落・重複検出、T境界、全集中、全sentinel、不正ID、容量不足、dirty再利用を検証。全出力は固定fixture固有の16種類の整数和を先に計算する CPU モデルで算出し、各ケース hot 最終タイル最終64行は同じ製品カーネル抜粋を CPU thread/barrier と模擬 HIP 命令で再計算してビット相当の値一致を検査。全 GPU grid の実行や ISA 検証は行っていない。GCC の AVX ABI 警告は模擬ベクトル関数の同一翻訳単位内。
- static.log は実ヘッダでの F1 補助関数構文検査、非HIP・非Windows空TU、非gfx1151前処理、ホスト分岐模擬。HIP query、allocator、launch、エラーをスタブ化し OFF の確保・起動0、ON の4起動4検査、失敗時の中止等を確認。実HIPコンパイル、CMake生成、実機のtrap伝播や性能は未検証。
- proto.log は固定mainの試作 tests/run.sh、model.sh、guards.sh 再実行。原版とのCPU回帰、census、sidecar、抽出カーネル試験成功。新規 PP-A0 後継 EXE なし。

## 再現

Q は固定 main の tools/evox2/experiments/hip-5/r10-qualification、P は同階層 fast-mmq-proto-2c/proto、W は基点にパッチを適用したツリー。それぞれ絶対パスを使い、展開した ZIP の作業用コピーで実行。GNU C++20、Python 3、bash を使用。tests/run.sh はカレントの mmq-numeric.json を生成するため保存原本を実行先にしない。

~~~bash
bash tests/static.sh "$W" "$P"
bash tests/run.sh "$W" "$P"
bash "$P/tests/run.sh" "$Q"
bash "$P/tests/model.sh"
bash "$P/tests/guards.sh"
~~~
