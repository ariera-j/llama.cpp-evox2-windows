# HIP-5B-3B-R9

**PP-A0独立EXEのビルドと静的検査はPASS。** 実機配置先は `C:\llama-build\automation\d53r9c\runtime\evox2-pp-a0.exe`。147,456 B、SHA-256 `7e8c7edd01d5311a84f617703a23bd56dcd2d6ef0a734baab6e897d25fc86758`。回収したEXEは実機と同じサイズ・ハッシュ。 [原マニフェスト](PP-A0-BUILD-MANIFEST.json) · [回収EXE](evidence/evox2-pp-a0.exe)

| 工程 | 判定 | 結果 |
|---|---|---|
| 基準と入力 | PASS | GitHubの指定3 ref、R8 ZIP、内部233件のSHA-256。ビルド入力18ファイルのSCP前後SHA一致 |
| 回復 | PASS | 同一boot、Performance／Method 2、残留・named event・lockなし。運用者による47202の履歴確定後、新規イベント0件とGPUメモリ回復3点を再確認 |
| ABI・runtime | PASS（静的） | h3n DLL 11・data 250、固定ヘッダ3・import lib 2のpin照合。条件一致によりR8の39 APIの判定を再利用 |
| dry-run | PASS | exit 0、1,498.6838 ms。x64 MSVC target、動的CRT、SDK 10.0.26100.0、LLD、固定ソース・ライブラリ、出力先を確認 |
| コンパイル・リンク | PASS | exit 0、6,070.7946 ms。既存GPUソースの `std::getenv` 非推奨警告5件 |
| PE・import・依存 | PASS | dumpbinとcontroller側objdumpでPE32+ x64と依存14件を照合。直接importの主な項目はggml、ggml-base、bcrypt、MSVC CRT/UCRT。HIPの直接importなし |

## 回復確認

boot FILETIME `134409943465000000`、System RecordID 71899。初回2件は過去のPID番号にsmartscreen、sshdが割り当てられていたためHOLD。両方の原記録を保持し、最終stageは過去の実行イメージ、既知のCreation FILETIME、従来の非CIM readerを用いて残留を確認した。R8のPID 5404、10508は不在。 [初回](evidence/Preflight/decision.json) · [2回目](evidence/stage-b/Preflight/decision.json) · [最終preflight](evidence/stage-c/Preflight/decision.json)

初回回復監査ではApplication 47202（Windows Error Reporting / `RADAR_PRE_LEAK_64` / `powershell.exe`）を既存分類でHOLDとした。記録時刻はR8ビルド停止中の22:42:46 JST、原イベントには対象PIDがない。運用者がこの1件を確認済みのR8履歴として扱うことを承認した。元のHOLDとイベント原文を保持し、System 72159／Application 47208からの新規差分0件を確認した。 [初回回復判定](evidence/Recovery/decision.json) · [原イベント](evidence/Recovery/event-raw.json) · [運用者判断](evidence/wer-review.json) · [承認後の回復確認](evidence/Recovery-Approved/decision.json)

DXGI LUID `luid_0x00000000_0x0000d86c` とPDHを使用。Dedicated／Sharedは3点とも394,936,320／66,453,504 Bで、R7基準との差は+22,286,336／+327,680 B。RAM・commit余裕は各16 GiB以上。HIP初期化と新規GPU probeは各0回。 [回復サンプル](evidence/Recovery-Approved/decision.json)

## ビルド範囲

R8の症状を起こした可能性があるPowerShell ABI正規表現を削除した。停止原因は未確定。R9は固定入力と261 runtime項目を照合し、保存済みABI判定を利用した。各処理の開始・終了、コンパイラのPID・Creation FILETIME・終了値、原stdout/stderrを実機に保存した。 [簡素化したスクリプト](stage/build.ps1) · [R8との差分](BUILD-R8-TO-R9.diff) · [工程マーカー](evidence/Build/markers.jsonl) · [runtime pins](evidence/Build/runtime-pins.tsv)

[Dry-run原ログ](evidence/Build/compile-dryrun.stderr) · [コンパイラ原ログ](evidence/Build/compile.stderr) · [PE headers](evidence/Build/exe-headers.stdout) · [imports](evidence/Build/exe-imports.stdout) · [dependents](evidence/Build/exe-dependents.stdout) · [controller静的照合](evidence/controller-pe-imports.txt)

OpenMP DLLの実効解決先とworkerの実効module観測は未検証。PP-A0起動、GPU演算、明示GPU割当、モデルロード、製品・h3n再ビルド、既存worktreeへの書込み、GitHub書込みは各0回。ビルドと静的検査の完了で停止した。 [コマンドと回数](COMMANDS.md)
