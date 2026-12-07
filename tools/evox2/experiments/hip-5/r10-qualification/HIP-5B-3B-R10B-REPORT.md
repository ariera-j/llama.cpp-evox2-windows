# HIP-5B-3B-R10B 実機適格化

**HOLD。HIP-5C開始不可。** R10B-1の読取りとソース照合を実施し、GPU host候補が禁止されたWMIを呼ぶことを確認したため、GPU probeの起動前で停止した。R10B-2のうちSetupAPIによる機器確認は成立。現bootのGPU binding、予算・観測鮮度、probeの解放・回復、固定EXEによる数値検証と実効DLL確認は未成立。

## 固定入力と候補の照合

- GitHub main `3f935bb03cc61185d324e652bee805c72b84543c` とTree `2ff591759a3b48270097efaad5462db2c832f97c` を確認。実機cloneのHEADは `a8b8a6ffd4e74f50de9d9d9a1704c47f38c3f959` でstatus出力は空。規則・固定入力の基準には指定mainを使用した。
- R10A-R2 ZIP 212,622 B、0640、SHA-256 `e46f1558c7bab6a3cf7b0a9f2ee1cd1f87b18d2691aae6bb8b88c703b49c2af7`、内部308件。R10A-R1 ZIP 137,588 B、0640、SHA-256 `2a7802646561ad00d2207d41a72086281e5ef5dbd5065a6dcb81da84f8e410f6`、内部77件。両ZIPを作業領域に複写して外側のSHAを確認後、CRCと内部SHAを照合した。
- 固定mainに既存のR1内部差分、R10A-R1差分、R10A-R2差分を順に適用。R1の7ファイルとR2差分適用後の共有ファイルをアーカイブと照合した。R2最終stage-sourceの17件と監査用2件は実機のSHAと一致。レビュー用候補はR1のGPU hostと起動スクリプト、R2最終版のconnector・transport・監督、R9が固定したruntime表を組み合わせた。CPU専用ランチャー・fixture・合成GPU入力を含めていない。候補PowerShellのBOMと予約変数の不使用を確認した。 [照合ログ](evidence/provenance-check.txt) · [実機stage](evidence/remote-stage.txt)
- 実機の固定EXEは `C:\llama-build\automation\d53r9c\runtime\evox2-pp-a0.exe`、147,456 B、SHA-256 `7e8c7edd01d5311a84f617703a23bd56dcd2d6ef0a734baab6e897d25fc86758`。同ディレクトリの11 DLL・250 dataすべてのサイズとSHAが予定表に一致。R6 probe、隣接DLL 3本、WDDM補助EXE 2本も保存pinに一致。 [実機ハッシュ](evidence/runtime-probe-pins.txt)

## R10B-1 preflightとイベント

boot System 72183。空きRAM 24,222,531,584 B（22.56 GiB）、commit 10,215,600,128 B、上限137,060,225,024 B、余裕126,844,624,896 B（118.13 GiB）。開始床の各16 GiBを満たした。確認対象の競合プロセス、named event、旧root直下の競合ロック、更新待ちキーは0。wuauservはStopped。採取時にMoUsoCoreWorker、TiWorker、TrustedInstallerは不在。今回の操作者による更新状態・P-MODEの直前確認は未取得。保存済みMethod 2は21:20 JSTのPerformance。実際の起動直前ゲートは未成立。

新規予定root `C:\llama-build\automation\d53r10b-20261207` は未作成・不在。R2の `stage3\case-stall` にあるadmission/connection lock各1件は、期待HOLDの隔離済み証跡として保全。

前回のSystem 72387／Application 47440からSystem 0件・Application 2件。47441（16394、offline downlevel migration成功）、47442（16384、RulesEngineによるSoftware Protection service再起動予約）は、提供元・Level 4・技術メッセージを照合して個別処置した。TiWorker 47376とExplorer 47220／47274／47314／47401は同bootの既処置範囲。今回の差分に新規重大イベントやWERはなく、Report.werの追加読取りは不要だった。閉鎖監査の差分は0件、最終カーソル72387／47442。 [状態](evidence/preflight.json) · [原XML](evidence/event-delta.jsonl) · [メッセージ](evidence/event-messages.json) · [閉鎖監査](evidence/final-event-delta.jsonl)

## R10B-2・3 GPU binding、予算、停止・回復

固定済み非CIM SetupAPIとレジストリ経路でRadeon 8060S、ドライバー32.0.32029.2010、UMA 103,079,215,104 B、PCI bus 197・device 0・function 0、PCIROOT(0)を確認。SetupAPIのPCI機器とRDPのソフトウェアアダプターは区別できた。この確認でD3D12/HIPは初期化していない。 [現bootの読取り](evidence/setupapi.json)

GPU起動前に判明した条件は以下のとおり。

- R1のGPU hostは入力4,096文字。有界なconnectorの各stream 1 MiB、PowerShell起動時128 MiB、ready後の増加64 MiB、メモリ欠測1秒、元handleでの停止経路を含む。ただし有界なGPU host自体のWindows適格化は未実施。hostが呼ぶ標準 `Get-Evox2PModeMetadata` の直接経路はACPI-WMI Method 2を使用し、失敗時には既存タスクを起動する。候補のままでは今回のCIM/WMI禁止を満たせない。 [候補host](candidate-source/live/Read-PpGpuHost.ps1)
- R6のB2限定PASSは旧bootのpresence 32フレーム（区間最大262 ms、1秒鮮度）に適用。R6の旧boot単発probeではbinding・回復3点が成立。R7ではGPU hostの初回取得2,335 ms、PDH区間だけで1,120 ms。既存契約のGPU合成幅1,000 ms以下・鮮度4,500 ms未満を現bootで示す必要がある。R7の1回目は終了コード0・生成FILETIME一致でも、handle閉鎖直後のPID確認が未解決で反復はHOLDだった。 [固定3B計画](https://github.com/ariera-j/llama.cpp-evox2-windows/blob/3f935bb03cc61185d324e652bee805c72b84543c/tools/evox2/experiments/hip-5/live-adapter/HIP-5B-3B-WINDOWS-PLAN.md) · [累積記録](https://github.com/ariera-j/llama.cpp-evox2-windows/blob/3f935bb03cc61185d324e652bee805c72b84543c/docs/evox2/ROCMFP4-FAST-PLE16-HIP-5B-3-CUMULATIVE-20261207.md)
- connectorのprobe終了記録はexit codeとPID中心で、元handleの明示閉鎖とsignal・生成FILETIME・親PID・同一個体の残留を一組で証明しない。R2実証の複製handleはPP監督が所有するworker向け。監督消失が複製前に起きる場合と監督／connectorの同時応答不能は未実証。この候補で起動したGPU子について独立停止を実証済みと扱えない。限定runの開始には、単発probeの停止経路と失敗時の終端を先に確定する必要がある。
- 反復probeは既存計画で別の明示承認が必要。GPU host適格化と現bootの単発・回復が未成立のため、この経路の反復承認用入力は確定していない。

現bootのDXGI LUID、WDDM/SetupAPI/HIP同一性、gfx1151のHIP確認、DXGI予算・使用量・HIP free、GPU観測鮮度、停止・残留・回復3点は未測定。単発probe、WDDM補助EXE、明示割当、GPU故障注入はいずれも0回。

## R10B-4 PP-A0とHIP-5C

既存3C計画の初回候補は `small-2-valid`。R9 EXEの予定引数は `run verify small-valid 2 32 2048 0 1 0 0 0 2147483648 2147483648 <RUN_ID> 1 <固定runtimeのggml-hip.dll絶対パス> <新規worker出力絶対パス>`。これは未承認の起動案で、実行用capsuleや承認SHAを発行していない。既存監督のwall上限60,000 ms。seed 1、W [640,2560,32,1]、X [640,10,2,1]、Y [2560,10,2,1]、1 op。既存CPU planのdevice 504,684,960 B、host 202,461,096 B、合計charge 707,146,056 B。device内のarena 28,113,152 B、pool 64 MiB、BLAS 256 MiB、device/host runtime reserve各128 MiBは計画値。引数の各2 GiBは設定上限。DXGI budget−usageとHIP freeにdevice要求量をそれぞれ照合する。 [既存plan](reference/small-valid.plan.json)

W指紋 `35128e495ef34fd5`、X `2680c16aa77aa2c2`。全51,200点が有限かつFP64参照との差の絶対値が `1e-7 + γ(2K) Σ|wᵢxᵢ|` 以下、失敗0を要求する。実効DLLはworkerのPID・生成FILETIMEに結び付け、validate以降・teardown前に、GGML/HIP/BLASと必須閉包の絶対パスを取得・pin照合する。静的runtime照合は完了。実際の起動、ロード、数値、フェーズ、wall、監督メモリ、handle、残留、回復の結果はすべて未取得。

共有監督にはCPU検証で使ったsystem commit増分512 MiBとworker Private/Working Set増分64 MiBが残っている。実GPU経路を起動する前にこの2か所を管理側の監視から分離し、計画済みのGPU・host割当と実機の回復契約を適用する必要がある。GPU予算としてこれらのCPU値を採用していない。レビュー用候補にcapsule・承認設定を入れていない。今回のコード変更・Windows配置・新規回帰は0件。R2のCPU試験、既存回帰、ビルド、静的ABIを再実行していない。

再開時は、禁止経路を使わないP-MODE・GPU hostの確認、既存鮮度条件を満たすPDH収集、所有個体のSTOP／回復、確定した予算と承認を揃え、単発probeから閉じる。その後、最小fixtureの実行・実効DLL・数値と完全回復を確認する。HIP-5Cは別判定後に、同じ監督・DLL閉包で `balanced512-fixed`（T=1024、E=512）の単独プロセスを一件、warmup 0／samples 1（cold、steady、検証replay各1 op）に絞る案を既存handoffに従って推奨する。使用予定の計測経路と予算は、この限定構成について別途レビューする。今回の実行許可は0件。

BACKLOG候補は、監督とconnectorの同時停止に備えた子の隔離、複製前の監督喪失、短命workerの実効DLL証跡欠測対策、GPU hostの収集経路の適格化。GPU検証、EXE再ビルド・再配置、Windows設定変更、HIP-5C、GitHub pushは各0件。

## 取得コマンドの修正

初回のリモートハッシュ照会は引用符がシェルで失われ、PowerShellが構文段階で拒否した。適切に引用した読取りで再取得した。SetupAPIの初回呼出しは既定の起動ポリシーで拒否され、運用ランブック指定のプロセス単位 `-ExecutionPolicy RemoteSigned` を追加して取得した。失敗時のstderrも保全した。 [取得記録](COMMANDS.md)
