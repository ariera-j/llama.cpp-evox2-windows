# HIP-3B-1 レビュー反映とHIP-3C／3D引き継ぎ

HIP-3Cビルド対象は **`dfc49b218c97d978256507f23acf8c9f8032a5b2`**。親はHIP-3A `3febb7e8929c60703a839a5f38aece85250a560d`。実機 `C:\llama-build\automation\w66` の `codex/b12651-rocmfp4-hip3a-20261129` に追加pushし、HEAD、追跡先、GitHub ref、クリーンなworktreeを照合した。

[差分](https://github.com/ariera-j/llama.cpp-evox2-windows/commit/dfc49b218c97d978256507f23acf8c9f8032a5b2) は2ファイル、127追加・27削除。HIP-2最終SHA `04962bb45a0a933245404ae76311e7e4ee11e67d` からは9ファイル、917追加・3削除。HIP-2、ROCM-002、汎用kernel、scheduler、supports_buft、loader、decoder、FP3 capture除外、integrated=falseを維持した。

## 採用した修正と検査結果

- **ggml-cuda.cu**。通常device buftでも統一メモリ設定時に行う `hipPointerGetAttributes` の戻り値を明示的に取得する。API失敗は `hipGetLastError` でエラー状態をクリアしてfalse。API成功後のmanaged、非device、別device属性の拒否ではクリアしない。既存allocatorのエラー処理規約に合わせ、実機TheRockヘッダーで両APIの宣言を確認した。現行通常構成ではこの属性照会分岐を使用しない。実機で再現した障害ではなく、実機の戻り値・エラー状態は未検証。
- **tools/evox2/hip3a/harness.cpp**。既存N-FP3-BUFの内部で同じpredicateを候補・実行モードの両方から検査する。アドレスはchecked uintptr_tで構成し、不正なmetadataを参照して実データを読み書きしない。元のtensorをローカルコピーで保全し、対照で支持trueへ戻ることを確認する。GPU dispatchは行わず、計器0をassertする設計。

| 拒否条件 | 正常対照と拒否理由の分離 | controller |
|---|---|---|
| 重み・index・dstの割当末端1 byte超過 | 同一のshapeとポインタで末端一致を受理し、buffer記述子だけを1 byte短くする。重みとindexのviewは親+offsetのまま。indexは4 byte整列を保持。サイズを戻して受理。 | actual harness本体をhost allocator付きmockで確認。範囲検査を外して退行を検出。 |
| K=288、64 | 十分な通常buffer範囲を持つ別々のweight・dst領域に、幅ごとの正しい型・stride・2D shapeを作る。K=160を受理。 | 実行predicateの幅allowlistを外すとK=288で失敗。 |
| F16 dst | 同じK=160と十分な割当を使用し、F16として正しい2 byte strideとshapeで拒否。F32へ戻すと受理。 | mockで拒否。F16では独立したF32向けstorage検査も落ちるため、型分岐単独の退行を検出する証明にはならない。 |
| view.dataずれ、親とviewのbuffer不一致、nested view、buffer終端overflow | 各編集を別々に適用し、元の有効なviewまたはdstへ戻して受理。buffer終端overflowはコピーした記述子のみで再現。 | mockで確認。 |
| dst対weight、dst対indexの同じ先頭・4 byte部分重複 | 片方の入力viewと出力を十分な共通buffer内に置き、他方の入力は独立。重複しない隣接・離隔は両方受理。 | 各alias検査を単独で無効化し、それぞれ退行を検出。 |
| managed属性、API失敗 | mockの通常Device属性を受理。managed属性成功ではクリア0、API失敗では両判定から各1回クリアして拒否。復旧後に受理。 | エラークリアだけを外して退行を検出。実機設定は維持。 |

ASan/UBSan付きホストmock、C++のHIP stub構文検査、Python構文検査、8,192出力のCPU codec比較、[数値6件の同一参照SHA-256](B12651-ROCMFP4-HIP3A-IMPLEMENTATION-20261129.md)、9ケースのID・順序、実装差分と累積差分の `git diff --check` を確認した。故障注入5種は一時mockに限定した。ハーネスの実割当・scheduler・GPUでの結果はWindows HIPビルド後の確認事項。

## HIP-3Cと残る検証

別承認後、固定SHAを使い新規build先でTheRock/gfx1151のWindows HIPビルド、manifest・DLL hash、通常DLLにテストexportがなくテストDLLに意図したexportがあること、catalog・CPU参照を確認する。今回の実機HIP API呼出し、GPU allocation／kernel、モデルロード、推論、ベンチマークは0。実機数値と配置、全16 headの実配置、製品回帰、配布時のdonor NOTICE・THIRD_PARTY_NOTICES.mdの確認を残す。

guard一致は論理末尾の過読を検出せず、量子化Allocatorの拡張領域内への書込みを完全には検出しない。byte添字の証明と、必要に応じてビルド後のロード命令確認を用いる。偶数jと実行幅の現行契約は維持する。FP3 capture除外はscheduler分割後のbackend graph単位で性能影響を評価する。将来のintegrated=trueとpinned index配置は独立工程とする。カウンタは1プロセス1ケースのまま。

## HIP-3D監督ツールの合否契約

旧HIP-2E-4の固定版・未固定版・mock・結果を保全する。未固定版とmockから新しい派生版を作り、実験SHA・build・DLL・fixture・catalogを固定する。対象は順序込みで `3`、`3-X`、`4`、`4-V`、`S-FP3-ID-CPU`、`S-FP3-ID-PIN`、`N-FP3-META`、`N-FP3-BUF`、`S-FP3-PIN-REJECT`。空・部分・重複・順違いのcatalogは拒否する。事前監査のみの成功は別状態とする。部分実行とログ回収省略では総合PASSにしない。数値6/6と非数値3/3を別に記録し、36原ログの完全回収・全照合を総合PASSの必須条件とする。

- `reference` の `REFERENCE` と実行の `PASS` を区別する。stdout内の期待PASS行は1本。重複・矛盾・他caseのPASSを拒否する。stdoutにはcatalog行も許容する。
- 数値ケースは `FP3_ROUTE` 1本・`FP3_REJECT` 0本。全件 backend/weight/dstはROCm0。weight offset、index offset、index span、split_copyは順に `(0,0,12,0)`、`(0,0,512,0)`、`(73,0,12,0)`、`(73,12,12,0)`、`(73,12,12,1)`、`(73,12,12,1)`。index元は最初の4件がROCm0、次がCPU、最後がROCm_Host。compute/ops/kernelsは各1。
- 非数値は `FP3_REJECT` 1本・`FP3_ROUTE` 0本、compute/ops/kernels各0。metadata/buffersは `probe=ROCm0 hip_op=0`。schedulerは `backend=CPU dst=ROCm_Host hip_buft=0 hip_op=0 cpu_buft=1 cpu_op=1 alloc=1`。各ケースの診断キー・値を完全照合する。
- 遠隔側で確定したstdout、stderr、report.json、state.jsonの生バイトSHA-256を取得し、受信側の生バイトと全件照合する。回収reportは同じ合否判定器に再投入し、ファイル欠落、重複、hash不一致、内容不一致を拒否する。
- 1 worker、1プロセス1ケース、ROCm0限定、各60秒、PID/StartTime、事前監査、ケース間回復、逐次summary、異常時即停止、自動再試行・自動再接続なし。物理空きは前後16 GiB以上、CommitとWDDM Dedicatedの回復差は各4 GiB以内、新規重大イベントと残留プロセスは0。既存の監督条件を引き継ぎ、Codex側の厳密なSSH認証・ホスト鍵確認を使用する。
