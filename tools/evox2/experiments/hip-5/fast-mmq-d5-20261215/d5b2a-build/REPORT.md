# HIP-5C-2C-D5B-2A Windowsビルド・数値回帰準備

**ビルドと手動準備 PASS。GPU数値・性能は未測定。** 実行は MANUAL.md から1件ずつ。手動実行時の入場判定は別途必要。FAST MMQ正式採用HOLD、既定OFF。PPL +0.1151% PASS は修正前のみ。MH-Hard再現的退行4件未解消。MTP ON、製品移植、製品累積回帰、pushは未実施。

## 入力と事前確認

- GitHub main f271c8b はD4保存後のQwen4計画2ファイルを保持。運用文書の差分なし。実機専用cloneの元HEAD a8b8a6f は切替なし。D5AとD5B-1のSHA-256、CRC、全MANIFEST、SHA256SUMS検証済み。D5B-1のfixed_commitとfixed_treeに文字列 %09 があり、今回のTSVで実タブに修正。原本不変。bundleを両側で検証し、Gitオブジェクトから親、commit、Tree、変更1ファイルとblobを確認。
- 実機は起動点検情報と別に20:23 JSTに再観測。Boot 75900、26300.10253、32.0.32029.2010、UMA 103079215104 B、LUID d65a、Performance、空き26.25 GiB、commit余裕119.56 GiB、対象競合なし、CBS/WU再起動要求なし。System 76073 / Application 50772。起動後WERのLiveKernelEvent 99件とBlueScreen 15件は過去ダンプ名（wer.txt）。他はAppTermFailureEvent 3件、crashpad_log 2件。今回新しいGPU障害と判定する根拠なし。ビルド後差分はSecurity-SPP情報2件のみ、既存イベント監査safety_hold 0。pre.log参照。
- 更新・転送関連プロセスの走査で該当なし。BITS Operational直近は19:14:52、wuauserv停止、DoSvc稼働。SSHのGet-BitsTransferは非対応、Delivery OptimizationのCIM照会は権限不足。全ユーザーの転送停止は未証明。運用者が手動で確認できるまで計測保留。権限変更なし。

## Windowsビルド

専用cloneにgit bundle unbundle後、新規 experiment/d5b2a-20261215、C:\llama-build\automation\w72 を登録。w71とw72は終了時clean。既存runtime・製品ブランチ・d4aには書き込んでいない。実行コマンドはbuild内の各result.json。Invoke-CodexBuild.ps1でWorktree、完全SHA、Offline、PreflightOnlyを先行し、成功後PreflightOnlyのみ外してReleaseビルド。453.746秒、exit 0、TheRock 10.0.0、AMD clang 23.0.0git、VS2022 x64、Ninja Multi-Config、BoringSSL固定キャッシュ、gfx1151、強制BLAS無効。既知の登録worktree Git index警告、missing-prototype等あり。BuildIdentity Verified。標準のCLI --version と --list-devices 成功。backend-op、GPU数値ケース、モデル推論は起動せず。

- runtime は C:\llama-build\automation\w72\build-r-d5b2\bin\Release。build/evox2-build.json と artifact-inventory.csv に固定。CLI、bench、serverのruntime依存検証成功、SDK DLL 8本とrocBLAS/hipBLASLtデータ2系統を照合。全ログ原本は C:\llama-build\_logs\codex のresult.json記載先。大きなstdoutはローカル作業先logsにも保存し、ZIPにはハッシュ、警告抜粋、状態・PID・CPU・メモリ等を収録。
- 旧ホストはw71の絶対パスとDLLハッシュを埋め込むためD-2Fソースを再利用して分離ビルド。両import libは旧版とSHA一致。ヘッダ差分なし。x64、ggml/ggml-base遅延ロード、CRTと依存DLLを静的に検査。ggml-hipは新ハッシュに固定。実ロード・censusは後続。旧監査情報を変更せず、専用audit下に新規作成。追加OS DLLは毎回要確認。
- 手動配置先 C:\llama-build\automation\d5b2a。転送時SHA照合、Windows PowerShell 5.1構文検査、Preflight、f1-tiny-check の -DryRun 成功。子17変数、起動前検査まで。CPUモデル6件とパーサ試験PASS。実GPUの動作、denormal処理、手動実行者の環境・権限は未確認。実機のEXEやDLLはZIPに含めず、実機上の固定ファイルを使用する。

## 静的比較

C-3-R1保存済みw71とw72のHIP 151コンパイルコマンドはパス正規化後全一致。対象TUのみ -fno-fast-math -ffp-contract=off -fhip-fp32-correctly-rounded-divide-sqrt。denormal指定の追加なし。実効FTZは未確定。新ELFはリンク済みggml-hip.dllのoffset 24053760で一致。

|対象|w71|w72|
|---|---|---|
|量子化 wave / VGPR / SGPR / spill / LDS B|32 / 39 / 35 / 0 / 0|同じ|
|量子化 静的命令行 / branch含む命令 / s_trap|648 / 43 / 3|631 / 40 / 2|
|量子化 v_div_fixup_f32|2|2|
|GEMM wave / VGPR / SGPR / VGPR spill / LDS B|32 / 256 / 29 / 3 / 24192|同じ|
|GEMM WMMA / 静的命令行|32 / 1086|同じ|

isa/で python3 compare.py を実行。ELF関数シンボル範囲のアドレス付き逆アセンブル行を集計。動的実行数や速度は推定しない。groupとsentinelの集計もisa.txtに記録。詳細な期待値・判定はCASES.md、性能比較条件はPP.md。
