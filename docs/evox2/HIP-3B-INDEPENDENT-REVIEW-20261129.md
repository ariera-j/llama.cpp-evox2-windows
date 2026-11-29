# HIP-3B 独立レビュー　2026-11-29

**判定　GO（HIP-3Cのビルドへ進行可能）**。指定SHAのビルド前に直すべきdecoder・dispatch・schedulerの欠陥は確認しなかった。9ケースのID、順序、数値入力と期待値は採用可能。負例の証明範囲とHIP-3D集計には下記の補強が必要。GPU数値正例の実績は今回 **0/6**、実配置・拒否の実機実績も **0/3**。

## 基準と証拠

GitHubのmainは `6e3c20e8673acd3d08483296278ab59f06584727`、指定ブランチは `3febb7e8929c60703a839a5f38aece85250a560d`。w66のHEADも後者、作業ツリーはclean。直接の親は `04962bb45a0a933245404ae76311e7e4ee11e67d`、製品基準は `a650d641ee99198543697e1e3913c593059721f7`。controllerの既存cloneへmain・実装の2オブジェクトを指定して取得。実装と親の全差分は9ファイル、817追加・3削除、diff --check成功。内訳はCUDA側4ファイル、HIP CMake、hip3aの4ファイル。CPU codec、scheduler、モデル、loader、旧ハーネスは差分外。

controllerとリポジトリのAGENTS.md、固定mainのAGENT-RULES・RUNBOOK・EVOX2-ENVIRONMENT・KNOWN-ISSUES、指定の設計、検証計画、HIP-1独立レビュー、HIP-2E4D、ROCM002最終記録、HIP-2E-4監督README・未固定版を参照。以下のソース行番号は実装SHA、監督ツールは文書mainの `tools/evox2/experiments/hip2e4/run_hip2e4_suite.unpinned.py`。

## 指摘事項

Critical は0件。Highは将来の監督ツールの合否契約に関する指摘。

|重要度・対象行|具体的条件と根拠|既存検出・対処|3C前に必須か|
|---|---|---|---|
|High　未固定監督 1022–1033,1088,1097–1136|呼出し側がcasesを部分集合にする、または回収を無効化すると、指定リスト内の成功だけで総合PASSに到達できる。pre-audit-onlyもPASSを使う。旧CLIの既定動作と派生版の関数契約は区別が必要。|各IDの個別検証では不足。正規9件との順序込み同一性、数値6・非数値3の各完遂、36件照合完了を総合成功の必要条件にする。空・部分・重複・順違い・回収無効・事前監査だけをmock。|不要、3D実行前必須|
|Medium　未固定監督 876–884,976–1017|数値PASSは一致行の存在だけで通り、矛盾する2本目を排除しない。回収後に生成するSHA256SUMSだけでは原本との転送照合にならない。reportとログを整合するように差し替えた場合も、同一性の検査だけでは足りない。|既存のファイル集合・PID・時刻・stdout/stderr照合は有効。caseごとにPASSと経路行を各1本に限定し、遠隔で確定した36個の生バイトdigestと照合。受信reportも同じ判定器に再投入。重複PASS、別case行、相互整合する差替えをmock。|不要、3D実行前必須|
|Medium　harness.cpp 74–94,170–198、ggml-cuda.cu 3175–3189|METAは全tensor未割当なのでexecuting=trueは正常metadataでも落ちる。実配置BUFの正例・端点負例はあるが、禁止幅のlaunch側退行や、有効な同一buffer内でdstと入力だけが重なる退行は独立には検出できない。|METAの候補判定は幅allowlist退行を検出可能。実行predicate単独の検証には、整合する実割当またはcontroller mockで幅288・禁止型・aliasを個別に構成し、直前の正例と対にする。dstと各入力の部分重複、端点隣接、managed属性、照会失敗も追加対象。負例のためにkernelを起動する必要はない。|不要。9件の枠を維持し、両モード独立検証を名乗る前に補強|
|Low　harness.cpp 33–53,330–334|GPU量子化rootはbackendのalloc_sizeが論理サイズを超え得る。後方guardは拡張領域の後ろ。値を使わない過読はcanaryを変化させず、論理末尾とguard間の書込みもこの比較の外。|データ比較は誤った出力と行間paddingの変更を検出。過読の証拠はbyte添字の静的証明。機械語のload幅を主張する場合は後のビルドで最終groupの生成命令を確認。|不要|

## 確認済み　decoder・経路

- CPU正本 `ggml/rocmfpx/rocmfpx.c:1053–1074` と `ggml/src/ggml-cuda/dequantize.cuh:12–14,32–49` を照合した。scaleは0–7でb/1024、8–126で(8+(b&7))×2^((b>>3)−11)、127–255で+0。code 0,4はいずれも+0、5–7はscaleゼロ時にも負号bitが立つ。値は有限で、非ゼロ積はF32で正確に表現可能。
- 型104、QK32、QR1、14 byte、align 1、scale位置12をstatic_assert。偶数jで同じ8要素groupの3 byteだけをLEで合成する。j=14のpairまで前半scale、j=16で後半へ移る。最後のpairはqs[9..11]とe[1]。幅160の第5blockは行内56–69 byteで完結する。73 byte pitchとoffset 73は自然なbyteアクセス。大きな整数型への未整列ポインタ変換はない。
- 固定ソースからdevice関数本体を一時抽出し、intrinsicを同幅memcpyに置換したC++ホスト版を独自に作成。256行×32、各半行に全8code、前後scaleをbと255−bとしてCPU codec出力と全8,192語bitwise一致。別途、固定SHAのC codecを-O2 -fno-fast-mathで共有ライブラリ化しfixtureの6 digestを再生成。3-X自体の出力数は128×32＝4,096。ホスト比較はHIP命令選択・fast-math適用・GPU出力の証明には使えない。
- README.md:23にROCmFPX donor `120141f1f9da0a82bb109135c82cd173107fac25`、参照箇所、MITとThe ggml authors、Carlo Pasquale等の帰属あり。固定main設計にもbounded readerの参照記録あり。今回のbyte配置はforkのCPU正本から導出できる。donor側全ファイルとの独立突合は未実施。
- getrows.cu:16–38,166–188,399–419,440–507。grid.y=1、thread tが2tと2t+1を担当する。幅32は16 thread、160は80 threadだけが有効で次の+256は範囲外。288ならt=0の次周とt=128が重なる。候補・実行predicateの幅32/160制限とdispatch内assertにより他幅は到達しない。F32制限もpredicateと型別分岐の両方。tensor入口は実ストレージ検査後private implへ、raw APIはFP3を拒否して既存型を同じimplへ渡す。内部sorted gather/scatter呼出し（ggml-cuda.cu:2958,3025）の署名・既存型dispatchは維持。
- IQ4_NLは256整列時superblock、非整列時32要素block、非整列pinned weightまたはそのviewの拒否を維持（getrows.cu:412–420、ggml-cuda.cu:6910以降）。FP3のcapture除外はWindows HIPで実計算GET_ROWSのsrc0型104に限定。互換検査を通ったgraphのみUIDを記録し、scheduler再分割は新UID（ggml-cuda.cu:3703–3717,3750–3759,5974–5979、ggml-backend.cpp:1512）。当該ノードを含むbackend graph全体でcapture再利用を失うため、性能差は将来の計測項目。

## 確認済み　storage・scheduler・モデル

- ggml-cuda.cu:3080–3189。正のint32内のshape、上位軸1、block単位・nb0、row pitch、複数行dstの密なstride、index本数とgrid積を検査。span=(rows−1)×pitch+row_bytesを除算で先に上限検査。単一行の未使用strideはアドレスに寄与しない。rootも検査し、offsetとspanを減算比較。weight viewは行内開始が14の倍数、親の有効行幅内で終了、複数行は親pitchと一致する。4の例は親289 byte、viewは73から216 byteで末端が一致する。I32 viewは4 byte境界、例では親36 byteの12–23 byte。
- 未割当はdataなしの候補照会だけ。0-byte dummyはbuft確認後、実行では拒否。CPU・ROCm_Hostはindex候補に限り許容、device実行は3 tensorとも同じ通常buft・context ordinal・実bufferを要求。親dataとbase、buffer終端overflow、親span、view.data＝親data＋offsetを照合。実アドレスのdstとw/idsの半開区間重複を拒否。wとidsは読取り専用。検査範囲はbackend bufferと申告された親shapeであり、任意に偽造したsuballocationの独立したサイズ台帳ではない。
- 通常device allocatorは統一メモリ設定をプロセス内で固定して使用（ggml-cuda.cu:168,206,1282）。有効時はhipMallocManaged失敗時の通常割当へのfallbackもあり、属性照会成功・Device型・isManaged偽・physical_device一致を要求。単一physicalかつ論理device 0/gfx1151制限。実機TheRockのinclude/hip/hip_runtime_api.h:250–269,3777でhipMemoryTypeDevice=2、Managed=3、hipPointerAttribute_tのtype/device/isManaged、const void*引数を直接確認。実割当で返る値は未測定。
- **CPU/pinned index viewのコピー後に元offsetを再適用する経路はない。** ggml-backend.cpp:1159–1165,1805–1832で異backend・非対応buftのsrcをggml_dup_tensor_layoutで複製し、node->src[j]を差替える。ggml.c:1995のdupはneと型から新規tensorを作り、layout helperはnbだけを追加コピー。コピー先view_src=null、view_offs=0。ggml-alloc.c:443,979–986で割当chunkのbuffer/dataが付く。元viewはggml-backend.cpp:2604–2613で親buffer・親data+12。2110–2159,2240以降でこのviewの有効bytesをコピーし、その後eval/compute。従って実行predicateが見るのはROCm0上の独立した12 byteのroot。実装SHAではintegrated=false固定（ggml-cuda.cu:412,7282）なのでROCm_Hostも汎用HIP対応buftにはならない。
- llama-arch.cpp:1210でPLE_NGRAM_EMBDはrepeating層のGET_ROWS。qwen4exp.cpp:135–148,229–238で16 headそれぞれの正の語彙数・I32範囲・実行数を検査してcreate_tensor。固定設計の対象は各K160、R=20,000,003〜20,000,171。llama-model-loader.cpp:1053–1057,1168–1191はI32[512]、F32[K,512]の未割当代表op、weightだけに0-byte dummyを付け、候補リストの最初の支持buftを選ぶ。R、70 byte実行幅とも範囲内。
- split PLEの実行はqwen4exp.cpp:1369,1428–1446。I32[16×T]のhead-major配列にhash % head_vocab_sizeを入れ、各headにoffset=4hTのI32[T] viewを渡す。結果F32[160,T]。R以上へのアクセスを防ぐのは上流の剰余・行数照合とfixtureの範囲検査であり、kernel自体にindex値検査はない。任意呼出し側も有効indexが前提。候補順、offload層数、既定のCPU input、割当済みdstにより配置は変わり得る。schedulerは配置済みdstを優先し、未配置ならweightのbackendを優先する（ggml-backend.cpp:1354–1410）。9ケースのdstは事前配置なので16個の実配置を立証しない。

## 9ケースと3Dへの引き継ぎ

hash A＝`0693cf78b3b6fa966ecad22937900dbd21e390c00acba198f35d80cb9ebdc24a`、B＝`07fcc077e308a91928559cd1d834a26ec0d4de4053d0cb4db85cb2c1a8d86f26`、C＝`6e5a0a0fae91e6bcfe5744e327ecd6149b30aacb64a59132541e29a1b1f307df`。offset/spanはbyte。index offsetは原本について記録する。

|ID（起動順）|経路・期待hash / reject kind|weight offset|index offset / span|split_copy|
|---|---|---:|---:|---:|
|3|ROCm0直接 A|0|0 / 12|0|
|3-X|ROCm0直接 B|0|0 / 512|0|
|4|ROCm0直接 C|73|0 / 12|0|
|4-V|ROCm0直接 C|73|12 / 12|0|
|S-FP3-ID-CPU|CPU→ROCm0 C|73|12 / 12|1|
|S-FP3-ID-PIN|ROCm_Host→ROCm0 C|73|12 / 12|1|
|N-FP3-META|metadata、候補と実行の拒否|—|—|—|
|N-FP3-BUF|buffers、実割当と模擬buftの拒否|—|—|—|
|S-FP3-PIN-REJECT|scheduler、CPU割当、dst=ROCm_Host|—|—|—|

- fixtures.py:44–126,147–196はCPU正本から選択行を生成し、finite、反復行、合成無効scaleと符号付きゼロを検証。GPUモードは全出力bytesの比較後にPASS。guard・行間paddingは0xa5、除外indexは−99、dstとコピー先事前値は0xff。harness.cpp:247–265,296–338は要求buftと実buftを照合し、dstの担当、元と異なるdevice copy、全4軸ne/nb、dispatch前後のindex bytesを検査。thread_localのop・launch各1、compute成功、結果読出しを組み合わせる。launchカウンタ単独はホストでの発行回数。
- METAは31/159/64/288、転置・型・stride・offset・overflow等の候補拒否。BUFはCPU/pinned実weight・view、dummyと非ゼロ実割当の差、buffer終端/不整合を検査。foreign/splitは0-byteでbuft同一性を模擬し、1を渡すdevice試験は対象device選別の検査に限る。実peer/splitの物理割当は未検証。PIN-REJECTはHIP buft/opとも0、CPUとも1、alloc_graph後CPUを確認してreturn。META/BUFもgraph_compute前にreturn。非数値3件の「allocation-only」表記は数値成功数に加算しない。
- 数値6件ではstdoutの単一 `PASS <ID> reference SHA256 <digest>` に対応するstderr `FP3_ROUTE` を要求。backend/weight/dstはROCm0、index始点・終点・split_copy・両offset・spanは表どおり、compute=ops=kernels=1。非数値は単一 `PASS <ID> allocation-only` と単一 `FP3_REJECT`。metadata/buffersはprobe=ROCm0、hip_op=0、schedulerはbackend=CPU、dst=ROCm_Host、hip_buft=hip_op=0、cpu_buft=cpu_op=alloc=1。全てcompute=ops=kernels=0。case情報の先頭行もstdoutに出るので、stdout全体が1行という判定は誤り。
- 派生元の事前参照検査（未固定版213–225）は旧PASS書式。新fixtureのreferenceは明示的な--codecを要し、出力はREFERENCE。数値6件のみで照合し、scheduler数値2件も含める。3Dではmanifest・runtime DLL・fixture・catalog・exportと環境を固定し、旧PINNEDファイルは保全。テストexportとカウンタはWindows HIPのテスト定義、CMakeLists.txt:146–150に隔離。通常ビルドにもFP3本体は入る。通常DLLにexportなし、テストDLLに意図したexportありをPEで確認する。
- 1 worker・1 case/child、60秒、PID+StartTime、state/report、異常時停止と未起動ケースのNOT RUN、再試行・自動再接続なしを引き継ぐ。各回前後の物理空き16 GiB以上、Commit/WDDM Dedicatedの前回・suite baselineからの増分4 GiB以内、重大イベント・残留子0を照合。4原ログはstdout、stderr、report.json、state.json。mockには上の指摘に加えID違い、offsetとspan交換、split_copy逆転、負例の非ゼロlaunch、不正hash、ログ欠落、PID再利用、時刻不一致、資源未回復、途中停止後の後続未実行を含める。

## 未確認事項・実機でのみ確認できる事項

controllerではSDK宣言と静的制御経路までを確認した。Windows HIP host/device両passのコンパイル・リンク、最適化後の命令・符号bit、実DLL export、実GPU bitwise、schedulerの実コピー、実pointer属性、実メモリ回復は各該当ゲートでの確認を要する。モデル16 headの実buft・実dispatch、fallback、capture除外の性能影響、製品回帰は9ケースの合否から推定できない。HIP-2の過去の実機成功はFP3についての実測には含めていない。

## 作業記録

開始は03:39:44 UTC。実機SSHは読取り2回（運用ルール、w66状態とSDKヘッダー）。追加承認0、並列エージェント0、実機configure・build・GPU実行0。探索では旧cloneでfetch完了前の短縮SHA解決、存在しない探索パス、文書展開前のglob、controller直下のGit照会に失敗し、確認には固定オブジェクトとcloneを使用した。複合shell内の探索・無一致を含む総失敗数は計測していない。CPU比較の失敗・再実行は0。モデル名と推論effortを独立に証明する実行メタデータは取得していない。
報告書初稿の保存は03:46:00 UTC（12:46:00 JST）。開始から6分16秒。
