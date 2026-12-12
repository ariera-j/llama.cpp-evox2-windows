# HIP-5C-2C-C-3-R1 Windows ROCm ビルド報告

**PASS。** FAST PP MMQのレビュー済みCMake blobを既存の依存入力監査に採用し、EVO-X2で新規隔離Windows ROCm Releaseビルドと静的検査を完了した。 `BuildIdentity.Status=Verified`。固定実行物は `C:/llama-build/automation/w71/build-r-fmmq1/bin/Release` に保全。

## 固定入力・採用内容

- GitHub main `488f82991294752c56fc5a7b361bcd52814b8960`、Tree `39ba1432dc26529d0d2ef01c8d2b0304d4971e79` を照合。C-2 ZIPとC-3 HOLD ZIPは指定SHA-256、CRC、内側SHA-256が一致。
- CMake差分は既存統合とC-2パッチで同一。Windowsの `rocmfp4-fast-mmq.cu` だけに3つの浮動小数点オプションを付与する6行追加。依存取得に関わる差分なし。 `CMAKE-REVIEW.md` に個別採用根拠を記録。
- 監査差分は `Evox2.DependencyCache.psm1` の例外1件および説明と `Test-Evox2DependencyInputs.ps1` の回帰だけ。変更対象2ファイル、28行追加・1行削除。固定baseline、既存例外、完全パス・blob条件、キャッシュ検査、Offline条件を維持。
- PowerShell 5.1.26100.10248で回帰PASS。既存HIP-2・HIP-3と新blobを許可。誤baseline、新blobの浮動小数点設定改変、同じblobの未追跡置換、別の未レビューCMake、未追跡入力、ignored module、package lock・submoduleの差分を拒否した。隔離fixture準備の初回はWindows Gitのインデックス照合で停止。隔離インデックスに適用してからテスト対象をcheckoutする手順に変更し、同じパッチでPASS。w71の書込みはPASS後。PowerShell両ファイルのUTF-8 BOM、Git内LF、w71上CRLF、5.1構文を確認。
- `APPROVALS.md` に採用・実機適用、ローカルコミット、完全SHA別preflight、通常ビルドと既存スモークの承認を記録。

| 項目 | 確定値 |
| --- | --- |
| 登録worktree | `C:/llama-build/automation/w71` |
| ブランチ | `experiment/hip-5c-2c-c3-fast-mmq-20261212` |
| ソースSHA | `c161aacf586d6c122795d955f48e7211e15bff12` |
| Parent | `8f0a1a823ae1722a8ee182aca0f4c8c74ffaf820` |
| Tree | `971522d7522d5081dec6ebbcffef4599229b95a6` |
| 統合4ファイル | 元統合コミットと全Git blob一致 |
| 監査モジュールSHA-256（Git LF bytes） | `01a970f68cdfe0831e9249d663f5d17b345a6655abc2bbb93e16c4e5f0111b2d` |
| 同SHA-256（w71 CRLF bytes） | `81e43b7552fc8d1d9b971990882eb0fb91acb67393ad994f41d0fbef695cff27` |

## 正式preflight・build

- `Invoke-CodexBuild.ps1 -Backend ROCm -BuildDir build-r-fmmq1 -Worktree -SourceCommit c161aacf586d6c122795d955f48e7211e15bff12 -Offline`。最初に `-PreflightOnly` を付けて実行し終了0（3.394秒）。ROCm用固定BoringSSL 0.20261105.0、SHA `3dc4b63808921e914a3fb1fa61869abc3938781b` とキャッシュ、作業ツリーと出力先条件を検証。
- 承認を受けて同引数から `-PreflightOnly` を外して1回実行。Configure、VerifyCache、Build、VerifyArtifactsを通過し終了0（447.236秒）。TheRock 10.0.0、AMD Clang 23.0.0git `8f497e0992fb7513f7f78a6f6b6f1056c375e961`、VS2022 MSVC x64 14.44.35229.0、CMake 3.31.6-msvc6、Ninja 1.12.1、並列4。UIの両オプションOFF、FETCHCONTENT_FULLY_DISCONNECTED=ON、GGML_HIP=ON、gfx1151、GGML_CUDA_FORCE_CUBLAS=OFF。
- stdout/stderr、結果・状態・worker・進捗原本は `C:/llama-build/_logs/codex`、実行ID `build-ROCm-Preflight-18e639b854cc4b93ab2398eb9fde3ff5` および `build-ROCm-Build-1b8c5787b3534ca387db622b4fa59c5f`。ZIP収録の原本は転送前後のSHA-256確認済み。
- 終端の監督PID 15236（Creation FILETIME 134415325687808609）、worker PID 16844（134415325691927822）。追跡残留0、テレメトリ異常なし。初回サブビルド中はラッパー表示が一時9/164で横ばいだったため、追加の読み取りで `.ninja_log` の進捗とCPUを照合した。最終サブビルドは479/479。
- 前後でOS 26300.10253、boot RecordID 75002。同一System/Applicationカーソル75228/49465、C-3 HOLD終端から新規イベント0。RAM空き25,774→25,596 MiB、commit 8,902,238,208→9,130,405,888 B。開始時・終了時の更新ワーカーと競合は観測されず、CBS/WU再起動キーなし。EdgeUpdateの既知rename行は維持。運用者確認済みの対話セッションあり。P-MODE・UMAはGPU計測向けに再適格化していない。

## コンパイル・ISA・製品識別

- 151件のHIP TUと全Ninjaコマンドを比較。新規TUにだけ3フラグが適用され、相反する後勝ちフラグなし。該当コンパイルにrsp参照なし。Ninja graph、同コマンド、`.ninja_log`、Clangの `-###` と抽出済みELFを照合し、HIP device compileとgfx1151を確認。
- gfx1151コードはリンク済みDLLに同一バイト列で存在する。4カーネルwave32、両入力signed INT8 WMMA 32命令、perm 6命令、正確丸め除算2系列、K末尾のガード、HIP登録を確認。GEMMはLDS 24,192 B、VGPR 256、SGPR 29、VGPR spill 3、private 16 B。詳細・B-2試作との比較は `ISA-REVIEW.md`。
- `evox2-build.json` SHA-256 `4a49cd084d77d445579cb55ce0fa5973336742abc08e41b2743be9b14e0c0836`。ソース完全SHAと `llama-cli` の埋込 `c161aacf5` が一致、build 12707。既存 `--version` と `--list-devices` は終了0、ROCm0 1台（Radeon 8060S）を列挙。
- `RuntimeDependenciesV1` は `llama-cli.exe`、`llama-bench.exe`、`llama-server.exe` で独立にVerified。SDKのDLL 8本、両データツリー（rocBLAS 150ファイル、hipBLASLt 100ファイル）、gfx1151資産を照合。PE `dumpbin /headers /dependents /imports` は上記3 EXE、`test-backend-ops.exe`、`ggml-hip.dll`、`ggml-base.dll` を収録。EXE・DLL・データ274件と、実体パスを解決できた外部DLLのパス・サイズ・SHA-256を収録。OSの一部API-set名はマニフェスト上でImportNameOnly。初回静的検査は既定ターゲット外の `llama-perplexity.exe` を指定して中断し、実際に生成された対象を指定して全検査を完了した。
- 登録worktreeの既知CMake Git index警告と新TUのmissing-prototype警告が出た。明示metadata再生成とBuildIdentityは成功。指定コンパイラフラグの未認識・未使用警告は観測されなかった。

| 固定実行物 | サイズ B | SHA-256 |
| --- | ---: | --- |
| llama-cli.exe | 10240 | `de31896a16d42e4ddd849449c4ed2af980774fa5cd2183f3b42ea3de12bad79d` |
| llama-bench.exe | 10240 | `cd483f2968a337128a18e52b01f0a4493f6b4e3ccef95ad2e1ff73dfda0e01a2` |
| ggml-hip.dll | 80137728 | `c74522ae1a0d3a22cc111558424be45f128920329602561d4b4bd6e019c66913` |
| ggml-base.dll | 921600 | `6949b65a0b5534709eb53f8511b81d2e569222f180d2ab502225e26cb005ca24` |

F1ホスト実装、GPUカーネル数値検証、モデルロード、性能計測、障害注入は未実施。 `test-backend-ops.exe` はビルドと静的検査のみ。既存PP-A0とC-3 HOLD原本を保全し、GitHubへのpushは行っていない。
