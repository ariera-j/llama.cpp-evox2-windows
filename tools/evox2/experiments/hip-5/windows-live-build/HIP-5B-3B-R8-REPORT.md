# HIP-5B-3B-R8

**実機回復PASS。B5は静的pinとABI照合まで完了。B6はdry-run前のタイムアウトでHOLD。** タイムアウト後の読取り監査でビルド用PowerShellの生存を確認したため、WindowsのCPU対照、host温間観測、B3-2、B4は開始していない。

| 工程 | 判定 | 確認内容 |
|---|---|---|
| R7／基準 | PASS | R7 ZIP、SHA256SUMS自身、内部104件、GitHub固定3 refを照合 |
| 回復 | PASS | 非CIM preflight、現boot、Performance、RAM・commit、残留・イベント・lock、DXGI/PDH回復3点 |
| B5 | 静的照合済み・残項目あり | h3n DLL 11、data 250、header 3、import lib 2、ggml API 39件、dynamic ggml_backend_init を照合。実効DLL探索とworker module観測は保留 |
| B6 | HOLD | SSH期限230秒。回収済みの最終ファイルはDLL依存検査で、-###、compile、linkのログと独立EXEは存在しなかった |
| release限定修正 | モックPASS | 6件。Windowsの無害CPU子対照はSKIP |
| host timing・B3-2・B4 | SKIP | Windows測定・GPU probe・CPU workerは0回 |

## 実機回復

boot FILETIME 134409943465000000（System RecordID 71899）、Performance / Method 2。最初のstageのpreflightはR5のobserverに使われたPID番号8268で現在の conhost を検出してHOLD。初回の取得ではCreation FILETIMEを記録していない。R5で保存したobserverのCreation FILETIMEまで照合する新規stageを用い、再確認時はPID 8268は不在で、native readerも残留なしと判定した。 [初回原判定](evidence/Preflight/decision.json) · [2回目原判定](evidence/stage-b/Preflight/decision.json)

同一adapter luid_0x00000000_0x0000d86c のPDH Dedicated／Sharedは全3点で372,649,984／60,825,600 B。R7基準は372,649,984／66,125,824 B。回復観測は約1.661、5.687、9.702秒。空きRAMの最小は27,509,633,024 B、commit余裕の最小は128,844,865,536 B。対象プロセス、named event、lock、System/Application差分は0件。HIPを初期化せず、DXGI列挙とPDHで確認した。 [回復記録](evidence/Recovery/decision.json) · [イベント](evidence/Recovery/event-raw.json)

## B5とB6

通常h3nの261ファイルは両出力先でコピー元・先が固定ハッシュと一致。固定ヘッダ3本はサイズ・SHA-256と累積実装のGit blob、import lib 2本とh3n build manifestはHIP-4B-2のpinを照合した。回収したdumpbin原ログをcontrollerで解析し、39 APIすべてが同じDLL exportとimport libに存在することを確認した。依存一覧にMSVC動的CRT/UCRTと、ggml-base.dll の libomp140.x86_64.dll が含まれる。OpenMP DLLの実効解決先とworker moduleは未確認。 [ビルドマニフェスト](PP-A0-BUILD-MANIFEST.json) · [runtimeピン](evidence/Build-final/runtime-pins.tsv) · [静的ABI照合](evidence/static-b5-audit.json)

初回ビルド準備はWindows SDKの探索パス比較で終了値23。既存SDK内の bcrypt.lib の絶対パスを指定し、別の出力先で準備を再実施した。2回目はdumpbin依存ログを保存した後、-###の原ログを作る前にSSHの期限へ到達した。リモートの終了値は不明。13:46:32 UTCの非CIM再スナップショットで、ビルド用PowerShell PID 5404・Creation FILETIME 134410381228701617 の生存と再列挙を確認した。clang、linker、probeは0件、独立EXEも不在だった。ABI集計からdry-runに入るまでの停止箇所は確定していない。 [初回ビルド原判定](evidence/Build/decision.json) · [SSHタイムアウト](evidence/build-final.json) · [リモート状態](evidence/build-status.stdout)

再開前に当該ビルド用PowerShellの終了を確定する。次の最小修正案は、回収済みdumpbinログを一度だけ読み取り、行単位で作ったシンボル集合を照合に使うこと。段階ごとの開始・終了・PID・FILETIMEを先に出力し、新規先でdry-runから進める。今回の静的照合で使用した解析コードを同梱した。 [回収ログの解析](static-b5-audit.py)

PP-A0起動、GPU演算・割当、HIP probe、製品・DLL再ビルド、GitHub書込み、ACL等の変更は各0件。旧HOLDとR8のHOLD原証跡を保持した。 [観測の残作業](GPU-OBSERVATION-PENDING.md) · [コマンドと回数](COMMANDS.md)
