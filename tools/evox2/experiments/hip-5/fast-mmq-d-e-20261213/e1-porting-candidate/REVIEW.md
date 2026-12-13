# HIP-5C-2C-E-1　案A・審査用候補

正式採用保留。運用者の今回の指示でE-0の品質確定前に隔離候補のみ作成。実機接続、Windowsビルド、GPU実行、push、製品枝・main・rules-mainの更新なし。上流更新なし。

## 入力と復元

E-0 ZIP SHA-256 319bad56fac811788ad59a7fdbbf9cddeb75ee4b2c006364ffad76584810e7bd と内部SHA256SUMS一致。公開Gitから固定オブジェクトを読み取り、運用文書は7c78766d708a57a5067298755237df86b663bd30を参照。3基準のTreeはE-0と一致。

- 製品 a650d641ee99198543697e1e3913c593059721f7 / f4128aceb1c21881f8cb2ad1db07de11fad789c1
- HIP-2/3 ce6ce3646d7da98b028447b8f42697c78f26f897 / 1328d4e0afec26d294c5d0db3c3830efc5efaf47
- MMQ c161aacf586d6c122795d955f48e7211e15bff12 / 971522d7522d5081dec6ebbcffef4599229b95a6

製品基準を持つ隔離cloneで git bundle verify と git fetch <bundle絶対パス> refs/heads/port-e1 を実施し、FETCH_HEAD と Tree を commits.txt のP4に照合する。基準のみの別cloneで復元一致を確認済み。パッチは別worktreeに番号順に git apply --check と git apply --index で適用し、毎回 git write-tree がP1〜P4の対応Treeと一致。SHA保存にはbundleを使う。再コミットだけでは監査試験が参照する元P3オブジェクトが欠ける場合がある。

## 差分と計装

changes.txt は各コミットの増減、blobs.txt は累積blob、product.diff は製品との差、experiment.diff は実験版からのggml差分。E-0の10ファイルという総数記述に対し、TSV先頭11パスが実対象（CUDA 8、HIP 1、監査2）。全25差分と除外対象を照合。予定外変更なし。CPU、Vulkan、モデル、共通処理、既存codec、mmq.cu、mmid.cu、quantize.cuは無変更。IQ4_NL分岐の変更なし。各段階と累積のdiff --check成功、候補status空。

check.pyは候補ルートから外部に置いた本ファイル群のパスを指定してpython3で実行する。static.log参照。P2までの6ファイルと最終8ファイルをそれぞれ固定基点に照合。テスト条件内、空行、空になったHIP条件を除いて行単位一致。ggml-cuda.cuの6ブロック（転送2個を別計上）、getrows.cuの3個、getrows.cuhの1個を除去。ホストIDのテスト限定assertも対象。getrows.cuhは宣言後の空行も除き+9行。hipGetLastErrorのクリアを保持。実行時同値性は未測定。

P3は2ファイル完全一致、フック5行、Windows専用6行。対象翻訳単位のみ高速数学無効、積和縮約無効、除算平方根丸め指定を保持。Windows HIPのFAST MUL_MAT_ID限定。GGML_HIP_FAST_PP_MMQ の文字列1のみ有効、ログだけでは無効。16〜2048 tokens、gfx1151、単一デバイス、warp 32、形状・格納・精度等を検査。強制BLAS、統合メモリ設定、対象外ではfalseで既存host staging・通常経路へ戻る。TG直接dotなし。

## P4とGate 0

固定監査基準 f5e6915c28f10330885fcb9243a93ae98d3115ab に限り ggml/src/CMakeLists.txt の cfdb9a0ac0fe698592cf448657fc81bf7d247cdc と ggml/src/ggml-hip/CMakeLists.txt の b34b2a4239ec9978c004e62b021c9c221c034336 をパスと実blobの完全一致で扱う。後者は期待値と一致。実験版のハーネス例外3種なし。未追跡検査維持。候補実ツリーで Assert-Evox2DependencyInputs 成功。BOM・予約変数検査成功。

Linux PowerShell 7.4.22のtests.logとbase-tests.logを比較。DependencyInputs成功。製品blob通過、別基準、contract改変、未審査追加、未追跡化、削除の拒否を確認。RuntimeDependenciesはWindows形式のMSVCP140.dllパス検証でMismatch、VulkanCpuAllVariantsはAdd-TypeのConsoleApplication非対応。両方とも製品基準でも同じ失敗。Gate 0未完了。Windows PowerShell 5.1で全3本を再試験すること。
