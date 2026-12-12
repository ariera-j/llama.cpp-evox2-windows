# HIP-5C-2C-B-1 FAST MMQ 限定試作

**Linux オフライン実装・検証完了。Windows ビルド、実機適格化、CPU/GPU 一致、性能は未判定。** 数値契約は運用者未承認。既存 EXE、DLL、製品、監督候補には変更なし。SSH/SCP、GPU 起動、commit/push なし。

## 固定入力と差分

ariera-j/llama.cpp-evox2-windows の Git オブジェクトから main 1918224594fa7478199f06d6bbf11ab48f117905、tree ed18ba32768c62c119537a7c6f70d50dc15ef5bd を確認。製品 a650d641ee99198543697e1e3913c593059721f7、実験 DLL 元 ce6ce3646d7da98b028447b8f42697c78f26f897 を区別。plan.source_sha は後者のまま。設計 ZIP 6件・レビュー ZIP 4件はコピー後に外側 SHA-256、CRC、内部 5/5 と 3/3 を確認（inputs.log）。設計の IMPLEMENTATION-PLAN と VALIDATION-PLAN にレビュー REQUIRED-CHANGES と HANDOVER の修正を適用。

基点は同 main の tools/evox2/experiments/hip-5/r10-qualification（以下 Q）。Q/pp-source を複製し fast_mmq_proto.h と .hip を追加、fixture.h/.cpp、gpu.cpp、report.h/.cpp を変更。main.cpp の既存 run_gpu 戻り値・例外処理で足りるため変更なし。pp-a0.patch を新規複製した pp-source 内で patch -p1 により復元し diff -r 一致。新旧 hash は MANIFEST.json。tests/test_cpp_census.cpp は Q/tests/r11 から無変更。

同 main の ggml/src/ggml-cuda から以下を固定形状に移植。製品ヘッダへの新規依存なし。

- quantize.cu 457–555 の D4 を compact 列用に限定。ゼロ、padding、正確丸め、8 lane 縮約を明示。
- mmq-load-tiles.cuh 1584–1649 の MXFP4 展開を17 B FAST + 127件 half-scale に変更。vecdotq.cuh 34以降と vendors/hip.h 316以降の perm を低・高 nibble 別に使用。非整列読出しは4 B memcpy。両ロードとも block 20 以上は読まない。
- mma.cuh 193–214、508以降、1467–1482、mmq-vec-dot.cuh 142–200、mmq.cuh 473–521、880–1062 の鏡像入力・J-major 出力、2回の INT8 WMMA、直接 scatter を64×32、4 wave、K 256刻みに特殊化。各 wave は16行×32列。列は lane%16+16h、行は wave×16+2l+lane/16。静的 LDS 24,192 B。最終無効列は有効先頭を読み、store を抑止。

## レビュー反映

- BLK-01 / REQ-01。計時外 counts 最大値から grid Y=max(1,ceil(max/32))。balanced は20、grid(40,1,512)。空タイルは同期前に一様 return。範囲外 ID は両 pass で除外、bit 1 を OR。上限超過は bit 2 を OR。全有効件数は常に R 以下で、超過時も compact 配列は R 件確保。異常は初期化後に消さず検証時1回読出し。フラグはゼロ化済みプール内。
- BLK-02 / BLK-03。NUMERIC-CONTRACT.md と BUILD-WINDOWS.md 参照。既定0。各経路は #if PP_A0_FAST_MMQ_PROTO。比較関数は既存 compare の全要素検査を複製し比較参照と統計だけ変更。
- REQ-02。result.numeric に passed が存在しないため既存 status、異常件数と first_mismatch で判定。capsule.plan.plan と result.plan、最終 schedule.step、EXE pin、識別情報と hash を照合。PID と FILETIME は result に拘束。sidecar は別ファイルで原子公開。
- REQ-03 / 04。LUT 4 B、全サブバッファ128 B整列。単一 hipMemsetAsync と同一 stream 同期で dst、D4、flag を含む全プールを初回のみゼロ化。sentinel は valid<R の場合だけ起動。
- REQ-05 / 06。buffer 直後の RAII と teardown marker 直後の明示解放で通常終了時にも解放エラーを伝播。例外時も全解放結果を検査し stderr 記録。初期化は既存 require 例外で拒否し、E 1..512、T 1..2048、R=10T、S/K/M 固定、ROCm0・wave32・gfx1151・予算を要求。各起動直後に hipGetLastError、op 末尾に専用 stream 同期。既存 API の upload/sync は計時外、readback・検証・census・teardown・ファイル出力順を維持。

## Linux 試験

展開先で bash tests/run.sh /absolute/path/to/Q、bash tests/guards.sh、bash tests/model.sh。ログは offline.log、guards.log、model.log。CPU モデルは実機の代用判定に使用不可。

|fixture（seed 1）|比較点|最大境界比|Stage 2 RMS|最大絶対差|p99 相対差|
|---|---:|---:|---:|---:|---:|
|small-valid T2|51200|0.0668221|25.8534|124.182|0.235764|
|small-edges T2|51200|0.0668221|24.039|124.182|0.236518|
|small-sentinel T2|51200|0|0|0|null|
|balanced-fixed T1024 active512|1546|0.035997|0.275295|0.926682|0.185343|

全比較点で mismatch 0。balanced の重み abeccd49a987fc71、activation f54f70064fdc8140。0.5 タイ26,416件。CPU 独立式は倍精度除算後 float 化と modf、積和は別順の nibble 展開と FP32。実機との丸め差を排除する証明ではない。balanced の比較点外は模擬ゼロでありログの output hash、PID、時刻、配置、EXE pin は試験用。Stage 2 は比較点のみで、相対差の大きな点もある。品質判定保留。

原版・無指定・0・1 で codec、small の plan/fingerprints/reference、balanced plan がバイト一致。既存 census 各9/9、F32 正負回帰、既存 pp_a0_io.audit と補足監査各4件成功、異常系33件拒否。GPU ホスト分岐は空 Windows ヘッダを使った前処理のみ。ASan/UBSan で参照試験と HIP 抜粋の CPU 模擬試験成功。GCC の AVX ABI 警告は模擬関数の同一 TU 内ベクトル引数。CPU スレッドと barrier、模擬 shuffle/perm/WMMA で sticky 3、10240件集中、重複、sentinel、offset、K末尾、最後の64行192点と33列2112点を試験。実 ISA、競合、非同期 API、stream 間順序、census 実ロードは Windows 側確認。

## メモリ上限

balanced は D4 (8R+32)×144、src、dst+31、bounds E+1、flag 各128 B切上げで11,885,440 B ≤ scratch 137,707,520 B。small T2 は28,416 ≤ 6,809,760 B。device 計画1,186,283,776 B、host 391,323,688 B（balanced）。追加 host は診断時 (1152+12)R+4(E+1) B、最大 T2048 でも23,840,772 B 以下。比較 index と相対値は small T16 最大409600件×16 B、非 small は最大1556点と first/last、作業行340 B。sidecar はストリーム直書き、SHA バッファ64 KiB、maxima は最大201件。別時相のこれらを合算しても reference_work の64 MiB 基礎枠内。既存 runtime 予約を維持。実測 peak は未確認。
