# HIP-I3-B1-2D-A 物理メモリ課金上限レビュー

**実モデルは exit 3 / HOLD。** 固定 arena 92,951,820,544 B（86.568 GiB）は、OS 可視物理 RAM の総量 33,981,009,920 B（31.647 GiB）だけでも収まらない。全量課金と 4 GiB の床だけで、開始時に少なくとも 97,246,787,840 B が必要になる。現在の機体・UMA 構成で、バックグラウンド負荷の低減だけで到達できる条件ではない。さらに DXGI NON_LOCAL が 0 / 0 の現 boot では、GPU に正の NON_LOCAL 課金が付く時点で独立に拒否される。2 つの `gpu_*_bound_bytes = UINT64_MAX` を維持する。

## 実装で確認した課金と判定

ここで `N` は各要求のバイト数、`P/G/K` は physical GPU / GPU NON_LOCAL / pinned NON_LOCAL の設定上限。B1-1 と B1-2 の各 driver と audit を照合した。B1-2 の guard 本体は B1-1 と同じ課金を持つ。B1-2 の変更は schema 2、GPU identity と載せ替え後の監査が中心。

| 判定箇所 | OS 物理 | Commit | DXGI LOCAL と HIP free | DXGI NON_LOCAL |
|---|---:|---:|---:|---:|
| controller `capacity()` / `prepare_b1()` | `available >= max(start_ram, min(arena,P)+ram_floor)` | 空き ≥ commit floor | child で判定 | child で判定 |
| driver `before_load`、要求は参照 arena 全量 | 追加 0、開始床を検査 | N | N | min(N,G) |
| `pre_arena` ROCm0 | min(N,P) | N | N | min(N,G) |
| `pre_arena` CPU | N | N | 0 | 0 |
| `pre_staging` ROCm_Host / CPU | N | N | 0 | ROCm_Host のみ min(N,K) |
| `pre_tensor_io` | sync / host_read は 2N、async / mapped は N | N | 0 | 0 |
| `pre_mmap` | ファイルサイズ N | 0 | 0 | 0 |
| `pre_mapping_buffer` / post 系 | 追加 0、ラベル・状態・現時点の床を検査 | 0 | 0 | 0 |

driver は差分で比較し、オーバーフローや欠損を拒否する。物理は start/end 以外で課金後 **>** floor、commit は常に **>** floor。LOCAL は Budget − CurrentUsage、HIP は free から課金して budget floor を残す。NON_LOCAL の特例は予算・使用量・課金が **すべて 0** の場合だけ。各判定は lease 前後、最大 sample 時間、対象 ordinal を確認する。ローダーの post hook は割当直後、tensor 初期化の前にも監査を取る。要求全量は explicit request に対する方針であり、driver 内部確保や Windows ファイルキャッシュ増分を含む総上界は別途必要になる。

`before_load` はバックエンドロード、`llama_backend_init`、HIP/DXGI 識別の後、`llama_model_load_from_file` の前。ここに物理全量の判定はない。従って controller の事前ガードと実 arena ガードを両方保持する。Commit は B1-2C の開始前空き約119.84 GiB、HIP free 107.72 GiB、LOCAL 110.90 GiB の観測値だけで計算すれば arena と各 4 GiB 床の余地がある。いずれも次回の child 内スナップショットで再確認が必要。

## 固定ソースの割当経路

公開 GitHub の固定 base を使用し、R2 の B1-2 patch を隔離したスナップショットに `git apply --check` / `git apply`。生成した `tools/evox2/hip-i3b1/model-load-diag.cpp` は R2 の単体ファイルとバイト一致。

- **モデル arena**。診断は 1 device の ROCm0、GPU layers 最大、split none、初回 mode none、fit なし、extra buft と host モデル配置を無効化する。llama のモデルローダーから `ggml_evox2_alloc_guarded_v1` が default planner の各 `item.size` を判定する。planner は tensor root の backend 固有サイズに padding と 128 B alignment を適用する。ROCm0 は custom `alloc_buffer_n` なし、`get_max_size = nullptr`（SIZE_MAX）。固定参照の ROCm0 group は単一 arena を想定する。バックエンドの `ggml_cuda_device_malloc` は統合メモリ override を拒否した構成では HIP 互換定義の `hipMalloc` に到達する（R2 ビルド `GGML_HIP_NO_VMM=ON`）。事前予算を見ながら 8 GiB ごとに次を確保する区切りは存在しない。planner の分割上限を変える場合は buffer の割付・配置、転送と cleanup、全量事前判定にも影響し、現固定バイナリから外れる。
- **初期化**。待機・lease 後、CPU/HIP plugin を絶対パスでロードし、登録・device 列挙が HIP runtime を呼ぶ。DLL import、runtime、DXGI/D3D12 の初期化・内部確保は arena hook の外。upload backend も後から初期化される。HIP 互換 backend は stream/event や hipBLAS handle を別途作り得る。初期化の内訳、内部 driver 確保、初回 HIP copy の staging は API 単位の課金式から上限を導けない。
- **転送**。固定 mode none では direct I/O を拒否。device が async、host buffer、event 対応なら loader は ROCm_Host staging 4 × 1 MiB を順に判定し、`hipHostMalloc` を呼ぶ。そのシーケンスでは `params.no_host=true` でも upload staging の取得を抑止しない。pageable fallback が ROCm_Host の代わりに返る場合、診断側が拒否する。async が選ばれない経路は CPU read buffer と同期 tensor set、CPU tensor は直接 read。CPU read buffer は必要時に拡張し、転送の guard も別途かかる。pin の NON_LOCAL 設定 `K=UINT64_MAX` では 0 / 0 の同一予算で pinned staging も拒否される。GPU の 2 上限だけを扱っても、async の成立にこの第3の課金論点が残る。
- **一時領域**。ロードのみの driver は context、KV、推論 compute を作らず、配置訪問と解放まで。ggml HIP の legacy pool は要求に丸め・上乗せして device allocator を使い、解放済みバッファを再利用し得る。推論時の context/KV/compute、BLAS workspace、backend の内部領域は別に予算化する。64 MiB probe 後の DXGI 値を、この pool やどのライブラリの保持分とも同定していない。

コード参照は固定 base の [HIP device/host allocator](https://github.com/ariera-j/llama.cpp-evox2-windows/blob/ce6ce3646d7da98b028447b8f42697c78f26f897/ggml/src/ggml-cuda/ggml-cuda.cu)、[HIP 互換定義](https://github.com/ariera-j/llama.cpp-evox2-windows/blob/ce6ce3646d7da98b028447b8f42697c78f26f897/ggml/src/ggml-cuda/vendors/hip.h)、[モデルローダー](https://github.com/ariera-j/llama.cpp-evox2-windows/blob/ce6ce3646d7da98b028447b8f42697c78f26f897/src/llama-model-loader.cpp)、固定 R2 ZIP の `b1-2/`。

## 仕様、観測、適用範囲

- BIOS UMA 96 GiB、DXGI DedicatedVideoMemory 102,895,403,008 B（95.83 GiB）、OS 可視 31.65 GiB は同一機の異なる計数境界。見かけ上の差から HIP allocation の backing を確定できない。DXGI LOCAL Budget はプロセス・node の動的予算。Microsoft は D3D12 UMA の NON_LOCAL 予算を 0 と記載する。これは UMA の DXGI モデルに関する根拠であり、HIP の割当で OS 可視 RAM や commit が減らないという根拠にはならない。 [Microsoft DXGI budget](https://learn.microsoft.com/en-us/windows/win32/api/dxgi1_4/ns-dxgi1_4-dxgi_query_video_memory_info) [D3D12 memory management](https://learn.microsoft.com/en-us/windows/win32/direct3d12/memory-management-strategies)
- HIP free/total は同一プロセス ROCm0 の観測値。AMD の公開 HIP API 資料は Windows の free がプロセス内の割当だけを考慮し楽観的になり得ると明記している。TheRock 固定 DLL の 71526333 で観測した同様の計数領域は実測値としてのみ扱う。 [AMD HIP memory APIs](https://rocm.docs.amd.com/projects/HIP/en/docs-7.0.2/doxygen/html/group___memory.html)
- WDDM の Dedicated/Shared は PID と adapter/node を付けて照合する観測値。NON_LOCAL=0 の構成でも PID Shared が出ており、これらは同義ではない。OS 物理空きと commit slack は別の床。対象 PID の `GlobalMemoryStatusEx.ullAvailPageFile` と、B-5/driver の `GetPerformanceInfo` による system commit slack も別取得元として保持する。各列を合算して空きの総量を算出しない。 [Windows memory performance data](https://learn.microsoft.com/en-us/windows/win32/memory/memory-performance-information) [DXGI and VidMm memory accounting](https://learn.microsoft.com/en-us/windows-hardware/drivers/display/calculating-graphics-memory)
- B1-2C の 64 MiB は単一 `hipMalloc/hipFree`、GPU 演算・全域書込み・モデル I/O なし。post_alloc − pre_alloc は HIP free −67,108,864 B、OS available −23,023,616 B（21.96 MiB）、OS commit slack −261,844,992 B（249.72 MiB）、DXGI LOCAL usage +225,382,400 B。WDDM PID Dedicated 239,435,776 B、Shared 6,152,192 B は簡易サンプラーの値。HIP free は解放直後に回復し、OS 資源の終了後回復を観測した。DXGI LOCAL usage は `hipFree` 後も 225,382,400 B、理由は未確定。別プロセス Phase 1 の 158,273,536 B との差は 64 MiB に一致するが、同一プロセス内の内訳証明はない。ADLX 欠測、B-5 live-strict 未実証。

過去の実測一覧と適用限界は [HISTORICAL-EVIDENCE.md](HISTORICAL-EVIDENCE.md)。実測最大値は観測窓とサンプリング間隔に依存し、未観測ピークや次の run を拘束しない。保守的な運用上界に必要なのは、固定構成での driver/OS の契約、物理的隔離・予約の強制、または全ての寄与を覆う検証可能な個別上限である。現資料からはどれも得られず、経験的試験だけでは実装が要求する物理増分上界を証明できない。

## 段階試験の最小構成と実行可能な範囲

1. **先に記録を再利用**。R4B-2 正常系、C3-D 停止系、B1-2C Phase 1、Phase 2 を固定 boot・pin で照合する。次に 64 MiB を一度だけ B-5 接続経由で検証する価値は、限定 PID 監督・ADLX・停止/回復経路の確認にある。メモリ上界の認定はこの試験の目的外。既存 probe を使うため、追加ビルドも中間サイズ試験も不要。
2. **物理全量だけを適用した算術上限**。B1-2B の 27,248,685,056 B から 4 GiB を引くと 22,953,717,760 B（21.377 GiB）。B1-2C の pre_alloc で 22,857,973,760 B（21.288 GiB）。B1 実 arena の厳密比較はこの値からさらに最低 1 B を必要とする。16 GiB は独立した開始／回復床。新しい採取値、commit・DXGI LOCAL・HIP free の床や runtime 余裕も満たす前提の上限である。1 GiB と 8 GiB はこの算術の範囲内。32 GiB と 64 GiB は現在の空き RAM で開始前に拒否される。現行 64 MiB EXE は 1 GiB も受け付けない。モデル driver の全ガードでは NON_LOCAL 0 のため **正の GPU 要求は 0 件可**。
3. **追加の経験的情報を運用者が求めた場合**。64 MiB 監督成功後、別契約・別承認で、固定サイズ 1 GiB を単独で 1 回、成功・回復・再レビュー後に必要性が残る場合だけ 8 GiB を 1 回。どちらも no-model、no-kernel、各 run は同じ DLL、boot、P-MODE、個別承認、独立停止/回復。事前ホスト全量課金、当該 PID の HIP/DXGI と PDH、同一プロセスの pre-init / pre_alloc / held / post_free、外部 pre/post を揃える。運用判断に必要なら初期化のみの対照を一度。各 run がどの経路も変更せず比較可能であることを確認する。新しい上限や allocator を開放する作業は本 ZIP の範囲外。既に十分な過去の大規模経験値があるので、単にサイズを増やす試験は省略するのが最短。
4. **停止**。期限、lease、heartbeat、PID/FILETIME、監視、RAM/commit 床、LOCAL/HIP 予算、カウンター欠損、重大イベント、回復や残留に問題が一つでもあれば後続を HOLD。強制終了の後も回復確認は別途必要。サンプラーや kill は、同期 HIP 呼び出しが停止不能な区間や OS の停止を防ぐ保証を持たない。

## 運用者承認を要する代替設計

| 選択肢 | 採用条件と残る制約 |
|---|---|
| 現契約で進める | 物理総量と NON_LOCAL の二重条件により固定実モデルは HOLD。64 MiB 監督接続の確認まで進められる。 |
| 文書化された上限を取得 | AMD/Microsoft から固定 board / firmware / driver / runtime / allocation flags の保証が出る場合、initialization・staging・CPU/I/O・停止余裕を合成して独立審査。UMA の NON_LOCAL 0 の適用と pinned staging の扱いを別決裁。十分な根拠があれば既存バイナリの設定だけで適用できるか再確認。 |
| 上界保証を要求する契約から、制約付きの経験的リスク受容へ変更 | 運用者が明示的に負う変更。初回を診断 ON・load-only 1 回、承認済みモード・同一 boot/pin・B-5 の停止/壁期限と既存床・全量 commit/LOCAL/HIP・回復、物理/非ローカル/pinned の課金ルールをそれぞれ書面固定する。最初の一括 `hipMalloc` の同期区間、staging/file cache のピーク、停止の間に床を割るリスクが残る。実測の最大値に安全係数を掛けただけの値を保証として承認しない。性能計測は load-only の配置・回復と別承認。具体的な新上限値は提案しない。 |
| arena の分割や allocator の変更 | 現行 planner のままでは不可。分割しても全量事前判定と NON_LOCAL の拒否は残る。累積 resident、driver の移し替え、CPU/pinned と回復の上限、同じ tensor placement を再設計・再ビルド・再検証する必要がある。現実的な短縮経路ではない。 |
