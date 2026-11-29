# HIP-I3-A　FAST PLE16 ロード・配置検証設計

**判定 HOLD。** 66重みの期待配置とロード専用経路は設計できる。通常版の公開インターフェースには個別実割当の列挙がなく、HIPでの転送中の物理空きと実効budgetの余裕も未確定である。I3-Bの準備を独立レビューに付す。モデル実行の承認は別件とする。

## 識別と根拠

GitHub main 0a5fa586d352a690e45edbc9a5f6f5ce4de298a3 の指定運用5文書、HIP1設計・計画・レビュー、HIP2E4D、HIP3B1、HIP3C、HIP-I1-I2記録を使用。実機cloneのorigin/mainも一致。以下のソース行は実験ref codex/b12651-rocmfp4-hip3a-20261129 とw68 HEADの ce6ce3646d7da98b028447b8f42697c78f26f897。HIP2最終04962bb45a0a933245404ae76311e7e4ee11e67d、製品ref a650d641ee99198543697e1e3913c593059721f7。TheRock 10.0.0、gfx1151、BIOS UMA 96 GiB（過去運用者確認）。

Stage2 Vulkan記録の識別子は C:/llama/models/agentionai/Qwen3.8-Flash-Next-ROCmFP4-FAST-v2-ple16.gguf、93,484,237,760 bytes、2026-09-05T22:21:30.8906089Z。GGUF v3、qwen4exp、file_type 103。モデル本体の読み取り不要。docs/evox2/pr30904-preport-20261125/tensors.csv の model=FAST のみ1,239行を使用。tensor-targets.csv はここから抽出し、GGMLの連続配置で上位軸を1としてnbと期待割当を追加した。実機から取得したstrideではない。

## グラフ・支持条件

- HC down/up は [10240,320] と [320,10240]、入力F32[K,N]から[M,N]。出力側のトークン選択でNが縮み得る。expert downは48層とも[640,2560,512]、activation [640,B,T]、ids I32[S,T]、出力[2560,S,T]。downでは選択後の中間値を受け B=S、既存FAST Vulkan TGプロファイルはS=10。PPではTは実ubatch、TGは1。PLEは16個の[160,Vh]にhead別I32[T] view（offset 4hT）を渡しF32[160,T]を連結。src/models/qwen4exp.cpp:587 build_hc_mix呼出し、1241 build_moe_ffn、1428–1448 split GET_ROWS。PP/TG実形状・stride・backendはI4で記録する。
- src/llama-arch.cpp:1042,1199,1210 の代表opは順にMUL_MAT、MUL_MAT_ID、GET_ROWS。src/llama-model.cpp:1816–1841 の層別device割当でinputはCPU候補、出力と反復層は全offloadの候補。src/llama-model-loader.cpp:1032 weight_buft_supportedは候補の0 byte bufferを使用。仮入力はHCで512列、IDで選択数×512、lookupで512 ID。1179 select_weight_buftは候補順の最初の支持を選ぶ。1347以降にoverride処理。dummy、未割当グラフ、実行中のbufferの観測は別時点。
- ggml/src/ggml-cuda/common.cuh:1329 および ggml-cuda.cu:2579,2623,2692,2818,6811。Windows HIP、可視device単一0/gfx1151、FAST重みは通常device、F32連続入出力、精度既定またはF32 accumulation、環境compute type auto/f32/fp32。正寸法、ne3=1、Kは32倍、行は17 byte block境界、expert strideとroot span・view範囲・整列、int32積上限。IDはI32、S%B=0、pitchは4倍で4S以上、grid上限も検査。実行時は実bufferとdata一致が必要。host入力・IDとhost出力の条件は異なり、integrated=falseではpinned出力を支持しない。
- 同ファイル:3080–3197,6886 のggml_hip_fp3_get_rows_supported、getrows.cuh:7。幅32/160、物理GPUも1、2D weight、I32 vectorとF32出力の一致、行幅・viewの範囲・アドレス重複・grid上限、weightと実行中のID/dstは同じ通常device。候補時はhost IDを許容。対象外のwidth、別device/managed、非連続activation、override、層数不足等で支持拒否・CPU選択・実行停止があり得る。割当失敗を自動fallbackとして許容しない。既存IQ4_NL等のdispatch、汎用supports_buft、scheduler、integratedの変更は不要。ROCM-002旧IQ3結果は既存型の参照に限る。

## ロード試験と証明方法

A 通常ログ（49/49、buffer合計、代表的fallback）と公開APIは個別証明に不足。B 通常DLLの実export表をdumpbinで採取した。llama_model_load_from_file/freeは公開。src/llama-model.h:1182 のllama_internal_get_tensor_mapはLLAMA_APIなし。src/llama-model.cpp:2047で全ctxを列挙し4145でモデル所有vector<pair<string,ggml_tensor *>>のconst参照を返す。get_tensorも内部メソッド（2962）。どちらもh3n DLLにexportなし。src/Release/llama.libの存在だけでは外部リンクできない。llama_memory_get_tensorsはcontextのmemory用。private構造体の直読み、C++ STL/CRT境界、固定RVA、別プロセスのpointerによる観察は採用しない。h3n llama.dll SHA-256 b99f49a2263a4d81098f5d0c3bcd94ec30623042a0a3ccabdb96fefa8b4be636。

**Cを推奨。** 別worktree・別SHAでllama DLL内部に読み取り専用の診断関数を1個追加し、公開ロードAPIを使う最小driverがロード成功直後・free前に呼ぶ。extern C、固定幅scalar・UTF-8行を同期出力、例外やSTL所有権を外へ渡さない。全重みのbuffer metadataのみ走査。実験用DLLとdriver以外はh3nと同じ固定ランタイムを隔離ディレクトリで使用し、実ロードしたmodule hashとパスを記録。通常版のソース、コンパイラ、Releaseオプション、manifest、ggml/HIP DLLとruntime dataのhash一致、差分の全行と既存関数の制御フローをレビューする。配置の観測対象はこの派生ビルドであり、通常DLLで直接観測したとは報告しない。

1. APIのみでbackend登録→ROCm0を明示（device list終端NULL）、n_gpu_layers=999、split none、overrideなし、load_mode=LLAMA_LOAD_MODE_MMAP、lazy_mode=LLAMA_LAZY_MODE_OFF、load_mtp=false、vocab_only=false、no_alloc=false。fit/自動分配・MTP・lazyの環境オプションを無効化・記録。include/llama.h:544,566 のload/free。ロード、列挙、free、backend終了にUTCと単調時計マーカー。context/decode/encodeなし。ロードに伴う転送、clear等は生じる。CLIの--no-warmupはcommon/common.cpp:1512のダミー評価だけを抑制する。fitは1267、contextは1391、実入力evalはその後。vocab_onlyは語彙のみ。no_allocはsrc/llama-model.cpp:2156,2225で実重み割当・転送を省略。標準Measure-LlamaCli.ps1:375はAllocationOnlyでプロンプトと-n 32を追加。確認した通常CLIに目的を満たす経路なし。
2. 各ロード済みtensorをCSV/JSONLに1行出す。項目はname,type_id,ne[4],nb[4],header_payload,nbytes,root_name,is_view,view_offset,buffer_id,buffer_size,allocation_size,alignment,usage,buft,device,backend_registry,is_host,is_default_device_buft,HIP_pointer_type,isManaged,physical_device,status。ggml/include/ggml-backend.h:42,45,69,193。root->bufferの実buftとROCm0 deviceのdefault buftを**同一ハンドルで比較**しregistryも確認。非null data、root内spanとbuffer範囲を検査。通常buftは統合メモリでも同じ名称になり得るため、統合メモリ環境変数を無効と確認し、各固有device bufferのbaseにhipPointerGetAttributesを照会（ggml-cuda.cu:3153に先例）。device型・非managed・物理ROCm0一致を要求。エラー、split、ROCm_Host・CPUは個別識別し対象なら停止。pointer値のログは不要。payloadはファイル内、alloc_sizeはbackend要求、buffer_sizeは共有arena全体。同一bufferを重複加算せず、viewはrootに帰属させる。
3. 全1,239件と名前で外部結合し、重複・欠落・追加・unused・aliasを理由付きで残す。対象66件は1対1、全shape/stride/payloadと実通常deviceを要求。その他は層、用途、型、device、buft別に件数とbytes、host名全件を出す。期待hostはまずinput token_embd.weight（521,472,000 B）。例外は事前にソースで説明し追加承認、未説明なら停止。ロード成功時のストレージは推論schedulerのsplit/copyや実行backendの証拠ではない。I4では実行opとweight名、backend、入力元/転送、PP/TG区間を別採取する。

## メモリ判定

別紙memory-budget.csvのMiBは2^20 B。段階ごとの下限・参考値を使用し、未計測の全体ピークは空欄とする。

|段階・資源|算出根拠と余裕判定|
|---|---|
|D1 重み|全payload 93,473,212,260 B（FAST 21,394,432,000、FP3 22,400,101,220）。token_embdのみhost、他は一意の連続root、通常HIP arenaと仮定。ggml-cuda.cu:1301 get_alignment=128、get_alloc_sizeは量子化行の最終末尾だけを512要素境界へ拡張。各tensor要求を128 Bに丸めたdevice合計92,951,820,544 B、88,645.764 MiB。実arena分割、複製、追加tensorは列挙で照合。Vulkan実測88,645.69 MiBと近いがHIPへの予約成功を示さない。|
|host物理|input約497.31 MiB、語彙・metadata・loader管理、upload、OS/driver。mmapはファイルマッピングの仮想サイズと実resident/cacheを区別。コピー先device arenaの予約後も元ページとコピー先が重なる。non-mmapの同期経路は最大単一tensor 1,400,011,970 B級の再利用staging、非同期なら4本×1 MiB（direct I/Oはalignmentで別サイズ）。src/llama-model-loader.cpp:1680,1738,1782,1863,1924。各経路を全部同時加算しない。mmap on/off切替は別試験とし、最初は既存条件に近いmmap on。|
|commit|I2開始付近9.004/127.647 GiB、余裕118.643 GiBは過去値。FAST Vulkan 4k実測最大100.560 GiB。匿名割当・pinned・driverとfile-backedページは同一のcommit係数を持たない。新規実測まで上限未確定。|
|WDDMとHIP|I2 dedicated/sharedは0.421/0.065 GiB、物理空き24.966 GiB。Stage2 FAST Vulkan 4kのdedicated/shared最大89.096/0.529 GiB。DXGIのadapter LUID、local/nonlocal segment別Budget/CurrentUsageを対象プロセスで問い合わせ、adapter総使用、対象PID dedicated/sharedも保持。別プロセスのDXGI CurrentUsageは対象PIDの値としない。HIP free/total、要求arenaと実割当、最大単一割当とdriver予約も別列。96 GiB差分9,658.31 MiBやlist-devices値は実効budgetではない。物理、commit、WDDM、HIPを合算しない。|
|D2 context|1 sequence、MTPなし。12 attention層×(512K+512V)×2 Bとindexer 12×(128 key+128 pooled)×2 B＝30,720 B/token。src/llama-kv-cache.cpp:209–234、llama-memory-hybrid-idx.cpp:52–68。F16で4/32/64/128/256kは120/960/1920/3840/7680 MiB。RSは36層×(3×10240+128×6144)×4 B＝112.21875 MiB、PLE履歴1層×3×3×10240×4 Bを加え112.5703125 MiB。llama-hparams.cpp:208,246,283、llama-memory-recurrent.cpp:102–115。n_rows=1、追加rollback rowなし。output、KV管理、graph予約・computeは別項。batch=2048、ubatch=1024でもgraph予約は最大PP/TG形状、FA、split/copy、backendごとのlivenessに依存。ctx倍数を掛けない。各contextで独立に予約サイズと実ピークを採る。旧IQ3実測比較はROCM002-FINAL表。256kでモデル+KV+RSだけで約96,438 MiB、実効余裕未証明。|
|D3 eval|ggml-cuda.cu:1882,1953,2692,2818,2870–3025。HCは毎回1行列4×10240×320＝12.5 MiB。routedは選択されたexpertごとにne2=1のsliceを逐次F32 BLASへ渡し、1回4×640×2560＝6.25 MiB。512個全体を一括変換しない。U=S×T、device sorted入出力4U(640+2560)、index 8U。S=10,T=1024で6.25+125+0.078125＝131.328125 MiB、TGでは約6.372 MiB。host側はidsの実span＋12U＋4×512 B以上（vector capacity差あり）。host activationなら別device stage 4KBT、host出力の許容条件では4MSTも追加。|
|poolと安全余裕|異なるstreamの同時生存、再利用・丸め、高水位、rocBLAS handle/workspace、driverの遅延確保は不明。ggml-cuda.cu:3718のcapture除外で同期groupingを通常経路で行う。poolのスコープ返却後もOS使用量が下がる保証なし。HIP-I2のケースは2秒周期中の有効サンプル0。ロード中にD3は発生しない。D1単体、D1+D2、D1+D2+D3をそれぞれ独立HOLDとし、前段ピーク＋次段増分＋観測遅延の余裕を各資源で説明できた場合にのみ解除。|

## 監督案と停止閾値（レビュー対象）

標準BENCHMARK-RULES、RUNBOOKのrun単位停止手順を優先。tools/evox2/experiments/hip-i の固定handoff・ハッシュ・run_hip_i_suite.pyの逐次制御、PID/StartTime、イベント差分、原ログhashの考え方を別driverに再利用する。23 fixture用ツールにモデルを渡さない。

- Dで1件分のargv、SHA/実行ファイル・依存・監視器、モデルの既存識別子、空きディスク・ページファイル、OS起動時刻、P-MODE Performance、GPU idle、既存PID、BIOS確認、env、イベントカーソルを記録。System/Applicationの読取権は過去Event Log Readers追加後成功。権限変更不要。DXGI budgetの対象プロセス取得とHIP実効余裕はI2のdedicatedカウンタだけでは未確認。Dで問い合わせ可能性・一致LUIDと権限を確認、Eの子でも割当前ゲート。取れなければHOLD。
- 通常resource 2 s＋ADLX 2000 ms、標準RamDetailのnative 250 ms（前3秒/後5秒以上）。物理空き、cache、commit/limit、process private/working set、page reads/pages input、disk read/write、adapterとPID dedicated/shared、budget・GPUエラーを時刻結合。実効周期・欠測・最大gap、閾値を下回る連続時間を保存。100 msは250 msでピーク形状が不足し非モデルの監視負荷比較に合格した場合に別承認。標準監視に任意driverを接続する部分はBで確認する。ADLX VRAMやWMI、pagingの取得失敗の過去例あり。取得失敗はnullと理由、OS重大イベント・RAM/commit/budget・監督heartbeatの欠測は開始/続行不可。paging/disk欠測で低空きの安全判定不能なら同じ扱い。
- 開始時は空き16 GiB以上かつ予想減少後も下限維持。暫定案として実行中は空き4 GiB以下またはcommit余裕4 GiB以下の有効1サンプルで中止。budget余裕も4 GiBを暫定床とし、次の要求＋4 GiBが収まらなければ要求前に停止。各床は停止完了までの最大消費量＋OS余裕より大きいことが採用条件。未検証ならHOLD。4 GiBは既存回復ゲートを参考にした新候補であり測定で得た安全値ではない。過去IQ3 ROCmのロードで空き1 GiB未満が連続7.068秒、最小0.246 MiB。過去成功に合わせて閾値を緩めない。急落をサンプルだけで阻止できないためarena確保前の見積りを必須とする。ページインはファイル読込みでも発生するので単発最大値で枯渇認定せず、空き・commit・I/O・進捗を同時判定。
- 最大wall 900秒をレビュー候補（Stage2 FAST初回は全体469.49秒、後続95.59秒、Adrenalin比較native load約65秒、HIP初回は未測定）。猶予は成功予測ではない。OOM・GPUエラー・新規Display/WHEA/BugCheck/資源枯渇・heartbeat喪失・監視脱落・timeoutは即停止。SSH切断で後続を送らず、自動再接続・再試行禁止。実機側で期限付き監督が既知PID/開始時刻の子だけを止める。OS応答不良は運用者復旧待ち。モデルロード開始/完了・列挙・解放、別runのcontext、最初のeval、PP/TGに内部マーカー。外部受信時刻・サンプルの時間差も保存。
- 終了時にexit code、残留PID、OS同一、イベントカーソル差分、P-MODE、RAM空き≥16 GiB、commit/dedicated開始差各≤4 GiB、shared・budget回復を確認。RamDetailの128 MiB回復判定も別記。stdout/stderr、時系列・監督ログ、全tensor行、設定、環境、開始終了監査を生バイトで回収し両端SHA-256一致で閉じる。SSH・転送は固定オプション。将来の複雑なPowerShellはレビュー済UTF-8 BOM、SHA照合、平文-File、予約変数input回避。

## 直接APIと後続承認

HIP-I1/I2報告の19数値＋4負例。S-HC-CPUとS-HC-PIN-COPYはschedulerによるactivation転送、S-ID-PIN-COPYはpadded IDを転送後ROCm0で処理、S-HC-PIN-REJECTはCPU配置で演算0件。小型HC、ID grouping、FP3数値・拒否は累積SHAのbuild-h3tで確認済み。ggml-cuda.cu:3038 rocmfp4_fast_stage_hostの内部H2D/D2H、2891付近の直接host ID読取りはscheduler copyでは証明できない。通常モデルはdevice中間値中心でもschedulerの境界や外部入力で経路が変わり得る。ロードだけならこれらの演算検証は前提外。短文前に別承認で直接backend graphの小型caseを行う案。host activation各CPU/pinned、device dst、padded host ID（重複・guard）、device controlを比較し、SGEMM数、内部H2D/host_reads、span/pitch、参照値を確認。integrated=falseのhost dstは拒否を検証、D2H正例は対象機で到達不能として残す。実モデルtraceは到達有無のみで直接経路の正しさを代替しない。

|工程・承認単位|対象と成果物|合格・停止|
|---|---|---|
|I3-B 診断・監督準備|別SHAの診断関数、モデル専用driver、監督、synthetic行照合・監視故障試験。ソース作成とoffline preflight/buildを別承認。h3n/h3t保存|差分限定、非実行でABI・hash・依存・負例確認。不一致停止|
|I3-C 独立レビュー|設計ZIP、Bの差分、manifest、実行境界・停止テスト|指摘解消、承認対象のSHAとargvを固定|
|I3-D pre-audit 1回|通常環境と診断版、無負荷の指標取得・argv dry run、資源別予算|D1の各資源に余裕を説明、欠測・履歴不整合でHOLD|
|I3-E load-only 1回|診断版、転送・列挙・free、contextなし。全名CSV、予算実測と回復監査|FAST 50/50、FP3 16/16、他の未説明hostゼロ、停止条件なし|
|I4-A context-onlyと短文を分割承認|4k F16、1 seq、b2048/ub1024、FA auto、fit/MTP off。まずcontext生成・解放。直接API検証を別審査後、通常h3nで固定短文 Reply with the word OK.、seed1234、temp0、上限32、warmupなし|予約内訳と余裕、妥当な応答・経路・回復。経路をh3nで帰属できない場合は同等性レビュー済の観測ビルドで別試験|
|I4-B 実入力1 run|4kに収まる固定入力・token数＋生成余地、入力hash。PP/TGを分離し同じ設定|ubatch境界、実shape、16 lookupとrouted/HCのbackend、copy、BLAS、peak、出力・停止理由を保存。未説明fallback停止|
|I5 各ctx個別|32k→64k→128k→256k、各段でcontext予算、実入力hash、PP/TG、前段ピークからの増分、通常版と監督の記録|次段余裕未確認・品質異常・未回復なら進めない|

モデル＋KV自体で不足する場合、HIP-4直接dotでは解決しない。D1/D2が通りD3の変換・grouping高水位だけが不足の原因で、削減量を示せた場合に限りHIP-4先行を別提案する。今回の結論は実行許可を含まない。

## 再照合と作業記録

[累積ソース](https://github.com/ariera-j/llama.cpp-evox2-windows/tree/ce6ce3646d7da98b028447b8f42697c78f26f897) ／ [指定mainの計測・設計記録](https://github.com/ariera-j/llama.cpp-evox2-windows/tree/0a5fa586d352a690e45edbc9a5f6f5ce4de298a3/docs/evox2)。静的なdevice容量はtensors.csvの各行に payload＋末尾不足要素数×payload/element_count（量子化のみ）を適用、128 B切上げ後にinput以外を合算すると再現できる。headerの全件取得・実モデル全体のハッシュ計算は不要。

2026-11-29 20:01頃〜20:07頃 JST。実機SSH 8回、SCP 0回、実機fetch 0回、追加承認要求0回。dumpbin探索時のPowerShell引用符によるパス解決失敗1回を含む。平文whereで同定後、実バイナリのexportを取得した。SSH接続・認証の失敗はなかった。clone・w68のporcelain出力は空。指定文書をremote git archiveで読み取り、改行正規化後の内容をGitHub指定SHAと照合した。controllerの/tmpに読み取り用cloneと静的解析用一時ファイルを作成。実機上の変更操作・モデルアクセス・ビルド・GPU実行・GitHub書込みは0件。ビルド出力全体の再ハッシュは実施していない。
