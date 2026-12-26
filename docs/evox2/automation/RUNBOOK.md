# Vulkan / ROCm 自動ビルド運用

運用範囲は [エージェントルール](AGENT-RULES.md)、ツールの固定値は [EVO-X2 環境](EVOX2-ENVIRONMENT.md)、現行状態の入口は [STATUS.md](../STATUS.md)（`automation/` の安全規則には優先しない）を参照する。ラッパーの構文、キャッシュ形式、マニフェストの正本は [ビルドラッパー README](../../../tools/evox2/build/README.md) と各ビルドガイド ([Vulkan](../BUILD-VULKAN-WINDOWS.md)、[ROCm](../BUILD-ROCM-WINDOWS.md))。

このランブックと標準ビルドツールの正本は GitHub の `main`。b12651 のコマンドは現行製品ブランチなど、レビュー済みの b12651 系ソースを選んだ専用 clone で実行する。実行前に製品ソースの SHA とラッパーの引数を照合する。 [標準ツールの採用元と実ビルド検証](BUILD-INTEGRATION.md)

性能計測は main の標準ツールを使用する。単独の条件は Measure、複数条件は Matrix で `-PlanOnly` の展開を先に確認する。通常は監視2秒＋ADLX 2,000 ms、詳細診断は250 msから始める。設定の意味と採用条件は [BENCHMARK-RULES.md](BENCHMARK-RULES.md) を参照する。また、共通ツールに未反映の個別回避（`LOCAL_FIX_ONLY` 10件）や未解決課題（全42件: `OPEN=15`, `PARTIALLY_RESOLVED=15`, `LOCAL_FIX_ONLY=10`, `RESOLVED=0`, `NOT_VERIFIED=2`）の境界は [計測・監視 BACKLOG](../BENCHMARK-AND-MONITORING-BACKLOG-20261206.md) を確認する。

## 実行順序

1. Git のブランチ、HEAD、作業ツリーを記録する。承認済みのビルド先を明示し、Vulkan と ROCm で分ける。成功済みの出力を保持する場合は新しい専用ディレクトリを使う。VS2022 x64 とバックエンドの SDK を同一 PowerShell 5.1 プロセスに準備する。
2. 対象ソースの要求版を確認し、Codex 専用キャッシュ `C:\llama-build\automation\_deps` を検証する。レビュー済み b12651 の Codex ラッパーは、通常ビルドと ConfigureOnly で公式 BoringSSL / LLVM OpenMP の不足分を取得できる。BoringSSL はタグ・HEAD・固定 SHA・取得元・作業ツリーを照合し、OpenMP は配布ファイルとライセンスの upstream SHA-256、および展開済みの必要ファイルを検証する。一時領域で準備して検証後に公開し、同じ依存に対する並行取得はロックで直列化する。破損キャッシュ、取得失敗、未レビューの upstream 入力は configure 前に停止する。
3. 既存の `Build-Vulkan.ps1` または `Build-ROCm.ps1` に専用 `-BuildDir`、`-DependencyCacheRoot`、`-Parallel 4` を渡す。Vulkan は確認済みの `-CMakeExe`、`-VulkanSdk`、`-LlvmBin` を指定する。ROCm は TheRock を有効化済みの環境で `-ExpectedRocmSdkVersion '10.0.0'` と `-AmdGpuTarget gfx1151` を指定する。
4. `-ConfigureOnly` と `-ExtraCMakeArgs @('-DLLAMA_BUILD_UI=OFF', '-DLLAMA_USE_PREBUILT_UI=OFF')` で再現する。終了コード `0` とキャッシュ上の UI 両フラグ `OFF`、選択されたコンパイラ、SDK、依存の出所を確認する。ROCm の場合は `GGML_HIP=ON` と `AMDGPU_TARGETS=gfx1151` も確認する。
5. 同じ PowerShell とビルド先で `-BuildOnly` を実行する。このモードは既存 CMake キャッシュを使ってメタデータを更新し、configure と生成を再実行する。更新後も UI が `OFF` で、UI 取得処理がログに現れていないことを確認する。
6. `bin\Release\llama-cli.exe --version` と `--list-devices` がともに `0` で終了し、期待するバックエンドで Radeon 8060S が出ることを確認する。`bin\Release\evox2-build.json` の `BuildIdentity.Status=Verified`、ソースと実行ファイルのコミット、実際の CMake・コンパイラ・SDK、スモーク結果を確認する。ROCm の場合は TheRock コピー元と DLL の SHA-256、rocBLAS/hipBLASLt データツリーのダイジェスト、および `gfx1151` データを確認する。

リモートで標準出力と標準エラーを別々の一意名で `C:\llama-build\_logs\codex` に記録し、configure、ビルド、各スモークの終了コードと所要時間を残す。SSH が切れたら、再実行の前にプロセスとログを確認する。非ゼロ終了、SDK/キャッシュ不一致、UI 取得、期待デバイスの欠落、マニフェスト不一致があれば停止し、失敗箇所とログを報告する。失敗したビルドディレクトリは保存する。詳細は [既知の問題](KNOWN-ISSUES.md)。

## 承認済み worktree と中断後の確認

既定は専用 clone。承認済みの完全 SHA がある場合は `C:\llama-build\automation` 直下の `w54` など、短い未使用の名前で Git worktree を登録できる。未使用の `build-vk`／`build-rm` を選び、対象 worktree 内のスクリプトを同じ Windows PowerShell 5.1 で使用する。 `-Worktree -SourceCommit <完全SHA> -PreflightOnly -Offline` で開始条件とパス長を検査する。Vulkan は後掲の b12651 手順と同じ Clang、SDK、CPU variant を指定する。ROCm は既存の TheRock 10.0.0／`gfx1151`。preflight の終了0と出力先の不在を確認後、同じ引数から `-PreflightOnly` だけを外して実行する。 [実行記録と使用コマンド](BUILD-VALIDATION-20261126.md)

中断後は `C:\llama-build\_logs\codex` の同じ実行 ID の stdout、stderr、result、state、worker、progress を照合する。対象ツールの `Evox2.BuildState.psm1` を import し、`Read-Evox2BuildState -Stem <拡張子を除いた絶対パス>` で状態を確認する。 `Unconfirmed` は完了未確認。PID は開始時刻と組み合わせ、残留とイベントを確認したうえで次の操作を判断する。

計測の開始前にビルド来歴と依存ファイルを照合する。新マニフェストは `RuntimeDependenciesV1`、旧形式は `LegacyArtifacts`。不正な拡張は実行を停止する。 `ManifestOnly` の `Observed` は実ビルド終了時に確定した来歴と区別する。保存済みマニフェストはその版のまま使用する。 [計測ツールの統合記録](BENCHMARK-INTEGRATION.md)

## P-MODE の取得

対応する作業ブランチの計測ラッパーでは、直接WMIの読み取りに失敗した場合、計測ラッパーはTask Scheduler COMで既存の `\Evox2\PModeProbe` を引数なしで起動する。 `ai` のInteractiveログオンが必要で、結果ファイルの新規更新を検証する。保護先、管理者による更新・SHA-256確認、通常ユーザーでの検証コマンド、障害時の切り分けは [P-MODE 読み取り運用](PMODE-PROBE.md) を参照する。

## b12037 の確認記録（2026-11-23）

旧 b12037 の手順では共有キャッシュを読み取り専用で検証し、不足分を専用キャッシュにコピーした。追加取得は明示承認を要し、キャッシュが不足すると configure 前に停止した。ROCm の成功時は `-DFETCHCONTENT_FULLY_DISCONNECTED=ON` も指定した。

確認ソースは `9de09c6106daf13f26134a4a453a200c73c45bbb`、CLI は `0.7.0-dev` の build `12037`。BoringSSL `0.20261020.0` を両方で再利用し、Vulkan では LLVM OpenMP `20.1.8` も再利用した。

| バックエンド | 結果 |
|---|---|
| Vulkan | `build-vulkan-codex`。UI 両設定を OFF にして configure と build が成功し、`Vulkan0` に Radeon 8060S を確認。BuildIdentity は Verified。 |
| ROCm | `build-rocm-codex`。TheRock 10.0.0 / `gfx1151` で configure と build が成功し、`ROCm0` に Radeon 8060S を確認。TheRock DLL 8 本と両ランタイムデータツリーのハッシュが一致。BuildIdentity は Verified。 |

文書取り込み後の `bf3026f32915a88a96f9131636820dbcd45aaeed` からの再ビルド、モデル推論、バックエンド演算テスト、ベンチマークは **未検証**。このスモークはビルドの来歴とデバイス列挙を確認する。

## b12651 の再現コマンド

Windows PowerShell 5.1 で `C:\llama-build\automation\llama.cpp-evox2-windows` のルートから実行する。clone のパスは変更しない。以下は未使用の短いビルド先を指定する例。既存の出力や失敗時のログは保存する。

```powershell
$wrapper = '.\tools\evox2\automation\Invoke-CodexBuild.ps1'
$clang = 'C:\Program Files (x86)\Microsoft Visual Studio\18\BuildTools\VC\Tools\Llvm\x64\bin'

& $wrapper -Backend Vulkan -BuildDir build-vk2 -VulkanLlvmBin $clang `
    -ExpectedVulkanClangVersion 22.1.3 -CpuAllVariants OFF -PreflightOnly
& $wrapper -Backend ROCm -BuildDir build-r2 -PreflightOnly

& $wrapper -Backend Vulkan -BuildDir build-vk2 -VulkanLlvmBin $clang `
    -ExpectedVulkanClangVersion 22.1.3 -CpuAllVariants OFF
& $wrapper -Backend ROCm -BuildDir build-r2
```

`-BuildDir` は clone 直下の未使用の `build-*` 名を指定する。configure と build にはクリーンな作業ツリーが必要。SSH セッションで必要な場合は PowerShell 起動時に `-ExecutionPolicy RemoteSigned` を指定する。

各コマンドが終了コード 0 だったことを確認してから次へ進む。キャッシュ不足で preflight が停止し、公式依存の取得が許可されている場合は、通常ビルドまたは `-ConfigureOnly` がツールの確認後に依存を取得する。ネットワーク取得を禁止するときは通常ビルドにも `-Offline` を付ける。preflight は依存とビルド先を変更せず、検査ログだけを出力する。

外側ラッパーの通常呼び出しは、同じ Windows PowerShell 5.1 プロセス内で内側の `ConfigureOnly`、実キャッシュ検証、`BuildOnly` の順に実行する。外側の `ConfigureOnly` は実キャッシュ検証までで、通常呼び出しとは別の未使用ディレクトリを指定する。上の例に `-Offline` を付けて作業5-2の経路を再現できる。旧 main の依存構成は既存の検証済みキャッシュのみを再利用する。

| Release 構成 | 所要時間 | BuildIdentity | llama-cli.exe SHA-256 |
|---|---:|---|---|
| Vulkan・VS2022 x64、VS2026 Clang 22.1.3、Vulkan SDK 1.4.357.0、OpenMP 22.1.8、CPU全バリアントOFF | 140.34 秒 | Verified | `2e7f5135ded3917d20a1d9183c9ef04b74beea9fcdfad16ee7e7d845b3590abe` |
| ROCm・VS2022 x64、TheRock 10.0.0、AMD Clang 23.0.0git、gfx1151 | 440.44 秒 | Verified | `b1fa09954e77510aa0db1d2bab35faf70f1e4662dd9f631f185a5a7b42029e6a` |

両ビルドは Radeon 8060S のデバイス列挙と旧 IQ3 の短文生成を確認済み。全実行ファイルのハッシュ、条件、ログは [b12651 ベースライン記録](UPSTREAM-B12651-20261124.md) を参照する。

## b12037 用 Codex ラッパーの確認記録（2026-11-23）

2026-11-23 の実装確認では PowerShell 5.1 パーサーと UTF-8 BOM の確認が通過した。Vulkan preflight は終了コード `0`（1.88秒）、ROCm preflight は終了コード `0`（2.22秒）。両方ともビルド先を作成しなかった。この日のラッパー検証は preflight まで。当時の引数とキャッシュ運用は [b12037 用ラッパーの記録](https://github.com/ariera-j/llama.cpp-evox2-windows/blob/0b4d4ab837b52b9fdef94aedc7543298e41cc107/docs/evox2/automation/RUNBOOK.md#codex-専用ラッパー) を参照する。

## 2026-11-23 旧 IQ3 推論スモーク（UMA 64 GB）

BIOS UMA 64 GB は実行前に運用者が確認した。`Measure-LlamaCli.ps1` と Git 管理外の設定を使い、既存の b12037（`9de09c610`）で Vulkan、ROCm をこの順に各1回実行した。両 CLI はマニフェストの BuildIdentity が Verified で、実行前の SHA-256 は保存済みの値と一致した。モデルは Qwen3.8-Flash-Next 旧 IQ3（3シャード）。Context 4096、GPU layers 999、CPU MoE 0、batch 2048、ubatch 1024、threads 4、KV f16、Flash Attention auto、MTP OFF。AllocationOnly の固定プロンプトに両方とも `OK` と応答し、最大32トークンの設定で実測は各2トークンだった。

| バックエンド | 終了コード | GPU 配置 | CLI 開始からモデル準備完了 | PP / TG (tok/s) | GPU 自プロセス使用 (MiB) | 物理空き最低 / コミット最大 (GiB) | ADLX |
|---|---:|---:|---:|---:|---:|---:|---|
| Vulkan0 | 0 | 49/49 層 | 48.60 秒 | 13.19 / 5.33 | 50,737 | 27.61 / 89.27 | 終了 0、27 サンプル |
| ROCm0 | 0 | 49/49 層 | 44.23 秒 | 38.04 / 26.68 | 50,837 | 29.81 / 88.05 | 終了 0、24 サンプル |

GPU メモリ値は CLI 終了時の内訳で、ピーク値は未計測。ADLX は利用率などを記録したが VRAM 欄は欠損。付属 ResourceMonitor は WMI アクセス拒否で0サンプルだったため、別の `resources.csv` に CLI 起動前から終了後まで物理メモリ、コミット、プロセスのメモリを保存した。ページングカウンターは取得できず、ページングの有無は未判定。Vulkan 終了後にプロセスが消え、物理空き 55.78 GiB、コミット 9.87 GiB、Vulkan の空き 108,610 MiB に戻ったことを確認してから ROCm を起動した。GPU エラーやメモリ枯渇による停止は無かった。PP/TG は18トークンの入力と2トークンの生成に限った値。

生ログの保存先は EVO-X2 の `C:\llama-build\_logs\codex`。

| バックエンド | CLI stdout・stderr・結果・ADLX | 起動前と補完リソース記録 |
|---|---|---|
| Vulkan | `20261123-164740-543-cli-vulkan-b12037-ctx4096-c1033772a5a6` | `iq3-Vulkan-baseline-20261123-164655-54f786b214794740a477a46bf128f16e` |
| ROCm | `20261123-165108-885-cli-rocm-b12037-ctx4096-0e6201be05e2` | `iq3-ROCm-baseline-20261123-165020-5813cdc0433d44cb822e2cca433ce6e7` |

### 無人計測の run 単位の停止手順

作業3-4では ThinkPad が実行順を保持し、各セルを一意の `-RunIdPrefix` と `-OnlyRound`／`-OnlyVariant`（別タスクは `-OnlyJob`）で絞り、`-PlanOnly -MaxRuns 1` を確認してから `-MaxRuns 1 -StopOnError` で起動した。SSH は既存の運用オプションに加えて keepalive を使う。後続セルの起動は ThinkPad 側で判断する。

1. 実行前に System／Application の最新 EventRecordID、起動時刻、P-MODE、空き RAM、コミット、WDDM GPU Dedicated、既存プロセスを記録する。各 run で対象ワークロードと機器を照合する。
2. 各 run の SSH 終了コード、`matrix-result.json` の `Complete` と1件の OK、子 `result.json`、bench のネイティブ PP/TG 行、残留プロセスを確認する。対象と全モニターが終了してから次へ進む。
3. 開始時の基準に対する終了後の RAM・コミット・GPU メモリ、P-MODE を確認する。詳細監視の 128 MiB 判定と、計測を続行できるかの安全条件は別に扱う。作業3-4の空き16 GiB・コミット増加4 GiB・GPU Dedicated 増加4 GiB は当時の開始／終了ゲート。実行中の全サンプルが閾値内であったことを示さない。
4. 前回の EventRecordID より新しいイベントを System／Application で確認する。Display/GPU ドライバ、WHEA、BugCheck、リソース枯渇などを対象にし、WER は実際の障害発生時刻を照合する。通常権限で `StorePath` 配下の `Report.wer` がアクセス拒否となる場合は、[既知の問題（WER 読み取り専用補完手順）](KNOWN-ISSUES.md#通常権限で取得できない-wer-情報の運用者による読み取り専用補完手順)に従い、運用者が対象ファイルを限定して読み取り専用で補完する。正常なチャネルでの `NoMatchingEventsFound` は0件。アクセス拒否、読取り失敗、カーソル巻き戻りは安全確認失敗として停止する。
5. SSH 切断、異常終了、新規重大イベント、持続的な回復不良、P-MODE の変化があれば後続セルを送らず、ログを保存して報告する。自動再試行・再接続・再起動を行わない。1接続で送るのは1セルなので切断時に実機側が次のセルを起動することはない。

- **旧 IQ3 物理 RAM 安全床の制約**: `B1-2E-E`（旧 IQ3 `UnslothOriginal` / `UMA96GB` / `--load-mode none`）では空き物理 RAM が最小 `4.36 MiB`・`4 GiB` 未満が `79` サンプルまで低下した。当該条件での旧 IQ3 無人再計測は禁止する。また標準計測ツールには実行中の 4 GiB 自動強制停止が未実装（`BL-MEM-01` / `BL-MEM-02` `OPEN`）である。[KNOWN-ISSUES](KNOWN-ISSUES.md) 参照。

#### 事前手動更新確認の運用候補（`BL-EVT-09` / `NOT_VERIFIED`）

計測セッション開始時（OS 起動後）に手動で Windows Update / Defender の更新確認を行う運用案は、未検証の運用候補（`BL-EVT-09`、`NOT_VERIFIED`）として記録する。

- **運用者による初回実施記録（2026-12-06 JST）**: EVO-X2 の朝の起動時に運用者が Windows Update を手動確認し、Defender のデータ更新 1 件を手動適用した（更新時刻、KB 番号、定義バージョン、イベント ID 等は未取得のため推測で補わない）。この状態で夜まで経過観察予定であり、更新後の長時間運用結果、自動更新の再発有無、計測への影響は現時点で未確認。
- **制約**: 手動更新を行えば計測中の自動更新が確実に防止できるとは扱わない。Windows Update / Defender の無効化、サービス停止、除外設定変更、更新ポリシー変更は行わない。

標準 Matrix は実行順、絞り込み、結果・残留 PID 記録、`-StopOnError`、任意の `SafetyGate` による開始／終了の確認を提供する。SSH の監督、複数の単独呼び出しに共通の回復基準、イベントカーソルによる監査、後続セルの開始条件は作業3-4の ThinkPad 側の手順。標準 Matrix 単体で SSH 切断や Windows の重大イベントを監査する機能はない。 [作業3-4の実行記録](BENCHMARK-MATRIX-ROUNDS-B12651.md#event-log-readers-追加後の再開)

## Controller で作成したコミットの EVO-X2 経由 push

2026-11-29のHIP-3F-1で成功した方式。ThinkPadのGitHub書込み認証は新設しない。[運用ルール](AGENT-RULES.md)に従い、今回の転送・pushが許可範囲であることを確認する。次は手順の例であり、SHA、ref、パスは作業ごとに固定して確認する。固定済み検証用ツールの過去SHAは書き換えない。

1. controllerの専用cloneでHEAD・親・clean状態・変更パス・Git blob・必要な原ログの生バイトSHA-256を照合する。GitHubの対象refが想定した更新前SHAでなければ停止する。公開対象に認証情報や公開不適切な情報を含めない。
2. controllerで増分bundleを作成する。HIP-3F-1では以下のコマンドで作成した（実績の固定SHAを例示）。一時出力名は未使用であることを確認する。

   ```bash
   git bundle create hip3f-20261129.bundle refs/heads/main ^bed600b820ab6b14ba074a3e876985b8993fc3ae
   git bundle list-heads hip3f-20261129.bundle
   git bundle verify hip3f-20261129.bundle
   sha256sum hip3f-20261129.bundle
   ```

   前提コミットが転送先に存在することを確認する。shallow cloneの制約等で作れない場合は停止し、別方式への切替は運用者判断とする。
3. 既存SSH/SCP設定で、許可された一意の一時領域（例：`C:\\llama-build\\_logs\\codex`）へ転送する。EVO-X2でGet-FileHash -Algorithm SHA256により生バイトを照合する。既存認証済みcloneのorigin、対象リポジトリ、前提コミット、対象ref、作業ツリーを確認する。認証情報そのものを取得・表示しない。
4. EVO-X2の認証済みcloneで `git bundle verify <bundle>` を実行し、未使用の一時refに取り込む（例：`git fetch <bundle> refs/heads/main:refs/hip3f/staging-main`）。一時ref、取り込みコミット、親、差分、変更範囲とGitHub側refを確認する。既存worktreeのcheckout・merge・resetは不要。Windows PowerShellからは引用符と終了コードの扱いを明示し、各Gitコマンドの終了コードを直後に検査する。外側SSHの終了コード0だけでは成功判定しない。複雑なワンライナーを避け、事前レビュー済みの限定スクリプトを利用できる。
5. 照合が成功した場合のみ、EVO-X2の既存認証で通常のfast-forward pushを行う。今回の実績は次のコマンド。force push禁止。対象refの競合や認証失敗時は停止する。

   ```text
   git push origin 049e3a6247701c4b4f5e87c483c0a1b9d9e96b2a:refs/heads/main
   ```

6. push後にGitHubの対象ref、親、対象全ファイルのblob、必要な生バイトSHA-256、保護対象ref・worktreeの未変更を確認する。Git blob照合と実ファイルのSHA-256照合は区別する。原ログをテキスト変換で再保存しない。成功確認後、許可範囲内で今回作成した一時refと転送用bundleのみ片付ける。失敗時の証拠とcontroller原本は保全する。

### HIP-3F-1 実績

- 親 `bed600b820ab6b14ba074a3e876985b8993fc3ae` → [049e3a6247701c4b4f5e87c483c0a1b9d9e96b2a](https://github.com/ariera-j/llama.cpp-evox2-windows/commit/049e3a6247701c4b4f5e87c483c0a1b9d9e96b2a)、50ファイル。
- bundle約61.81 KiB、SHA-256 `e14bc01586d7f98271283b38a81abd23d31599494b33510070a16af598d9bc6b`、転送前後一致、bundle verify成功。push後に一時ref・実機側bundleを削除したとの報告。
- GitHubから取得し直した50/50 blob、固定7ファイルのSHA-256、36/36原ログの生バイトを照合。製品・実験ブランチ、既存worktreeを変更せず完了したとの報告。[エージェント評価](../AI-AGENT-EVALUATION-20261127.md)参照。

## PowerShell コマンド承認とスクリプト分離手順

- 実機操作の承認画面では平文コマンドを優先し、未レビューの長い `-EncodedCommand` を直接承認させない。
- 複雑な Windows 側処理（Git bundle 取り込み・push、複数段階の監査など）はレビュー可能な `.ps1` ファイルに分離する。ファイルは UTF-8 BOM 付きで保存し、予約変数 `$input` を使用しない。
- スクリプトを EVO-X2 へ転送する場合は転送前後の SHA-256 を照合し、平文の `powershell.exe -NoProfile -NonInteractive -ExecutionPolicy RemoteSigned -File <path>` で起動する。
- エンコードが不可避の場合は、エンコード前の全文・目的・対象・実行範囲を事前に提示し、実際のエンコード済みバイト列との一致を確認する（独立レビュー・ハッシュ固定済みの監督ツール内部処理を除く）。
- 承認回数削減のために認証・ACL・sandbox・恒久許可リストを変更せず、操作集約時も個別コマンドの終了コード、停止条件、ログ回収を省略しない。
- **PowerShell 5.1 実装上の注意（BACKLOG `LOCAL_FIX_ONLY`）**: 日本語イベント等を含む標準出力の `cp932`/UTF-8 文字化けを防ぐため `[Console]::OutputEncoding = [System.Text.Encoding]::UTF8` を明示する（`BL-PSB-04`）。`Start-Process -PassThru` では短時間終了プロセスの `ExitCode` 欠測を防ぐため `$null = $p.Handle` を取得する（`BL-PSB-02`）。巨大オブジェクトへの `ConvertTo-Json` によるハングを避ける（`BL-PSB-01`）。詳細は [BACKLOG](../BENCHMARK-AND-MONITORING-BACKLOG-20261206.md) を参照。

## 共有 handover 配置時の確認手順（2026-12-08 追記）

`/srv/evox2-handover/` へレビュー ZIP 等を配置する際は、ファイルモード `0640` だけでなく所有グループが `evox2-handover` になっていることも配置後に `stat -c '%a %U %G %s %n'` 等で確認する（`R3A` 配置時にモード `0640` かつ所有グループ `antigravity` となり他エージェントから読取り不能となった事象の再発防止）。権限不足で期待所有グループにできない場合は、独断で `0644` 変更や `sudo`・ACL 変更を行わず、事実を報告する。過去の共有ファイルのモード・グループ・ACL も独断で変更しない。

## HIP-5B-3B-R12-SAVE 時点の固定状態と WER 読み取り範囲（2026-12-10 追記）

- **最新確認済み実機基準（R2E 終了時点）**: OS `26300.10248` / boot RecordID `73337`（FILETIME `134413002185000000`）/ LUID `luid_0x00000000_0x0000d831` / System `73526` / Application `48331`。次回開始時は現在値を再確認し、boot 変化時に旧 binding・カーソル・承認を流用しない。
- **WER 読み取り専用補完の限定方針**: 必要な管理者による読み取り専用 WER 確認は、既存証跡（[R11〜R2E 累積記録 §3](../ROCMFP4-FAST-PLE16-HIP-5B-3-R11-R2E-CUMULATIVE-20261210.md#3-wer-再掲の記録と次工程の未承認方針候補)）で解決できない対象に限定する。WER キュー削除や設定変更は行わない。

## HIP-5C-2B-SAVE 時点の固定状態（2026-12-11 追記）

- **最新確認済み実機基準（HIP-5C-2B-R4 終了時点）**: OS `26300.10251`（`KB5143579` 適用後） / boot RecordID `74315`（FILETIME `134414579665000000`）/ LUID `luid_0x00000000_0x0000d880` / System `74533` / Application `48988`。次回開始時は現在値を再確認し、boot 変化時に旧 binding・カーソル・承認を流用しない。
- **P-MODE 正式採用版（`PMODE-FRESHNESS-1/2`）**: `tools/evox2/experiments/hip-5/r10-qualification/candidate-source/live/` の `connect.py`（SHA-256 `7143dc7af6d76cb78226f24b048c2a45b1405d05689664756ce68ce2c1e3b875`）および `PModeTaskObservation.ps1`（SHA-256 `8b21eb37e8483447f7c6ef3a3d51b1fd6cc4b7c8878c15af505be02d7da92b32`）を正本とする。保護済み `\Evox2\PModeProbe` / `C:\Program Files\Evox2\PModeProbe` / ACL は無変更。
- **日常の起動時点検（通常権限手動ツール `tools/evox2/startup-check/`）**: 開発再開時は運用者が通常権限 PowerShell 5.1 で `Invoke-Evox2StartupCheck.ps1 -ManifestPath .\configs\startup-manifest.hip5c2b-r4-daily.json` を手動実行し、`SUMMARY.md`（`-Encoding UTF8`）を確認後にレビュー用コピーを Codex へ渡せる。本ツールは情報収集専用であり、正式 `check`・最新安全状態確認・既存 `EventAudit`・個別処置・開始カーソル拘束を省略しない。Codex の正式監督中や P-MODE 観測試験中の並行実行、および管理者 WER 一括読み取り（`Read-Evox2WerLimited.ps1`、HOLD 維持）の実機使用は禁止する。

## HIP-5C-2C-B-SAVE 時点の固定状態（2026-12-12 追記）

- **最新確認済み実機基準（HIP-5C-2C-B-5 終了時点）**: OS `26300.10253` / boot RecordID `75002`（FILETIME `134415142975000000`）/ LUID `luid_0x00000000_0x0000d86a` / System `75226` / Application `49460`。次回開始時は現在値を再確認し、boot 変化時に旧 binding・カーソル・承認を流用しない。
- **固定監督・バイナリ基準**:
  - 正式監督: `C:\llama-build\automation\d53c2cb3r3\candidate-source`（`PMODE-FRESHNESS-2` 採用版）
  - baseline: `C:\llama-build\automation\d53r11c\runtime\evox2-pp-a0.exe`（SHA-256 `b7f6ccbc41768f389a1b63da0bc92e1da7a051c402d373a9e1448723c9196ff5`）
  - FAST MMQ 通常試作版: `C:\llama-build\automation\d53c2cb\runtime\evox2-pp-a0.exe`（SHA-256 `3e938a26e97a726e86c7a50d70abfb650ec814df3c6c9adb5bb73e506dffeadd`）
- **新日常用起動時点検マニフェスト**: 旧 `startup-manifest.hip5c2b-r4-daily.json` を保全した上で、`tools/evox2/startup-check/configs/startup-manifest.hip5c2c-b5-daily.json`（55 `fixed_files`）を新設した。実機照合は次回起動時に実施する。配置時は既存の正常動作済み LF 版を利用し、Git の改行変換によるハッシュ不一致を再発させないこと。

## HIP-5C-2C-C-SAVE 時点の固定状態（2026-12-12 追記）

- **最新終了観測カーソル（`HIP-5C-2C-C-4-R7` 終了時点）**: OS `26300.10253` / boot RecordID `75002`（FILETIME `134415142975000000`）/ LUID `luid_0x00000000_0x0000d86a` / **System `75248` / Application `49579`**。次回開始時は現在値を再確認し、boot 変化時に旧 binding・カーソル・承認を流用しない。
- **実験保存ブランチ・固定 runtime**:
  - ブランチ `experiment/hip-5c-2c-c3-fast-mmq-20261212`（実装基点 `ce6ce3646d7da98b028447b8f42697c78f26f897` → 統合 `8f0a1a823ae1722a8ee182aca0f4c8c74ffaf820` → 依存監査更新 `c161aacf586d6c122795d955f48e7211e15bff12`, Tree `971522d7522d5081dec6ebbcffef4599229b95a6`）
  - 固定 worktree: `C:\llama-build\automation\w71` / 固定 runtime: `C:\llama-build\automation\w71\build-r-fmmq1\bin\Release`（`BuildIdentity=Verified`）
- **日常用起動時点検マニフェストとの区別**: 既存の `startup-manifest.hip5c2b-r4-daily.json` および `startup-manifest.hip5c2c-b5-daily.json` は無変更で保全する。今回の探索終点（`75248 / 49579`）および探索バイナリは正式採用済み基準と混同せず、必要時は別案の探索環境用マニフェストとして分離記録する（[HANDOVER-NEXT.md](../../../tools/evox2/experiments/hip-5/fast-mmq-product-2c-c/HANDOVER-NEXT.md#3-日常用起動時点検マニフェストの扱い探索環境用別案)）。
- **ローカル運用方針**: R6/R7 の在席ローカル安全監視・停止（Win32 Job 所有・STOP latch・RAM/commit 16 GiB）・結果保存を再利用し、R7 の BITS 7040 限定処置は通常 `EventAudit` へ恒久採用しない。

## HIP-5C-2C-D/E-SAVE 時点の固定状態と運用方針（2026-12-13 追記）

- **最新確認済み F1 完了観測カーソル（`D-2F` 終了時点）**: OS `26300.10253` / boot RecordID `75335` / LUID `luid_0x00000000_0x0000d6b7` / **System `75528` / Application `49973`**（その後 2026-12-13 合同 50 run および夜間 44 run 計測を実施するため、次回実機作業時は最新値を再確認すること）。
- **製品移植候補ブランチ（未採用・Windows PS 5.1 Gate 0 再試験待ち）**: `candidate/hip-5c-2c-e1-product-porting-20261213`（HEAD `119aeaaab1ad07490f0c1d499a34c42d2ef0bbed`, Tree `00559ec70549ddef2bd6e30b839a05f5fc676dee`, `CMakeLists.txt` blob `b34b2a4239ec9978c004e62b021c9c221c034336`, `GGML_HIP_FAST_PP_MMQ` 既定 OFF、TG 直接 dot 不含）。現行製品基準 `a650d641ee99198543697e1e3913c593059721f7` は不変。
- **環境継承と計測方針**: `D-2B`〜`D-2E` の知見に基づき、ローカル実行時は正常ユーザー環境（`TEMP`, `TMP`, `LOCALAPPDATA`, `USERPROFILE` 等）を継承する。通常のベンチマークは既存手動計測スクリプトを優先し、新規遠隔監督システムの開発は当面行わない。

## HIP-5C-2C-E2C-2-SAVE 時点の固定状態（2026-12-20 追記）

- **最終 run 観測カーソル（`e2c2-b08-fast-vulkan-001` 終了時点）**: Boot FILETIME `134422094525000000` / LUID `d7d0` / **System `78669` / Application `53461`**（最終 run 終了時の記録であり、次回実機作業時に現在値と同一と仮定せず再取得すること）。
- **候補作業ツリーと有人計測ツール**: `C:\llama-build\automation\w74`（`4a71c0f10c0c5eb44caac1bdd2b9c876bd7eee32`, tree `a033b39be1ea250c71ea20f6088928d6435887d5`, clean）。`R1D-R1` の `Invoke-Attended.ps1`（SHA-256 `f4082d7ed8c4ec563353a4fdf86fa42362309520dbe12a273e374315406a45e1`）および `Read-PpEventDelta.ps1`（SHA-256 `afe2b1268b0c29cfe943ef7e0e8f34920a0ed0dacf7b9f76bc3fb88907ab472d`）を保存（[e2c2-save-20261220](../../../tools/evox2/experiments/hip-5/e2c2-save-20261220/README.md)）。標準計測ツールへの無断統合は行わない。

## HIP-5C-UMA64-SAVE 時点の安全運用追記（2026-12-22 追記）

- **実機調査の安全運用（M-19）** は [運用ルール](AGENT-RULES.md#実機調査の負荷と中断時の確認) と [中断時・計測直前の確認](#実機調査の中断と計測直前の確認) を参照する。
- **2026-12-22 20:56 JST 起動時点検の制約**: 運用者による点検で `UMA96GB` 復帰・P-MODE `Performance`・空き RAM `25.29 GiB`・commit 余裕 `119.41 GiB`・固定ファイル `55/55` 一致等を確認したが、旧公式カーソルからの 2,000 件上限によりイベント収集は不完全であり、**公式カーソルは未更新**。次回 GPU 計測開始前には最新のカーソル・状態確認を別途実施すること。

## M-01〜M-03 累積監査チェックポイントとディスプレイエミュレータ運用（2026-12-26 追記）

- **ディスプレイエミュレータ常時接続運用**: 2026-12-19〜20 の異常終了 2 回（`System 77498/77519`, `77959/77980`）を契機に、運用者はディスプレイ非接続状態による GPU ドライバ不安定化の可能性を低減する目的で、ディスプレイエミュレータの常時接続運用へ変更した（**原因解消・対策有効性は未確定**。[既知の問題](KNOWN-ISSUES.md) / [監査記録](m01-m03-cumulative-audit-20261226/README.md)）。
- **監査チェックポイント・再開時必須確認**: `A0`・`AUDIT-R1`・`AUDIT-R2` の監査結果保存チェックポイント完了（**正式採用ではない**）。`M-03` は `OPEN`、正式配置・GPU 検証は `HOLD`、公式イベントカーソルは **`System 75226` / `Application 49460`** 未更新。次回再開・GPU 計測開始前には ①運用者判断票（[OPERATOR-DECISIONS-R2.md](m01-m03-cumulative-audit-20261226/OPERATOR-DECISIONS-R2.md)）の最終承認、②`System > 80684` / `Application > 55106` の自然増分監査、③M-19 最新状態再確認（R2 で観測された未確認 `powershell.exe` PID `14264` の確認/終了を含む）、④管理者権限での Windows Update / 全ユーザー BITS / DO 再点検、⑤Windows 時刻同期状態（`w32tm /query /status`・直近 Event `35`・`Kernel-General 1`・対コントローラー時刻差）の再確認を実施する。

## M-01-M-03-CUMULATIVE-A1-SAVE 時点の状態（2026-12-26 追記）

- **A1 配置候補・独立レビュー・B01 中断引継ぎを保存**: [A1 候補](../../../tools/evox2/experiments/m01-m03-cumulative-a1-20261226/README.md) および [保存記録](m01-m03-cumulative-a1-save-20261226/README.md) を参照。既存正式ツールや稼働中配置は未置換。
- **継続制約**: `M-03` **OPEN**、M-19 原判定 **HOLD**、正式配置・GPU 検証 **HOLD**、承認済みケース **0 件**、公式イベントカーソル **`System 75226` / `Application 49460` 未更新**。
- **B01 再開時の注意**: Codex は B1 書込み前の SSH 側最終再点検直前に利用枠切れで停止（B1 転送・書込み 0 件）。再開時は新 `main` 差分確認と動的状態（BITS/DO・更新ワーカー・イベント差分・RAM/commit・時刻同期・隔離先不在）の再点検を必須とする。

## M-03-SAVE 時点の状態（2026-12-24 追記）

- **M-03（複数ケース連続計測上位コントローラー）**: 実装候補 3 ファイル（+765 / -0 行、既存変更 0）と非 GPU 検証記録を GitHub `main` へ保存し、**正式採用保留・`OPEN` 維持** とした（[M-03 記録](M-03-ATTENDED-BATCH-20261224.md)）。M-19・M-01・M-02 は `CLOSED` 維持。
- **運用・配置境界**: 現行の子（`L43` pin 不一致）と候補の組合せでは正式 `Run` 起動不可。**全セッション間の Mutex 排他は未保証**（`Global` アクセス拒否、`Local` 不可視）。System `80096`–`80098` の `safety_hold` 未解決（Application 39 件は既知 WER 再掲で区別）。公式イベントカーソル未更新。実機正式配置・有効化・`TOOL-PINS` 更新・GPU 実測は累積正式配置工程（別途承認）へ引き継ぐ。

## M-02-SAVE 時点の状態（2026-12-23 追記）

- **M-02（既知無害イベント厳密分類）**: ソース・テスト・文書を GitHub `main` へ保存し **`CLOSED`（修正採用・非 GPU 検証完了）** とした（[M-02 記録](M-02-KNOWN-BENIGN-EVENTS-20261223.md)）。M-02-B での候補ソース追加変更なし。
- **配置境界**: `Read-PpEventDelta.ps1` / `Invoke-Attended.ps1` / `Monitor-LlamaProcess.ps1` の **実機正式配置・有効化・`TOOL-PINS` 更新・有人正式 Run・GPU 実測は未実施**。M-01〜M-03 累積検証で実施する。過去 HOLD は再分類せず、公式イベントカーソルは未更新。
- **AMD 常駐プロセス確認の継続**: 2026-12-22 および 12-23（同種確認 2 回）に確認された `cmd.exe` 経由の `AMDRSServ.exe`（例: PID 6584）は、署名・親子関係等の独立照合が未実施のため停止・無効化・全体除外せず、通常プロセスとしての確認を継続する（[KNOWN-ISSUES.md](KNOWN-ISSUES.md)）。

## M-01-SAVE 時点の状態（2026-12-23 追記）

- **M-01（`monitor_ended` 終了競合修正）**: ソース・テスト・文書を GitHub `main` へ保存し **`CLOSED`（修正採用・非 GPU 検証完了）** とした（[M-01 記録](M-01-MONITOR-LIFECYCLE-20261223.md)）。
- **配置境界**: 正式ランチャー（`Invoke-Attended.ps1`）および監視ツール（`Monitor-LlamaProcess.ps1` / 候補名 `Monitor-LlamaProcess.M01.ps1`）の **実機配置・有効化・`TOOL-PINS` 更新は未実施**。M-01〜M-03 完了後の累積検証で、正式配置・有効化と有人対話セッションでの GPU 実測を行う。既存の安全閾値・監視間隔・EventAudit・回復条件は維持する。


## 実機調査の中断と計測直前の確認

1. 調査開始前に ThinkPad の作業記録へ試行 ID、UTC の開始時刻、実機・セッション、レビュー済みスクリプトのパスと SHA-256、秘密を除いた引数、出力上限、期限、調査前の空き物理 RAM と commit 使用量・余裕を保存する。実機で取得可能なら開始時の PID・実行パス・Creation FILETIME と親 PID・親の同一性、想定する子プロセスを記録する。取得できなかった識別情報は欠損欄に残す。
2. SSH クライアント側のタイムアウトは実機側プロセスの終了を保証しない。発生時刻、ローカル SSH の PID・終了状態、得られた上限内の出力、最後に確認した実機側の識別情報を同じ試行 ID で保全する。後続の GPU 計測を HOLD とし、調査の再試行は運用者の判断を待つ。
3. 承認範囲内で、計測と並行させずに [独立診断](../../../tools/evox2/experiments/m19-investigation/README.md) を一度実行する。既知 PID があれば記録済みの実行パスと Creation FILETIME を渡す。3 項目を照合し、PID のみ一致する別プロセスを取り違えない。既知 PID の不在は採取時点の観測として記録する。
4. 既に承認・配備済みの非 CIM プロセスツリー表示（例として運用者の既存 Process Explorer）が利用できる場合は、親、子、孫を対象の試行に照合する。対象と各関連 PID について、開始時刻の前後関係と実行パスを確認し、必要な行だけ保存する。存続中の子は新しい親表示も確認する。親の終了や PID 再利用で系譜を照合できない場合、ツールが利用できない場合、対象を一意に特定できない場合は HOLD を継続する。名前だけを根拠に終了操作を行わない。
5. 空き RAM、commit 使用量・余裕を調査前と比較し、その計測経路で既に承認済みの基準を適用する。残留なしと資源回復の両方を確認した時刻・根拠を保存し、既存の正式 preflight に進む可否を運用者が判断する。単発診断の終了コードで回復を判定しない。
6. 有人計測では正式ランチャーを起動する直前、遠隔計測では既存 preflight の一連の確認中に、空き RAM・commit と両ランキング、名前で抽出された候補を運用者が確認する。直前に別の調査を行った場合はその終了後に確認する。スキーマ2のメモリ観測、候補確認、明示対象の同一性、総合判定を確認し、運用者が照合済みとした候補は証跡とともに記録する。メモリ観測の完了や終了 0 を正式 preflight の代わりに使わない。正式ランチャーへの統合は M-01〜M-03 との依存関係を確認して後続レビューで扱う。
