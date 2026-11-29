# HIP-2E-4A　ROCmFP4 FAST の scheduler 配置調査・修正設計案

**READY FOR IMPLEMENTATION（ハーネスと検証ツールに限定、別承認待ち）**。今回の失敗は、pinned 出力を事前確保しながら ROCm0 配置を要求した検査で説明できる。入力を pinned にした場合の scheduler 転送は現行製品コードで表現できる。実モデルの配置・数値合格は未確認。

## 調査基準と観測の範囲

| 用途 | 固定点 |
|---|---|
| main（文書・監督ツール） | d0bf0911c135594e19038488613f9211a1dd5a3e |
| codex/vulkan-manifest-cpu-variants-20261124 | a650d641ee99198543697e1e3913c593059721f7 |
| HIP-2D 検証済み | a8b8a6ffd4e74f50de9d9d9a1704c47f38c3f959 |
| codex/b12651-rocmfp4-hip2e-20261128（以下のソース行） | 5cc54b8c04f5ec812d5b8a35f452eb8679de948e |
| 旧ビルド | C:\llama-build\automation\w62\build-h2e |

GitHub の上記3ブランチを実機から ls-remote で照合し、実機の追跡 ref と一致。専用 clone の status は clean。固定 main の AGENTS.md、automation の AGENT-RULES、環境、RUNBOOK、KNOWN-ISSUES、標準ビルド検証、指定の HIP-2A・検証計画・HIP-2E1/2/3A/3B 記録を参照した。

main の tools/evox2/experiments/hip2e3/results/hip2e3b-full-20261129-summary.json と実機 C:\llama-build\_logs\codex\hip2e3b-full-20261129-S-HC-PIN.stderr.log を照合。単一 gfx1151 の初期化後、harness.cpp:128 で停止。旧結果は直接10件と S-HC-CPU が PASS、S-HC-PIN が FAIL、S-ID-PIN が NOT RUN。S-HC-CPU は CPU→ROCm0、主演算1、SGEMM 1、stage と host_reads はすべて0。失敗時に選択 backend 名を出す診断はなかった。

## 配置を決める順序

1. ggml/src/ggml-cuda/ggml-cuda.cu:412 は出力破損対策で内部の integrated を false に固定する。6546、6573 の UMA 判定・device 分類は実機 property を参照する。APU の分類と scheduler が利用できる buft は別の判定であり、旧ログは property の生値を記録していない。common.cuh:1329 の FAST 対象は単一 device、ordinal 0、gfx1151。
2. ggml/src/ggml-backend.cpp:1315 の ggml_backend_sched_backend_from_buffer は view_src があれば親の buffer を取り、優先順に supports_buft（当該格納型を直接扱えるか）と supports_op（この演算記述を受理するか）の両方を要求する。1348–1410 は事前確保 dst、view_src、入力指定、WEIGHTS の順。既存 dst の支持先が皆無なら abort。未確保 dst は weight の配置から割当可能。1630付近の昇格にも互換 buft と入力支持が必要。
3. harness.cpp:93–128 は HIP、CPU の順、op_offload 無効。root は device の WEIGHTS、w は初期化済み view。旧 HC-PIN は activation と dst を ROCm_Host に確保する。HIP は ggml-cuda.cu:7161 でこの buft を拒み、6692→2623→2598 の FAST supports_op も host 出力を拒む。ggml/src/ggml-cpu/ggml-cpu.cpp:453,490 は F32 activation の MUL_MAT と host buft を受理する。したがって CPU が dst を得ると推定する。weight 優先判定には進まない。実測事実は alloc_graph 成功と dst != hip まで。graph_compute より前なので FAST 数値、stage、CPU 演算の結果はない。
4. 同じ harness の旧 ID-PIN は activation が device、dst は未確保、host は I32 親とその view のみ。FAST は照会時に host 入力と未確保 dst を許容し、w の device WEIGHTS から MUL_MAT_ID は HIP、ID view は CPU と推定する。ggml-backend.cpp:1464,1690付近,1804–1832 は親 buft を解決し、異なる backend かつ宛先非対応の入力を宛先コピーで置換する。dst->src[2] は device の別 tensor となり、旧 harness.cpp:151 の同一ポインタ assert が最初の予想停止点。128での HC と異なる。実行記録はない。

## split copy と実行時の layout

ggml/src/ggml-alloc.c:970–997 は view を親から初期化し、既存 data と未確保の独立 tensor を区別する。ggml-backend.cpp:2612 の view data は親 data + view_offs。1159 の ggml_dup_tensor_layout は独立 tensor に全次元の nb を複製する。sg のコピーで親の前置領域や view_offs 自体を再現する必要はない。コピー開始位置は既に offset を含む src->data、宛先は独立 tensor の先頭。

同ファイル:2126–2158,2243–2264。INPUT 指定の activation は直ちに tensor_copy、通常の ID view は async を試すが HIP の cpy_tensor_async（ggml-cuda.cu:3509）は CPU→HIP を受理せず、同期して tensor_copy に進む。host 元では同一 layout を検査し tensor_set(dst, src->data, 0, ggml_nbytes(src))（ggml-backend.cpp:842）。ggml/src/ggml.c:1371 の nbytes は最終 active 要素末尾まで。ID fixture は元親6144 bytes、offset 0、2 slot × 3 token、nb[0]=4、nb[1]=2048。転送範囲は 2×2048+2×4=4104 bytes。中間行の穴も転送し、最後の行の末尾 padding 2040 bytes は範囲外。密な24 bytes への詰め直しは生じない。

## Qwen3.8 Flash Next PLE16 の通常グラフ

前提は単一 ROCm、出力層まで offload、通常の trunk、配置 override・MoE cache・adapter なし。対象形状は HIP2A-IMPLEMENTATION の46行目。src/llama-arch.cpp:735,1042 付近で output_hc_down/up は出力層の MUL_MAT。src/models/qwen4exp.cpp:189–191,319 が HC の 10240×320、320×10240 と各層 expert down の 640×2560×512 を作る。src/llama-model.cpp:1770–1775,1816–1841,2594 と src/llama-model-loader.cpp:1070,1179,1354–1375 は層・出力の候補から演算支持に従って weight buft を選ぶ。llama-model.cpp:2191,2506,2560 の WEIGHTS 指定が scheduler の根拠になる。

| 主演算 | 入力の由来 | 通常の推定配置 |
|---|---|---|
| output_hc_down | qwen4exp.cpp:582–589 の最終 mixer。371–405 の RMSNorm、gamma 乗算、2D reshape の F32 activation と FAST 重み | activation の root、weight、未確保から割り当てる dst とも ROCm0 |
| output_hc_up | 同:401–405。down の出力を scale、SiLU して up の F32 activation にする。head では結合 down/inject 重みを渡さない | weight、activation、dst とも ROCm0。後段にホストへの最終出力回収があっても、この中間 dst の事前確保を意味しない |
| blk.0〜47.ffn_down_exps | 同:1237–1252 → src/llama-graph.cpp:2534–2558,2666。expert gate/up と活性化後の cur、FAST weight、選択 ID から build_lora_mm_id | weight、F32 activation、F32 dst は ROCm0。router・argsort が GPU なら I32 ID も ROCm0 の親を直接 view |

llama-graph.cpp:2439–2445 の選択は routing score の降順 ggml_argsort_top_k。qwen4exp.cpp:896 の attention indexer は別用途。ggml.c:5442 は全 expert の argsort を作り、先頭 k だけを親 stride のまま offset 0 の view にする。512 experts の実モデルでは slot stride 4、token stride 2048、T token の span は (T−1)×2048+4k。4104 は k=2,T=3 の検証値である。cache 有効時は llama-graph.cpp:2516 以降の ID remap と weight 選択を別途追跡する必要がある。

src/llama-context.cpp:550–567,765–778 は CPU の計算用 buft に先頭 device の host buft があれば採用する。部分 offload、支持外の前段演算、明示的な host 入力等によって境界をまたぐ場合、producer が CPU 標準なら CPU、host buft 使用時なら ROCm_Host が元になる。HC の通常入力は中間演算であり、入力 token や出力回収用 host 領域そのものではない。ID も CPU で argsort するか host 親を与えた場合に境界コピーが必要。GPU 上の親 view を常にコピーするわけではない。

ggml-cuda.cu:2579–2678 の rocmfp4_fast_storage/supported は照会時には未割当を許し、実行時には各実 buffer、root 内の span・offset・アドレス、同一 device の FAST 重み、F32 の連続 x/dst、I32 の合法 pitch、次元・積・精度設定を検査する。device コピーは独立 root になり、適合した元 layout を保つので、これらの形状・上限を満たす通常経路では実行時判定も成立する見込み。非連続 x はコピーしても連続化されない。出力層 offload 不足、weight override、未支持精度、過大な形状や非対応 layout では CPU 候補・配置不能・実行時拒否があり得る。CPU の supports_op 応答だけでは FAST 数値合格を保証できない。実モデルの各層の実 buft、fusion、選択 backend と fallback の有無は実測前。

## FAST 内部 staging の到達可能性と選択

ggml-cuda.cu:3038–3084 の rocmfp4_fast_stage_host は host x または host dst のときだけ呼ぶ。自然な HIP 割当では host x は既に device コピー、host dst は HIP 支持外。直接 backend graph API で適合した host x と device dst を渡せば入力 H2D は到達可能（5761–5775 の FAST 入力例外）。host dst は直接呼出しでも実行時 storage 検査を満たさず D2H stage は有効経路にならない。

同:2888–2926 は ID の全 span を CPU 側作業領域に取り、token×nb[1]+slot×nb[0] で active ID だけを読む。直接 host ID なら同期後 memcpy、device ID なら D2H と同期。host_reads/id_span/id_pitch は前者だけが更新するテスト計器。device ID 経路でも実転送はある。stage_d2h は ID 読み戻しを数えない。自然な split copy の H2D も stage_h2d の対象外。

**A を採用する。** B の削除は直接 API の host 入力・ID 経路を壊し得る。到達不能な出力分岐だけの整理にも今回の配置検証上の便益がない。C は有効な実モデル相当のコピー後 tensor を FAST が拒む証拠が出た時点で再設計する。今回は製品ソースの修正を要する根拠がない。

## 新ケースと合否条件

| 旧ケース | 派生版の検証 | 合格条件 |
|---|---|---|
| 直接 backend 10件 | 同じ10件 | fixture、参照 hash、許容値、SGEMM 数、guard を継承 |
| S-HC-CPU | 同名・同仕様 | 既存の CPU→device 実データ検査と FP64 参照、SGEMM 1 |
| S-HC-PIN | S-HC-PIN-COPY | case 6 相当。x のみ ROCm_Host、未確保 dst。自然割当 ROCm0、x の device コピー1、w/dst device、SGEMM 1 |
| S-ID-PIN | S-ID-PIN-COPY | case 8 相当。host 親と非連続 view、device x、未確保 dst。自然割当 ROCm0、ID コピー1、x コピー0、SGEMM 2 |
| 旧 HC pinned 出力の構成 | S-HC-PIN-REJECT（配置のみ） | 同じ w/x/dst を用意し HIP supports_buft(host)=false、supports_op(dst)=false、CPU の両値=true を記録。alloc_graph のみ行い dst の実 backend 名を取得して CPU と照合し終了。compute 呼出し0、全カウンタ0。数値 PASS 行を流用しない |

正例では alloc_graph 後に実 backend 名、元・置換後の buft、別 tensor・別 data、weight の root/offset、dst の配置を検査する。コピー先を元データと異なる値で poison。harness.cpp:156–178 の eval callback の ask=true で主演算直前に同期して node->src から直接 readback する。HC は activation 全 bytes、ID は元と先の ne/nb 全次元、独立 root、offset 0、実 span 4104 の全 bytes を照合し、さらに各行の active が [2,0],[0,2],[2,2]、行間 padding が −99 であることを検査する。計算後も元親全体と guard を確認。正例共通で callback 完了1、stage_h2d/d2h/host_reads は 0/0/0。既存 host 分岐限定の id_span/id_pitch も0。コピー先から取得した observed_span/pitch は別項目で ID のみ4104/2048。各位置の FP64 参照、既存誤差限界と SGEMM 数を同時に要求し、重複 ID の grouping と逆 scatter の取り違えを検出する。

## 差分範囲、履歴保全、後続承認

- 次の実験 SHA の tools/evox2/hip2a/cases.inc、fixtures.py:29–44、harness.cpp の schedule と診断出力に限定。コピー対象を x/ID 別に判定し、入力配置・dst 事前確保・host read 期待の旧連動を解く。負例は allocation-only の独立モードとし、数値比較や未書込み出力の読取りへ流さない。旧13件の catalog と参照は旧 SHA に固定。新 catalog は数値13件＋配置負例1件。新 HC/ID の参照は同一 fixture の旧 case 6/8 の完全 hash を継承し、負例には参照結果を捏造しない。
- main の tools/evox2/experiments/hip2e3/run_hip2e_suite.py の読取 SHA-256 は fd5921966e32dbc43cdb701bc367c2b79a0880475ef48d5c811eb630297f2104。別パスの派生版で同:42–94,202–208,335,726,873 付近の順序・件数、固定 SHA/ビルドパス/manifest・DLL・catalog hash、参照対象、診断 parser を更新。実値を採取して pin 後に実行する。x_copy/id_copy、実 buft、観測 layout、負例専用の支持・割当・compute=0 の行を厳密に照合。負例で通常の数値 PASS を受理しない。旧版の fail-fast、監査、timeout、残留 PID・イベント、ログ回収を維持。別 prefix・summary・回収先で14件完走時56ログを期待し、mock で件数・診断欠落・停止を検査する。旧 FAIL/NOT RUN とログは履歴として固定する。
- 別承認後、新しい短い worktree/build で HIP-2E-2 に準じた offline preflight、gfx1151・テスト計器有効の configure/build、PE/runtime hash と manifest 検査、列挙・CPU 参照の照合を行う。旧ビルドは再利用・更新しない。GPU 検証の承認後に固定した派生監督ツールで単独プロセスを直列実行し、失敗時は次を起動しない。未確認事項の最小診断は負例の実 backend と正例の主演算直前の tensor 記録。実モデル配置の確証はその後の独立した配置確認で HC 2重みと各層 expert down の weight/x/dst/ids の backend・buft・ne/nb を採取する段階に残す。

今回は controller の本報告書案のみを作成した。ソース変更、ビルド、DLL ロード、GPU 実行、モデルロード、commit・push は行っていない。
