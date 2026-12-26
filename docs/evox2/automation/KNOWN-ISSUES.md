# 既知のビルド・実行時の問題

| 症状 | 運用上の扱い |
|---|---|
| ROCm の `FLASH_ATTN_EXT` スイープ | 2026-10-22、DKQ=64 と logit-softcap のケースが HIP の trap 経路に達し、launch failure、画面と RDP の応答停止、Windows `LiveKernelEvent 141` が観測された。trap と watchdog の因果関係は未確定。両バックエンドとも `test-backend-ops.exe` は自動実行せず、`-RunBackendTest` は使わない。 |
| Vulkan の長コンテキストで device lost | 2026-11-03 の 128k IQ4 ベンチマークで `VK_ERROR_DEVICE_LOST` と Windows `LiveKernelEvent 141` を確認。障害箇所の GPU カーネルは未確定。自動再試行や Windows TDR 設定の変更は行わず、実行条件とログを保存して停止する。 |
| Web UI の取得・検証失敗 | build 12037 で `b12037` のチェックサム取得が HTTP エラーになり、`latest` 展開後も必須の JS/CSS/workbox パターンが揃わず `llama-ui-assets` が失敗した。`LLAMA_BUILD_UI=OFF` と `LLAMA_USE_PREBUILT_UI=OFF` の両方を configure に指定する。失敗残骸の退避が承認されている場合は、当該ビルド内の `tools\ui\dist` と `.ui-stamp` だけを確認し、同じビルド内の一意な場所へ移す。 |
| CMake/Clang の警告 | Vulkan の `ccache not found`、Windows の pthread 探索失敗に続く `Found Threads: TRUE`、Clang の signed/unsigned 比較や `httplib.h` の言語拡張警告は成功ビルドでも観測された。ログに残し、終了コードと生成物で判定する。新規の警告、compiler error、ツールの版違いは個別に確認し、フラグや SDK を勝手に変えない。 |
| VS18 / MSVC 14.51 と TheRock | 過去に HIP の `<cmath>` オーバーロード衝突が発生した。この運用では VS2022 / MSVC 14.44 を使用する。 |

詳細は [ROCm の障害記録と警告](../BUILD-ROCM-WINDOWS.md)、[Vulkan device-lost 記録](../R6-LLAMA-BENCH-PP128K-VULKAN-DEVICE-LOST-2026-11-03.md)、[Gemma 4 Global FA の研究記録](https://github.com/ariera-j/llama.cpp-evox2-windows/blob/main/docs/evox2/V1-GEMMA4-GLOBALFA-RGP-GATE-20261121.md) を参照する。研究記録の計測手順を自動スモークには組み込まない。

## 2026-11-23 物理メモリ取得のみの修正と推論再検証

グループ変更後、当時の main `633c874874dd8dc6af603b9e36ac8c5ff236b0f3` で WMI の Win32_OperatingSystem は 0x80041003 で失敗した。ADLX VRAM と PerfMon は個別取得できた。この版の再試験は WMI エラーのため開始前に中止した。対象スクリプトの blob と SHA-256 は [再確認の記録](https://github.com/ariera-j/llama.cpp-evox2-windows/blob/729ec6256ac6ecec5a219ee19876c2f787e1fcb7/docs/evox2/automation/KNOWN-ISSUES.md#2026-11-23-グループ変更後の-main-版モニター再確認)。

その後、Monitor-LlamaProcess.ps1 の物理 RAM 取得だけを GetPerformanceInfo に変更し、総ページ数と空きページ数をページサイズでバイトに換算して既存の GiB 列に出力する。API 失敗時は Win32 エラー番号を表示する。PerfMon、CSV 53 列、Measure-LlamaCli.ps1、ADLX は従来のまま。

PowerShell 5.1 の構文検証と UTF-8 BOM を確認した。10秒の PowerShell プロセスを監視した結果は終了コード 0、53 列・10 サンプル。最初の行で物理使用 8.009 GiB、空き 55.639 GiB、コミット 10.286 GiB、ページング3項目、GPU アダプターの Dedicated / Shared を取得した。

既存 b12037（9de09c610）、UMA 64 GB、Context 4096、全層 GPU、CPU MoE 0、batch 2048、ubatch 1024、threads 4、KV f16、Flash Attention auto、MTP OFF。AllocationOnly の固定短文を各1回、表の順で実行した。生成数は実測で、上限は32トークン。

| バックエンド | モデルキー | 終了コード | GPU 層 | 生成 | リソース / PID 別 GPU メモリ取得 | ADLX VRAM 取得 | ADLX VRAM 最大 (MiB) |
|---|---|---:|---:|---:|---:|---:|---:|
| Vulkan | UnslothOriginal | 0 | 49/49 | 2 | 22 / 22 | 27/27 | 52066 |
| ROCm | UnslothOriginal | 0 | 49/49 | 2 | 20 / 20 | 24/24 | 51682 |
| Vulkan | UnslothPle16 | 0 | 49/49 | 2 | 22 / 22 | 27/27 | 65336 |
| ROCm | UnslothPle16 | 0 | 49/49 | 2 | 15 / 15 | 18/18 | 51684 |
| Vulkan | AgentionRocmFp4FastPle16 | 0 | 49/49 | 2 | 34 / 34 | 44/44 | 64811 |

以下はサンプルごとの最大値。ページ入力やフォールトにはモデル読込中のファイルマッピング由来の値が含まれ得る。

| バックエンド / モデルキー | RAM 使用 / コミット (GiB) | Pages Input / Page Reads / Page Faults (毎秒) | Adapter Dedicated / Shared (GiB) | PID Dedicated / Shared (GiB) |
|---|---:|---:|---:|---:|
| Vulkan / UnslothOriginal | 35.88 / 89.50 | 642989.3 / 1566.0 / 889386.4 | 50.84 / 0.60 | 50.37 / 0.54 |
| ROCm / UnslothOriginal | 36.35 / 89.37 | 702246.7 / 2446.2 / 876214.2 | 50.49 / 0.68 | 50.02 / 0.61 |
| Vulkan / UnslothPle16 | 24.13 / 88.62 | 549872.2 / 1646.4 / 1312542.2 | 63.81 / 14.12 | 63.33 / 14.05 |
| ROCm / UnslothPle16 | 36.19 / 88.45 | 480096.1 / 1811.5 / 2181268.2 | 50.47 / 0.63 | 50.00 / 0.56 |
| Vulkan / AgentionRocmFp4FastPle16 | 35.90 / 101.40 | 713087.2 / 1593.1 / 1514349.2 | 63.29 / 26.54 | 62.82 / 26.47 |

生ログは EVO-X2 の `C:\llama-build\_logs\codex` 以下。各推論ディレクトリに stdout、stderr、resources.csv、gpu-metrics.csv、result.json がある。

- 単体監視 `monitor-physical-smoke-b050f480c0ca40ef975b881eec02c8d9`
- 集計 `physical-memory-inference-43a177847881419eabb149c0b6c2e9d9.jsonl`
- Vulkan / UnslothOriginal `20261123-184107-672-cli-vulkan-b12037-ctx4096-c1033772a5a6`
- ROCm / UnslothOriginal `20261123-184356-581-cli-rocm-b12037-ctx4096-0e6201be05e2`
- Vulkan / UnslothPle16 `20261123-184639-993-cli-vulkan-b12037-ctx4096-311ea7675402`
- ROCm / UnslothPle16 `20261123-184929-142-cli-rocm-b12037-ctx4096-0af5622c8dad`
- Vulkan / AgentionRocmFp4FastPle16 `20261123-185200-026-cli-vulkan-b12037-ctx4096-5fb75dac2f5b`

## b12651 Vulkan で確認したビルド上の制約

| 症状 | 対応 |
|---|---|
| OpenMP 22.1.8 と Clang 20.1.8 の組み合わせを configure が拒否 | VS2022 x64 Native Tools は維持し、Vulkan のコンパイラに VS2026 付属 Clang 22.1.3 を明示する。 |
| CPU 全バリアント ON で Sapphire Rapids の AMX `mmq.cpp` が約7時間32分継続 | 当該ジョブは停止済み。初期ベースラインは `-CpuAllVariants OFF` とし、Ninja に Sapphire Rapids がないことを確認した。長時間化を検出したら実行中のコマンド、Ninja 進捗、PID、CPU 時間、メモリ、ログを保存して原因を調べる。 |
| 長いディレクトリ名で Vulkan シェーダー生成ツールの入れ子の MSVC テストがパス長制限を超過 | clone のパスを維持し、短い未使用のビルド名を選ぶ。`build-b12651-vk` への短縮で解消した。 |

詳細な失敗と成功の記録は [b12651 ベースライン](UPSTREAM-B12651-20261124.md) にある。

## Vulkan IQ3 PLE16 の初回 eval・モデルロード付近の遅延（2026-11-25）

IQ2_S MatVec 実験の Logger OFF TG256 で、A1 初回の run-02 は TG 計測が11.627秒に延びた。最初の eval 完了後に相当する `total − load` は8.509秒で、他の A1 run と近い。併用版 run-08 はプロセス154.163秒、`load time` 143.980秒、TG 計測8.510秒で、追加遅延の大部分は TG 開始前とみられる。両現象の共通原因は不明。

運用者による過去の手動計測でもモデルロード付近の異常低速が複数回あり、一時的な RAM 使用量増加が観測されている。今回の12 run 中に運用者の実機操作はなかった。リソースログがなく RAM 使用量と遅延の関係は未確認。環境改善後に別タスクで原因を調べる。 [生ログ再解析とタイマーの境界](../iq2-s-vulkan-matvec-20261125/README.md#低速2件の生ログ再解析)

## Vulkan IQ3 PLE16 の PP warmup 付近のハードフリーズ（2026-11-26）

作業3-4の M005（Stage 2 b12676、UMA 96 GiB、PP8192／TG256）で、通常監視と RAM 詳細監視が PP warmup 開始報告の直後に途切れ、結果 JSON は空だった。RDP、ping、SSH、物理ディスプレイと USB キーボードの反応が失われ、強制終了後の起動で復旧した。フリーズ直前の観測範囲で RAM、コミット、GPU メモリに顕著な異常はなく、直接原因は未特定。AMD External Events Client Module の停止との因果関係は未確認。

無人再開には新規重大イベントの確認経路が必要。復旧後の SSH ユーザーでは System チャネルがアクセス拒否だったため、残りの計測は開始前に停止した。M001 のロード遅延は独立した作業4の資料として保持する。 [障害記録](INCIDENT-20261126-M005.md)

2026-11-26、運用者による Event Log Readers の追加後、新規 SSH で System／Application の読み取りを再確認した。障害前の測定と復旧後の測定は別ラウンドとして保持する。 [SSH のイベントログ読み取り](EVOX2-ENVIRONMENT.md#ssh-のイベントログ読み取り)


## 作業4で参照する独立した観測

再起動前後の TG 速度差、M001 と Round 3 D のロード遅延、ROCm 短時間の物理 RAM 逼迫は調査候補として保持する。M005 のハードフリーズと AMD External Events の停止との因果関係は未確認。 [run ID・計測条件・ログ](BENCHMARK-MATRIX-ROUNDS-B12651.md#ram-詳細監視と作業4への引き継ぎ)

## 登録 worktree の CMake Git index 警告

Windows の `.git` ファイルがドライブ付き絶対パスを指す場合、CMake がこれを相対パスと解釈し `Git index not found in git repository.` を出す場合がある。`git rev-parse --path-format=absolute --git-path index` で Git が解決した実体を確認する。明示 configure と `BuildOnly` の再生成、CLI の埋め込み SHA、`BuildIdentity=Verified` を照合する。短い worktree と出力名を使い、Windows の長いパス設定は変更しない。 [w54 の両バックエンド検証](BUILD-VALIDATION-20261126.md)

## 2026-11-26 Adrenalin 更新後の backend-op 数値テストの扱い（ソース再確認）

Adrenalin 26.8.1 から 26.11.2（表示ドライバー 32.0.32029.2010）へ更新。TheRock 10.0.0、Vulkan SDK/Loader 1.4.357.0、UMA 96 GiB は維持した。更新前後の6条件の推論比較は完了し、更新後の計測中に GPU リセットは観測されなかった。ただし backend-op の全条件テストや過去の障害条件の再実行はしていない。推論の正常終了は backend-op の安全性や障害解消の証拠ではない。[更新前後の比較](ADRENALIN-UPDATE-COMPARISON-20261126.md)

### 既知の FLASH_ATTN_EXT 障害と現行コード

2026-10-22 の ROCm の障害では DKQ=64、logit-softcap 有効のケースが上位の対応判定を通過し、GPU カーネルの NO_DEVICE_CODE / trap に到達した。HIP launch failure、LiveKernelEvent 141（WATCHDOG-20261022-0244.dmp）、画面・RDP の応答停止が観測された。trap と watchdog の直接の因果関係はダンプ解析で確定していない。[当時の記録](../BUILD-ROCM-WINDOWS.md#backend-tests)

現行製品 SHA `9ae819d5be4fe9861d2aa8547983aed801c437ac`（upstream b12651 ベース、b12696 のビルド元と推論ソース一致）を静的に再確認した。

- [fattn-mma-f16.cuh L1977-L1981](https://github.com/ariera-j/llama.cpp-evox2-windows/blob/9ae819d5be4fe9861d2aa8547983aed801c437ac/ggml/src/ggml-cuda/fattn-mma-f16.cuh#L1977-L1981)：MMA F16 カーネルは `use_logit_softcap && !(DKQ == 128 || DKQ == 256 || DKQ == 512)` の場合に NO_DEVICE_CODE を実行して return する。
- [fattn.cu L672-L683](https://github.com/ariera-j/llama.cpp-evox2-windows/blob/9ae819d5be4fe9861d2aa8547983aed801c437ac/ggml/src/ggml-cuda/fattn.cu#L672-L683)：softcap に関する head size の拒否判定は `mask && mask->ne[2] != 1` の内側にある。
- [fattn.cu L762-L766](https://github.com/ariera-j/llama.cpp-evox2-windows/blob/9ae819d5be4fe9861d2aa8547983aed801c437ac/ggml/src/ggml-cuda/fattn.cu#L762-L766)：AMD WMMA の MMA F16 選択は GQA、head size、実効 batch 等に依存する。softcap と DKQ の組み合わせをここで独立に拒否していない。

このため、対応判定と実カーネルの契約の不一致が残る可能性がある。旧障害ケースが現行ビルドで実際に同じ dispatch に到達するかは未実行・未確認。ドライバー更新によって launch failure 後のエラー処理、GPU リセットからの復旧、画面/RDP/OS の応答性が改善する可能性はあるが、明示的な trap 経路そのものをドライバー更新で修正したとは判断できない。障害の再現性と復旧性はいずれも未確認。

### 今後の運用（自動実行禁止は維持）

| テスト範囲 | 扱い |
|---|---|
| 全演算の一括実行、広範囲 sweep | 禁止を維持 |
| FLASH_ATTN_EXT 全条件、既知の危険ケース | 実行しない。必要な修正と別途レビューを先行 |
| ビルド直後の自動 backend-op テスト、`-RunBackendTest` | 禁止を維持 |
| 実装対象の演算・型・形状を明示した限定数値テスト | ソース・dispatch・フィルターの実効範囲をレビューし、運用者の個別承認後にのみ実行を検討 |

限定テストは過去に Vulkan ROCmFPx で r6 150/150、b12651 159/159 の PASS 実績がある。ただし HIP または新ドライバー下の安全性を示すものではない。[r6 S2](../R6-ROCMFPX-S2-IMPLEMENTATION-2026-10-25.md)・[b12651 Stage 2](../B12651-STAGE2-ROCMFP4-VULKAN-20261124.md)

次の D0（2026-11-26 時点の計画記録。D0 は 11/27 製品採用・11/28 最終回帰完了）ではソース実装とケース表を先にレビューし、D0-2 の限定 GPU 数値検証を別途承認する。小規模な GET_ROWS のみを対象とし、対象外ケースが実行されないフィルター、期待件数、CPU 参照比較、タイムアウト、プロセス・RAM/コミット/GPU 回復、イベント監査を事前に確認する。既存の安全閾値を変更せず、異常終了、SSH 切断、GPU エラー、重大イベント、資源回復不良では後続テストを停止してログを保全する。自動再試行、TDR 設定変更は行わない。今回の記録は将来の個別承認の代わりではない。[D0 の実装計画](../ROCMFP4-HIP-PORT-REVIEW-2026-11-26.md)・[AGENT-RULES](AGENT-RULES.md)

FA の対応判定と dispatch の整合性修正は、Gemma 4 HIP FA の候補 #32901 / #33045 と併せて将来の独立調査候補とする。これらの PR が旧障害を修正するとは未確認。D0 に混在させない。今回は文書と静的ソースの確認のみで、実機の backend-op テスト、ビルド、推論、ソースや運用ルールの変更は行っていない。

## 2026-11-27 D0製品採用後のROCm IQ3の配置とメモリ

host配置制限付きROCM-002を採用した。旧D0でOriginalのjoined PLEがROCm_Hostに移り、ロード中に仮想メモリ枯渇とROCmエラーが発生した記録を保持する。最終版ではOriginal 4kでCPU配置・正常応答が復帰した。UMA 96 GiBのロード中には空きRAMが一時3.691 MiBまで低下し、空き1 GiB未満を20サンプル観測した。終了監査は通過した。PLE16の4k・64kはROCm0配置を支持するバッファ容量を維持した。限定GPUテストの合格範囲はIQ4_NL GET_ROWSのみ。 [採用記録](../B12651-D0-5-HIP-IQ4NL-GETROWS-INTEGRATION-20261127.md) · [Original失敗時](../B12651-D0-4C-ORIGINAL-HIP-IQ4NL-GETROWS-20261127.md) · [Original再確認](../B12651-D0-4D-4-HIP-IQ4NL-GETROWS-ORIGINAL-20261127.md)

## 2026-12-05〜12-06 HIP-I3 / HIP-4 で確認された既知問題と安全制約

- **旧 IQ3（`UnslothOriginal`）`UMA96GB / --load-mode none` の物理 RAM 枯渇リスク（`B1-2E-E`、`BL-MEM-01` / `BL-MEM-02` `OPEN`）**: `B1-2E-E` では速度計測自体は `Status: OK` / `ExitCode: 0` で完走したが、ロード中に空き物理 RAM が最小 **`4.36 MiB`**（`4,575,232 B`）、`4 GiB` 未満が **`79` サンプル**観測された。速度計測 PASS と安全床逸脱を区別し、**当該条件（旧 IQ3 / `UMA96GB` / `--load-mode none`）での無人再計測は禁止**とする。なお、標準計測経路（`Invoke-BenchmarkMatrix.ps1` / `Measure-LlamaCli.ps1` / `Monitor-Evox2RamDetail.ps1`）には**実行中の 4 GiB 床による自動強制停止が未実装**（`BL-MEM-01` `OPEN`）である。[HIP-I3-B1-2 検証記録 §4](../B12651-ROCMFP4-HIP-I3-B1-2-VALIDATION-20261205.md#4-旧-iq3-計測b1-2e-eの重要な安全条件逸脱)
- **同期大口 GPU 割当中の監視停止遅延リスク（`BL-MEM-03` `OPEN`）**: `hipMalloc` 等による単発大口割当の途中では監督監視による途中停止が間に合わない可能性がある。
- **計測・監視・PowerShell 周辺の既知制約（個別実験回避済み・共通ツール未反映）**:
  - `hipEventElapsedTime` が `hipSuccess` のまま微小負値を返す現象（`BL-CLK-04` `LOCAL_FIX_ONLY`）。
  - Windows 定常イベント（`Security-SPP` 16384/16394、`SecurityCenter` 15、Windows Update Defender 更新）による不要 HOLD および性能外乱（`BL-EVT-01..05` `LOCAL_FIX_ONLY` / `OPEN`）。
  - PowerShell 5.1 における `ConvertTo-Json` 巨大オブジェクトハング（`BL-PSB-01`）、`Start-Process -PassThru` の `.Handle` 未取得による `ExitCode` 欠測（`BL-PSB-02`）、`cp932`/UTF-8 不整合による JSON 破損（`BL-PSB-04`）。
- **詳細台帳・障害台帳への参照**: 全 42 件（`OPEN=15`, `PARTIALLY_RESOLVED=15`, `LOCAL_FIX_ONLY=10`, `RESOLVED=0`, `NOT_VERIFIED=2`）は [計測・監視・実機運用改善 BACKLOG](../BENCHMARK-AND-MONITORING-BACKLOG-20261206.md)、異常再起動・ハードフリーズ台帳は [EVOX2-UNEXPECTED-WINDOWS-RESTART-INCIDENT-LOG.md](../EVOX2-UNEXPECTED-WINDOWS-RESTART-INCIDENT-LOG.md) を参照する。

## 2026-12-06〜12-07 HIP-5B-3 で確認された既知制約と未解決事項

- **CIM タイムアウトおよびレジストリアクセス拒否（3B / 3B-R1）**: `evox2-runner` によるディスプレイクラス保護キー列挙のアクセス拒否、および `Win32_VideoController` / `Win32_Process` の CIM 3 秒タイムアウト（`HRESULT 0x40004`）が発生。R2 以降は非 CIM 経路（SetupAPI / DXGI / `GetPerformanceInfo` / ネイティブプロセス列挙）および SCP＋`-File` 実行へ移行した。
- **R3 高精度 run の SSH タイムアウト（`ReadToEnd` 仮説）**: `[Console]::In.ReadToEnd()` を用いる平文 stdin 経路で stdout 0 B・65 秒タイムアウト（exit 124）が発生。Antigravity Opus 独立調査で EOF 待ち（H1）を最有力原因と特定し、R5 以降は SCP＋`-File` 経路へ移行した。
- **R8 停止中の PowerShell 異常メモリ消費（Application 47202 `RADAR_PRE_LEAK_64`、原因未確定）**: 2026-12-06 22:42:46 JST に `Windows Error Reporting` EventID 1001（`RADAR_PRE_LEAK_64`, `powershell.exe`）が記録され、運用者がタスクマネージャで異常なメモリ使用状況を確認した（手動残留解消後に 13% へ低下、翌日 12-07 朝に Defender 更新を確認）。R10A の静的調査により、R8 `build-final.ps1` の ABI 正規表現処理（39 API × 最大 2 所有元での `Get-Content -Raw` 再読込と複数行 `\s+`/`\s*` 走査）が有力な原因候補と整理されたが、**根本原因は未確定**（旧 R8 の再現調査は BACKLOG 管理）。R9 ビルドおよび現行 live 候補から当該処理は除外されている。
- **R10A〜R10B-R2 で確認された制約（2026-12-07）**:
  - **ACPI-WMI Method 2 の通常権限アクセス拒否**: `evox2-runner` での `Get-Evox2PModeMetadata -DirectOnly` は既知の `WmiOpenBlock` Win32 error 5 で失敗する（R10B-R1 確認）。既設 `\Evox2\PModeProbe` タスク経由の取得は正常（単発・定常 2 回 PASS）。
  - **B3-2 連続 GPU 観測の時間制約**: `Get-Counter`（1,153 ms）は native PDH（0.1–3 ms）へ置換して値の一致を確認済みだが、R10B-R2 再試験で `gpu-host` 内部が 995 ms（うち P-MODE タスク 720.8 ms、Ready 確認 18.7 ms、PDH 3 ms、毎観測の boot/SHA-256/DACL 照合 ~251 ms）となり、応答期限拒否で HOLD（発行・受信 QPC 未保存のため個別分岐は未確定）。またタスク終了直後にスケジューラが一瞬 `Running` / `0 instance` を返す過渡状態を確認し、`Ready` かつ `0 instance` の両条件待ちへ修正した。設計比較は [GPU 観測設計再評価](../ROCMFP4-FAST-PLE16-HIP-5B-3-R10-GPU-OBSERVATION-DESIGN-20261207.md) を参照。
  - **PowerShell observer のコールド起動メモリ増分**: Windows コールド起動時に約 3 MiB → 約 78 MiB へ増加し 64 MiB 上限に抵触したため、PS observer に限り ready まで最大 750 ms かつ Private/WS 各 128 MiB 絶対上限を適用し、ready 後の 64 MiB 増分上限を維持する。

### 通常権限で取得できない WER 情報の運用者による読み取り専用補完手順

`evox2-runner` の通常権限では、`Windows Error Reporting` EventID 1001 の原 XML に含まれる `StorePath` 配下の `Report.wer` 等がアクセス拒否となり、発生時刻や対象実行ファイルを直接照合できない場合がある（R10A-R1/R2 の `AppTermFailureEvent` 47220/47274/47314/47401 で実証）。この場合は以下を守って補完する。

1. **エージェント側の限定特定**: まず通常権限のイベント監査で対象レコードの `EventRecordID`、`ReportId`、`StorePath`（および添付ファイル名）を特定し、確認が必要な 1 件の `Report.wer` パスだけを運用者へ提示する。
2. **運用者による読み取り専用確認**: 運用者が管理者 PowerShell で**対象ファイルのみ**を読み取り専用で参照し、`IntegratorReportIdentifier`（原 XML の `ReportId` と照合）、`ReportIdentifier`（`StorePath` 末尾と照合）、`EventTime`（FILETIME）、対象実行ファイル名等の必要項目のみを抽出して提出する。
3. **禁止事項**: WER フォルダの ACL 変更、`evox2-runner` への管理者権限付与、WER 設定・サービスの変更、ファイル削除は行わない。
4. **帰属と処置の記録**: 提出された `EventTime` が現 boot より前の過去事象であり、`ReportId` / `StorePath` が一致する場合に限り、当該レコード群を個別処置として記録する。別件の未処置イベントへ包括適用しない。また、運用者提出値であることを明記し、エージェントによる独立ファイルハッシュ検証済みとは区別して記録する。

## 2026-12-08 HIP-5B-3B-R10B-R3A〜R4 および限定設計調査で確認された制約

- **R3A 共有 ZIP の所有グループ問題**: R3A レビュー ZIP 配置時のモードは `0640` だったが所有グループが `antigravity`（期待 `evox2-handover`）であり、`pochi` から読取り不能だったため運用者が手動で `0644` へ変更した（ZIP 内 SHA-256 は一致）。モード設定の不備ではなく共有先所有グループ確認の不足として記録し、今後の配置では `0640` と所有グループ `evox2-handover` の両方を確認する（[RUNBOOK.md](RUNBOOK.md#共有-handover-配置時の確認手順2026-12-08-追記)）。
- **現 boot（72414）の WER 117 レコード・Application 47474・System 72606〜72608**:
  - R3B で現 boot の WER 再掲 117 レコード（LiveKernelEvent 33 組、BlueScreen 5 組、Explorer 1 組の計 39 組）を前 boot（Application `47400–47438`）の `ReportId`・`StorePath`・種別と個別照合し、運用者の個別処置承認を取得した（117 件の新規 GPU 障害と誤記しない）。
  - LiveKernelEvent 141 の Application `47474` について管理者 PowerShell で読取りを 2 回実施したが対象メタデータは取得できず、2 回目ではファイルサイズ `37,392 B` のみ確認（**原発生 FILETIME は未取得**）。過去レポート一致による個別処置と原発生時刻・原因の確定を区別する。
  - R4 で新たに確認された System `72606`（BITS start type 変更）、`72607`（Amcache hive access history）、`72608`（BITS start type 変更）は次回実行前の個別処置対象である。
- **R4 HOLD の直接要因と次工程設計**:
  - 現行の制御 EOF 経路では worker 停止後に回復観測 0 点で HOLD へ遷移する（`RECOVERY-DESIGN` で 15 件中 1 件の設計差として確認）。
  - 実際の SSH 切断後も Windows 側だけで停止・回復・証跡保存を完了できる構成は未実証（次工程では SSH 経由自動起動＋Windows 側単発監督＋有界な制御失効通知を第一候補とする）。
  - 短命 worker の実効 DLL 採取と閉包照合（CRT/OpenMP 含む）が未適格化（`DLL-DESIGN` で 17 件中 9 件の設計差を確認）。次工程では R9 後継 EXE でのプロセス内 DLL 採取・ACK なし（`INTERNAL-CENSUS-DESIGN`）を第一候補とする（現時点では設計のみで未実装・未ビルド）。

## 2026-12-09〜12-10 HIP-5B-3B-R11A〜R11D-2-R2E で確認された制約・環境変化

- **同期 P-MODE 取得の 1,000 ms 抵触（R11D-2 / R11D-2-R1）**: 案 A の既存高速化処理を維持した状態で `\Evox2\PModeProbe` タスク応答が `1,047.3044 ms`（R11D-2, GPU host 合成幅 `1,139 ms`）および `1,037.3035 ms`（R11D-2-R1, 合成幅 `1,125 ms`）へ延び、GPU の `1,000 ms` 条件に抵触（native PDH は両方 `4 ms`、GPU なしでも再現）。R2A 以降は **案 B（GPU/P-MODE 独立観測）** へ移行した。
- **R2E 正式 `small-2-valid` の WER 再掲 39 件による HOLD**: worker 退出後の回復中に Application `48293`–`48319`（WER 27 件、最終取得 `48293`–`48331` の 39 件）を既存ルールが `safety_hold`（`unqualified event`）と分類し HOLD。39 件すべてが R3B 保存表の旧 Application `47400`–`47438` と `ReportId`、`StorePath`、事象種別、P1 で一致（`LiveKernelEvent` 33、`BlueScreen` 5、`AppTermFailureEvent` 1、新規 System 差分 0）。原発生 FILETIME 全件再取得・新 RecordID 個別処置は未実施のため R2E HOLD は不変。
- **Windows Update（2026-12-09）および RAMMap 環境変化**: `KB5135566` / `KB5137299` 適用で OS build `26300.10075` → `26300.10248` へ更新。初回再起動後にアイドル時メモリ使用率が通常 `16–17%` から `25–26%`（使用中 `8.2 GB`、WebView2 5 プロセス計約 `78 MB` 等）へ増加し、R2A 作業中の追加再起動で `18%` へ低下。RAMMap `Active` 列の減少約 `2.285 GiB`（`8,270,320 → 5,874,468 KiB`）の約 `97.7%` は `Metafile`（`1,438,468 → 265,704`）、`Paged Pool`（`995,032 → 336,640`）、`Nonpaged Pool`（`1,375,388 → 865,388`）の減少による。Update 後処理残留の可能性はあるが因果関係未確定、追加再起動後も P-MODE 取得は約 1 秒を要しており、メモリ増加と P-MODE 遅延の同一原因根拠は不足（R8 PowerShell 異常消費とは別の観測事象）。詳細は [R11〜R2E 累積記録 §4](../ROCMFP4-FAST-PLE16-HIP-5B-3-R11-R2E-CUMULATIVE-20261210.md#4-windows-updaterammap-環境変化運用者報告) を参照。

## 2026-12-11 HIP-5C-2B / PMODE-FRESHNESS-1/2 で確認された制約・知見

- **Windows Update（2026-12-11）**: `KB5143579` 適用成功により OS build `26300.10248` → `26300.10251`（boot `74315`, LUID `luid_0x00000000_0x0000d880`, GPU driver `32.0.32029.2010` 不変）。更新後の正式ベースライン（`HIP-5C-2B` R3/R4）取得に成功した。更新と R1 の commit 超過との因果関係は未確定。
- **実験間イベントと WER 限定読み取り**: 再起動後の WER 原報告 4 組の限定読み取りを実施（3 組は現 boot 前、`48866/48867` は現 boot 後の Edge Update 新規障害 `0x80070002` で個別承認処置）。追加 WER 39 件は既存 `EventAudit` で固定台帳一致の再掲。実行中新規イベントは全正式 run で `0`。
- **R1 system commit 増加上限超過 HOLD**: R1 第 1 プロセスで `system commit growth limit exceeded` により停止（閾値 `10,753,970,472 B` 超、stop latch から 50 ms で退出）。逸脱フレームは停止通知に置換され実測バイト値欠測（増加分の帰属未確定）。R2 オフライン調査後、上限・メモリ計画を変更せず R3/R4 で再開し、正式 3 プロセスで再発なし。超過フレームの実測値保全は BACKLOG へ記録。
- **P-MODE `LastRunTime` 秒単位衝突と限定修正（`PMODE-FRESHNESS-1/2`）**: R3 第 2 プロセスで `connect.py` の `confirm_host_before_probe()` が `self.due["pmode"]` を設定しないため admission 観測直後に即時再発行（`635.801 ms` 後）し、`IRegisteredTask.LastRunTime` の秒未満切り捨てにより同一秒（`20:53:32`）衝突が発生して HOLD となった。`connect.py`（`self.due["pmode"] = r1.tick() + PMODE_POLL_INTERVAL_MS` による通常 `1,400 ms` 周期維持）および `PModeTaskObservation.ps1`（同一秒時のみ秒境界待機 `+20 ms`、残余予算 `< 500 ms` 拒否、`Get-PModeDynamicPreCheck` 再取得）を限定修正し、`PMODE-FRESHNESS-2`（同一秒待機 `467.9 ms`・応答 `1,013 ms`、実 connector `1,401 ms` 間隔、現 boot B3-2 3 起動再取得）で適格化 PASS・正式採用した（先行 2 セッションのハーネス起因 HOLD も保全）。既存 `2,500 ms` 期限・`4,500 ms` 欠落上限・鮮度判定・安全契約・保護済みタスク/ACL は無変更。

## 2026-12-11 STARTUP-CHECK-1-R3B 起動時点検ツールで確認された既知制約

- **WER 候補抽出の `event_type` 欠測**: `tools/evox2/startup-check/` R3B の実機確認で、43 件の WER 原報告候補すべてについて `event_type` が `null` となることを確認済み（原 XML の `EventName` 抽出改善は BACKLOG）。WER 候補統合結果を正式な同一性証明・既知再掲判定・管理者読み取り許可として扱わない。
- **OS レジストリ `ProductName` 表記差**: Windows 11 26H2（実 build `26300.10251`）でもレジストリ `ProductName` は `Windows 10 Pro` を返すため、原値を保持し `CurrentBuild`/`UBR` と併記する。
- **`AppXDeploymentServer` 2562 のメッセージ欠測**: 通常権限 `ai` で `Application 48938–48943` のメッセージが取得不能（`missing_msg_count=6`）となり `is_complete_clean_delta=false` となる。原 XML は取得済みだが、`Convert-Evox2StartupEvents.py` は不完全入力として拒否する。
- **別ユーザー実行時の Git `dubious ownership`**: 実行ユーザー `ai` と clone 所有者 `evox2-runner` が異なるため `git status` は exit 128 となる（`safe.directory` や ACL 変更は禁止し、`skipped_ownership_mismatch` として扱う）。

## 2026-12-12 HIP-5C-2C-B で確認された制約・知見

- **B-3 新規バイナリ初回起動遅延と初期手順不整合（HOLD 保全・正式手順で PASS）**: B3-2 適格化（1〜3 回目）および診断版・通常試作版の初回起動（`diag-small-valid-r2`, `norm-small-valid`）で `resource sample missing`・`required producer stale` による HOLD が発生した。OS/Defender の初回スキャンは推定要因であり直接的な因果関係は未確定。初期手順時の `runtime_env` 不一致・`ExternalLease` heartbeat 接続不整合・SSH 起動時の環境変数未設定を解消し、既存監督・安全閾値・期限を変更せず確立済み 6 環境変数・`ssh_control_driver.py`・`ExternalLease`・`check/recover` 正式手順で再開して B3-2 および GPU 数値検証 7/7 PASS を達成した。旧 HOLD 原本・両 lock は変更せず保全している。
- **B-5 B2 起動前補助 P-MODE 読取り失敗**: 直接モジュール読み込みが既定のスクリプトポリシーで拒否され、`RemoteSigned` 読み込み後の単独呼び出しもトレース変数未初期化で停止したため、既存の正式 P-MODE observer（`ready/sample/shutdown`）で確認を完了した。
- **B1 第 3 steady 点 `8.4285 ms`（CV `6.618%`）**: B-4 の `ops.csv` と `journal.jsonl` から原因は確定できなかったが、除外せず全 120 点に採用した。
- **FAST MMQ カーネルの静的リソース所見**: `fast_mmq_gemm_wmma` は `VGPR=256`、`VGPR spill=3`、`LDS=24,192 B`。VGPR 削減・タイル最適化・F16 代替案は初回製品統合後の BACKLOG 候補として記録する。

## 2026-12-12 HIP-5C-2C-C-3〜C-4-R7 で確認された制約・知見

- **F1 起動時の `backend_setup` 監視鮮度切れ（R4 HOLD / R5 原因絞り込み）**: R4 の F1 初回起動で `admitted -> worker_bound` 間が `2,328 ms` 空き `resource sample missing` により停止（演算未到達）。R5 の非 GPU 計時により、プロセス作成・パイプ初期化・所有権確定区間の遅延 `2,288 ms` まで絞り込んだが、無害 CPU 子では再現せず根本原因は未確定（待機契約付き起動機構が未実装のため F1 正式 GPU 数値検証は未完了）。
- **Watch 停止通知後の CLI 起動（R5 HOLD → R6 Win32 Job・STOP 連携で遮断）**: R5 では Matrix 準備中に `System 75238`（SCM 7040, BITS）が発生し Watch が STOP 通知を出した約 `8.536` 秒後に CLI が起動した。R6 で初期スレッド停止作成＋解放直前監査＋Win32 Job 回収を実装し、`System 75244` 検出時に 0.481 秒で解放せず回収して起動点で遮断した（待機 PID 作成前にも Assert を置く `followup-pre-create-gate.patch` を保全）。
- **SCM `7040`（BITS 開始種別変更）の R7 限定処置**: R7 の 32k OFF/ON 探索では、管理者転送監視（5 秒周期、OFF 55 件・ON 46 件すべて転送 0・対象更新プロセス 0）を併用した上で、原 `EventAudit` 判定・原 XML 付きで BITS 7040 往復 2 件のみを R7 停止数から除外した。通常 `EventAudit` の恒久ルールは変更していない（過去 HOLD・旧 lock・既存監督原本は無変更）。
- **32k 探索計測と未評価項目の区別**: `C-4-R7` 32k（`29,557` tokens, `MTP OFF`）の PP `268.68 → 508.33 tok/s`（`1.891953×`）は各条件 1 試行の探索的結果であり、TG（生成長 `614` vs `567`）の厳密同条件比較・再現性・MTP ON・F1 正式 GPU 数値・実モデル品質（PPL/検索/要約/64k）は未実施。詳細は [HOLD-CUMULATIVE-RECORD.md](../../../tools/evox2/experiments/hip-5/fast-mmq-product-2c-c/hold-cumulative/HOLD-CUMULATIVE-RECORD.md) を参照。

## 2026-12-13 HIP-5C-2C-D1〜E-1 で確認された制約・知見

- **D1 監視 `transfer-heartbeat.json` 読み取り競合候補（R2 試行 4 HOLD）**: `D1-R2` 試行 4 の PP 途中で Event Watch が `transfer-heartbeat.json` 読み取り時に `Permission denied` を記録し安全停止した（直前の BITS・更新転送サンプルは 0 件）。管理者監視 `Watch-Transfers.ps1` の `File.Replace` と `model-events.py` の `read_bytes()` の並行動作が原因候補だが、根本原因は未確定（R2 試行 4 HOLD 保全、独立 `MONITORING-BACKLOG.md` へ移管）。
- **F1 人工環境変数制限と `amdhip64_7.dll + 0x472fd0` クラッシュ（D-2B〜D-2E）**: 最小子環境での `f1-host.exe` 実行（`D-2B`）で `amdhip64_7.dll + 0x472fd0` の `0xC0000005`（`alloc_ctx_tensors_begin` 直後 `ggml_backend_cuda_buffer_init_tensor`）が発生。ユーザー環境変数 4 点（`TEMP`, `TMP`, `LOCALAPPDATA`, `USERPROFILE`）の追加により `D-2E` で解消したが、4 変数の個別必須性および `amdhip64_7.dll` 内部の根本原因は未確定（正常ユーザー環境の継承を前提とし、不要な人工環境変数剥離を避ける）。
- **QPC 同一 tick による厳密順序判定問題（D-2E → D-2F）**: `D-2E` で数値比較後の `QueryPerformanceCounter` が同一 tick となり厳密不等号判定で `ExitCode=1`（`DIAG_QPC_FAIL_PRESERVED`）となった。`D-2F` の非診断最小修正ホスト `f1-host-qpcfix.exe` で解消し正式 F1 PASS を達成した。
- **`ROCm_Host` compute buffer サイズ不一致警告**: 既存環境で観測される `ROCm_Host` compute buffer サイズ不一致警告について、背景・影響範囲の整理を継続監視項目として保持する。
- **遠隔監督の複雑化と手動承認コスト**: 遠隔監督の複雑化と手動承認コストを踏まえ、通常のベンチマークは既存手動計測スクリプトを優先し、新規遠隔監督システムの開発は当面行わない（ローカル手動計測と ThinkPad 上の並行開発を活用する）。
- **PPL 計測での `FAST_PP_MMQ` 診断ログと `-lv 4` 要件（`D4A01` HOLD → `D4A02` 解消）**: `common/common.h` の既定 `verbosity = 3` (`LOG_LEVEL_INFO`) に対し、`common/log.cpp` は `GGML_LOG_LEVEL_INFO` を `LOG_LEVEL_TRACE` (`4`) に割り当てるため、`llama-perplexity` で `FAST_PP_MMQ` 診断ログを出力するには `-lv 4` の明示指定が必要（`D4A01` Step 1 HOLD 保全、`Ppl-R1.ps1` で `-fa on -lv 4 --fit off` へ修正し `D4A02` Step 1/2 正常取得）。
- **`llama-perplexity` での `PerfMon Partial` と `ROCm_Host` 警告（`D4A02`）**: `D4A02` 全 6 Step で `PerfMonPidGpuStatus` に `Partial` が混在（`NativeMemoryStatus` / `PerfMonSystemStatus` は `Complete`）し、全 Step の `stderr.log` で既知の `ROCm_Host` compute buffer サイズ不一致警告（各 2 行）を確認・保全。また実行中の `Application` 増分として Step 3 `50464`（WER `1001` `RADAR_PRE_LEAK_64`, `llama-perplexity.exe`）および Step 5 `50466`（`Security-SPP 16384`）を確認（正式 `EventAudit` 未実施・`PerfMon Partial` のため安全監査を無条件 `PASS` と扱わない）。

## 2026-12-15 HIP-5C-2C-D5B-2A〜D5B-2B-R1 で確認された監視・計測上の制約

- **Delivery Optimization の完了済み残存接続（実転送 0 との区別）**: 管理者 PowerShell で確認した結果、BITS Edge Component Updater は `Transferred`（`15,253/15,253 bytes`）、Delivery Optimization は 15 件すべて `Caching`、うち完了済み 1 ファイル（`32,236,168/32,236,168 bytes`）で `HttpConnectionCount=1`・`CacheServerConnectionCount=1` が継続していたが、30 秒間の累積ダウンロード量 `127,675,818 bytes`・アップロード量 `0 bytes` は不変、Downlink/UplinkUsageBps `0`、実行中・待機中 DL 全 `0` だった。残存接続と実転送は区別すべきであり、SSH からは全ユーザー BITS / DO 照会に制約があるため権限を拡大せず管理者対話環境での読み取り確認を維持する（今回は運用者の限定的確認に基づき計測継続。自動安全判定基準は変更していない）。
- **Preflight HOLD 時の監査 JSON 消失（`Invoke-D5B.ps1`）**: `Invoke-D5B.ps1` の `finally` 処理により、Preflight HOLD 時にも一時監査 JSON が削除され、エラー表示が案内する JSON を運用者が確認時点で参照できなかった（改善候補を `BACKLOG` に記録）。
- **PP 監査カーソル引継ぎ修正（`D5B-2B-R1`）**: `Invoke-PP.ps1` に `-SystemBefore` / `-ApplicationBefore` を追加し内部 Preflight へ伝播（既定値 `76073`/`50772` 維持、最新カーソルへの自動更新なし。PS 5.1 構文・UTF-8 BOM・引数伝播 PASS）。
- **ローカル手動計測の優先維持**: SSH から取得できない管理者情報が引き続き存在するため、新規監督システムや権限変更を行わず既存の手動計測方式を優先する。

## 2026-12-18 HIP-5C-2C-D5C で確認された制約・既知問題

- **無人監視 `eval-verdict.json` 置換競合（`R3B-R4` / `RETEST4` `HOLD`・後回し）**: Windows 実機で削除共有あり（共有マスク 7）の読み取りハンドルを常時保持した状態では、Python `os.replace` の 11 回リトライ（150 ms 予算）すべてが `WinError 5` となることを直接再現（8 ケース中 7 PASS / 1 FAIL）。無人自動計測の置換競合修正は後回しとし、有人計測方式を優先する。
- **PowerShell 5.1 `Dictionary[string,string]` での `$null` 空文字変換（`D5C-2A` `ENV-NULL-FIX` で解消）**: PowerShell 5.1 では `Dictionary[string,string]` インデクサーへの `$null` 代入が `""` に変換され、`LLAMA_ARG_SPEC_TYPE=""` が `llama-cli` の引数解析エラー（`exit 1`）を起こす。`[NullString]::Value` を使う限定修正で解消し、24/24 null 未定義を確認。
- **旧 ROCmFP4 MTP ドラフト GGUF と upstream `w72` (`b12708`) の非互換（`D5C-3A/3B` で派生 GGUF により回避）**: 原本 `Qwen3.8-Flash-Next-MTP-ROCmFP4-FAST.gguf`（2026-09-04）は ① `output_hc_{norm,down,up}.weight` 命名、② `qwen4exp.attention.compress_ratios[48]=0` の 2 点で upstream PR #29761 ベースの `w72` と非互換（①で `blk.48.nextn.hc_head_norm.weight not found`、②で `graph_mtp:643` の `GGML_ASSERT(buffer)`）。原本無改変の派生 GGUF（**QSA `ratio=4`**, 34/34 テンソル SHA-256 一致）で解決。なお QSA `ratio=4` は r5/r6 の dense MTP (`ratio=0`) と同一条件ではない。
- **64k MTP ON 計測での 480 秒壁時計制限到達（`D5C-3B-R1` で 900 秒化）**: `d5c3b-64k-p1-off-001` は PP 86%（`53,248` tokens）で `wall_deadline_exceeded`（480 秒）により正常停止した。64k セルのみ壁時計 `900s`・RAM 詳細監視 `930s` へ限定修正した（8k 短診断は `480s`/`510s` 維持）。
- **64k ROCm MTP ON での大幅な PP 低下と生成本文差（`D5C-3B` 第 1 ペア・原因切り分け待ち）**: D3 (`MTP OFF`) 比で 64k PP が MMQ OFF `-47.57%`（`236.39 → 123.94`）・MMQ ON `-60.89%`（`413.92 → 161.89`）と大幅に低下し、TG 伸びも `+10.7%`（`10.04 → 11.11–11.12`）に留まった。また MMQ OFF/ON 間で生成本文に差異あり（品質未確定）。次回 `D5D`（Unsloth IQ3 PLE16 変換モデル × `w72` MTP OFF/ON）で切り分ける。
- **`OFF-002` の Windows Update / 既知 WER 再掲および `ON-001` の `Security-SPP` 定常イベント**: `OFF-002` は実行中 `Sys 76927->76950` / `App 52170->52225` 発生のため参考計測扱い。`ON-001` の `App 52226` (`Security-SPP 16394`) / `52227` (`Security-SPP 16384`) は原 XML で既知定常イベントと確認済み。

### 2026-12-19 D5CD 計測と残件

- **D5C**。QSA MTP ON 64k、MMQ OFF/ON 各3回で PP 124.19→161.93 tok/s（+30.38%）。品質に基づく製品採用 HOLD は継続。p2-off-002 は採用性能値を保持し、RAM 回復 AboveTolerance（+154.14 MiB）を併記。 [確定記録](../ROCMFP4-FAST-PLE16-HIP-5C-2C-D5C-FINAL-20261219.md)
- **D5D**。w73 の ratio ガードで Unsloth Dense MTP の短文・64k が完走。未修正 w72 での Unsloth ratio=0 障害は未再現。w73 Dense/QSA の 64k 終了時の ROCm0 compute buffer 不一致は未解明。FAST 短文対照は w72。w73 FAST 回帰と短文 QSA の PP 前遅延の内訳は未検証。 [実測記録](../ROCMFP4-FAST-PLE16-HIP-5C-2C-D5D-20261219.md)
- **監視**。Application WER 1001 の 39/39 件再掲は運用者の ReportId 照合報告。現時点で恒久的な自動判定・抑制設定は未特定。安全停止と品質レビューの将来分離、既存 `os.replace` HOLD およびロード区間の残件は BACKLOG に記録。 [D5CD 残件](../BENCHMARK-AND-MONITORING-BACKLOG-20261206.md)

### 2026-12-20 E2C2 有人計測・R1D-R1 後の監視終了競合とイベント所見

- **監視終了競合（`monitor_ended`）の再発（ソース修正採用・実機配置未実施）**: `R1D-R1` の `Invoke-Attended.ps1`（`f4082d7e...`）反映後も、`e2c2-b07-1114a-off-001`（CLI OS 終了時刻は STOP 判断の約 `21.4 ms` 前）および `e2c2-b07-1025a-off-001`（CLI OS 終了時刻は STOP 判断の約 `18.3 ms` 後）で再発した。**2026-12-23 追記（`M-01-SAVE`）**: 保持ハンドルと完了証跡（`resources.csv.complete.json`）を照合する新終了ライフサイクル修正を正式採用・GitHub `main` 保存し、`M-01` を `CLOSED`（修正採用・非 GPU 検証完了、Windows PS 5.1 非 GPU `D1`〜`D7` 全 PASS）とした（[M-01 記録](M-01-MONITOR-LIFECYCLE-20261223.md)）。過去事例の通知順序・時刻差の根本原因は未確定であり、過去の HOLD は再分類しない。また正式ランチャー・監視ツールの実機配置・有効化、`TOOL-PINS` 更新、有人対話セッションでの正式 Run、実 ADLX/WDDM GPU 計測、生存したまま採取停止する監視への heartbeat 対策は未完了。
- **WER 39 件照合の制約保持**: `Application 53401–53439` の既知 WER 39 件について XML 識別子 `39/39` 一致を確認したが、`Report.wer` 本体の再読取り未実施という制約を保持する。
- **イベント・回復・警告の観測**: `b07-1113b-off-001/002` で `SecurityCenter ID 15`（Windows Defender `SECURITY_PRODUCT_STATE_ON`）、`b07-1114a-off-001` で `edgeupdate ID 0`（`Service stopped`）、`b07-1110a-on-001` で `System 78668` および RAM 回復 `AboveTolerance`（`+182.96 MiB > 128 MiB`）を観測。また `ROCm_Host` compute buffer 期待値不一致警告が B03/B04/B07 の OFF/ON 共通（各 1 件）で発生した。 [E2C2 確定記録](../ROCMFP4-FAST-PLE16-HIP-5C-2C-E2C2-FINAL-20261220.md)

### 2026-12-21 UMA64 計測・残留 PowerShell 異常消費事例（`HIP-5C-UMA64-SAVE`）

- **残留 PowerShell 異常メモリ消費（PID `7448`, `M-19`）**: 2026-12-21 の B08 過去ログ調査中に `powershell.exe -NoProfile -NonInteractive -EncodedCommand`（PID `7448`, 親 PID `8580` `cmd.exe`, 起動 `21:36:58 JST`）が WS `28.418449 GiB` / Private `43.244728 GiB` / CPU `2420.265625` 秒へ膨張した。対象 `resources.csv` は `7,615 bytes` であり単純な大容量 CSV 展開とは断定できないが、`ConvertTo-Json -Depth 10` 等を含む調査処理での異常消費候補として記録（詳細原因および SSH タイムアウトとの関係は未特定、再現実験は禁止・未実施）。`UMA96GB` 環境で同種異常が起きるとホスト RAM 不足により実機が応答不能となる危険性がある。**2026-12-22 追記（`M-19-SAVE`）**: 独立診断ツール（スキーマ 2）と運用規則（負荷制限・事前確認・タイムアウト後残留確認）を正式採用し、`M-19` を初期対策完了（`CLOSED`）とした（[M-19 記録](M-19-INVESTIGATION-SAFETY-20261222.md)）。PID `7448` の根本原因・SSH タイムアウトとの因果関係・保護プロセスの同一性情報取得制限・有人通常権限での実機検証・短命プロセス見落とし・正式ランチャー統合は未解決の残存課題として維持する。

### 2026-12-22〜12-23 AMD 常駐プロセス確認の追加記録（`M-19` 関連）

- `M-19` の残留候補確認に関連して、2026-12-22 および 2026-12-23 に AMD 常駐系プロセスについて運用者確認が発生した（12-23 は同種の確認が 2 回発生したとの運用者報告あり）。
- 確認された例: PID `6584`、`cmd.exe`、ユーザー `ai`、コマンドライン `"C:\windows\system32\cmd.exe" /C "C:\Program Files\AMD\CNext\CNext\AMDRSServ.exe"`、CPU 表示 `0%`、メモリ表示 `4,328 KiB`。
- AMD Software 関連の通常常駐プロセスである可能性が高いが、**署名・親子関係等の独立照合は未実施**。
- 運用者は現時点で停止や無効化を行わず、通常プロセスとしての確認を継続する方針とした。
- **`cmd.exe` や AMD 関連プロセス全体の除外は禁止**する。M-19 の正式ランチャー統合または M-08 の後続レビューで、既知常駐プロセスの厳密な識別と不要な確認の削減を検討する。

### 2026-12-23 M-02 既知無害イベント厳密分類（`M-02-SAVE`）

- **`M-02`（`CLOSED`・修正採用・非 GPU 検証完了）**: `Read-PpEventDelta.ps1`（SHA-256 `a2d3d3c9...`）および `Invoke-Attended.ps1`（SHA-256 `f1aa9cc0...`）へ `SecurityCenter ID 15`（Windows Defender `SECURITY_PRODUCT_STATE_ON`）と `edgeupdate ID 0`（`Service stopped`）の厳密 XML 分類条件を追加して GitHub `main` へ保存した（[M-02 記録](M-02-KNOWN-BENIGN-EVENTS-20261223.md)）。
- **制約保持**: 実ログ 6 件の監査（B3）では対象 2 イベント不在のため実ログ陽性は `SKIP`（陽性は保存済み実 XML で PASS）。E2C2 当時の `Record ID 53455`〜`53457` の原 XML は未照合。過去 HOLD の再分類なし。正式配置・有効化・`TOOL-PINS` 更新・有人正式 Run・GPU 実測は `M-01`〜`M-03` 累積検証へ引き継ぐ。

### 2026-12-26 M-01-M-03-CUMULATIVE-A1-SAVE 時点の独立レビュー指摘・B01 中断制約

- **A1 独立レビュー判定**: `READY_FOR_B_REVIEW`（BLOCKER 0 / HIGH 0 / MEDIUM 5 / LOW 3。正式採用・B 開始承認を意味しない）。本保存工程ではコード修正なし（[詳細・全指摘 F-01〜F-08](m01-m03-cumulative-a1-save-20261226/INDEPENDENT-REVIEW-FINDINGS.tsv)）。
  - `F-01`（MEDIUM）: `Grant-A1Child` の名前付きパイプ `Flush()` にタイムアウトがなく無期限待機リスク。
  - `F-02`（MEDIUM）: `Start-Process` 直後の `MainModule.FileName` 参照で `Win32Exception (299)` の一過性失敗リスク。
  - `F-03`（MEDIUM）: dispatch 例外時の `$process` 未待機による子プロセス一時残留リスク。
  - `F-04`（MEDIUM）: Linux オフライン試験では Windows 固有 API が模擬置換されており実機未検証。
  - `F-05`（MEDIUM）: `B-NON-GPU-TEST-PLAN.md` への R2 水位・Session 0/1 分担・ACL・GGUF 方針の補完（B01 で補完済みとの運用者報告あり、Codex 原本照合は未実施）。
  - `F-06`〜`F-08`（LOW）: Resume の `ReparsePoint`/原子保存、正規パス大文字小文字と `ReleaseMutex` 注記、`Plan` モードでの承認 0 件表示明確化。
- **B01 中断状態（暫定引継ぎ）**: Codex の 5 時間利用枠切れにより B1 書込み前最終再点検直前で停止（B1 転送・書込み 0 件、隔離先・owner 未作成、時刻未同期・相対差約 11 秒、イベント取得 5 ページ中 4 ページ使用）。Codex 作業先は別ユーザー領域のため直接照合未実施（[B01 引継ぎ](m01-m03-cumulative-a1-save-20261226/B01-INTERRUPTION-HANDOFF.md)）。

### 2026-12-24 M-03 複数ケース連続計測上位コントローラー候補保存・制約（`M-03-SAVE`）

- **`M-03`（`OPEN`・実装候補保存・非 GPU 検証完了・正式採用保留）**: 新設 3 ファイル（+765 / -0 行、既存変更 0）を保存した（[M-03 記録](M-03-ATTENDED-BATCH-20261224.md)）。
- **実測された排他制約（全セッション間排他未保証）**: SSH Session 0 と運用者既存 RDP Session 1 の間で、**`Global` Mutex はアクセス拒否、`Local` Mutex はセッション間不可視** であった。同一セッション内の別プロセス競合・放棄のみ確認済み。正式運用では単独 Run と Batch Run の並行禁止・正規配置 1 箇所拘束・起動責任者 1 名の運用条件が必須であり、`Global` 拒否後の `Local` fallback は認めない。
- **未解決イベント HOLD**: `M-03-B` 事後の System Record ID **`80096`**・**`80098`**（Time-Service 158）、**`80097`**（DistributedCOM 10016）の **`safety_hold` 未解決**（Application 39 件は既知 WER 再掲で区別）。公式イベントカーソル未更新。
- **子ランチャー固定ピン不一致**: 基準 `main` の `Invoke-Attended.ps1` L43（`afe2b126...`）と M-02 保存版 `Read-PpEventDelta.ps1`（`a2d3d3c9...`）が不一致のため、累積正式配置工程での整合が必須。
- **B08 Original UMA64 安全床（再計測でも `< 16 GiB`）**: B08 Original `mmap` 再計測（競合終了後）は正常終了したが、最小空き RAM が `7.7872 GiB < 16 GiB` であり正式自動計測 PASS とは扱わない。`UMA96GB` 環境での Original 計測は推奨しない。
- **B04/B05 UMA64 での Shared GPU Memory 使用・`Balanced-like` 電力警告・監視 `Partial`**: UMA64 64k 計測では専用 VRAM（約 `63.8 GiB`）を超える約 `27.2`〜`30.2 GiB` が `Shared GPU Memory` に溢れ、PP `-19%`〜`-33%`・TG `-43%`〜`-58%` の性能低下と、`Balanced-like` 電力分類（`89.1`〜`93.3 W`, `PMODE_ADLX_POWER_MISMATCH`）が発生した。また `ResourceMonitorStatus Partial`（全 4 run）および `ADLX Partial`（B05-off、`stdout=0B`）、B04 `ROCm_Host` 期待値不一致警告を確認・保全している。 [UMA64 比較記録](../ROCMFP4-FAST-PLE16-HIP-5C-2C-UMA64-COMPARISON-20261222.md)

## 2026-12-26 M-01〜M-03 累積監査（A0 / R1 / R2）で確認された既知問題・運用制約

詳細資料・統合運用者判断票: [m01-m03-cumulative-audit-20261226/README.md](m01-m03-cumulative-audit-20261226/README.md) · [OPERATOR-DECISIONS-R2.md](m01-m03-cumulative-audit-20261226/OPERATOR-DECISIONS-R2.md)

- **低頻度な異常終了（2026-10 類似事象・2026-12-19〜20 の 2 回）**:
  - 対象: `System 77498` (`6008`), `77519` (`KP 41`) / `Application 52906` (`atieclxx.exe` `0xc0000005`, PID `4396`) / `System 77959` (`6008`), `77980` (`KP 41`)。2 回とも `User32 1074` なし、`BugcheckCode=0`、`WHEABootErrorCount=0`。
  - **運用者説明**: 12 月の 2 回は Qwen4 API 経由の写真整理中に発生。2026 年 10 月の開発中にも類似事象あり。低頻度のため深入りしない方針とし、12 月の事象を契機にディスプレイ非接続による GPU ドライバ不安定化の可能性を低減する目的で **ディスプレイエミュレータ常時接続運用** へ変更（**対策の有効性は未確定**）。
  - **R2 確認事実**: 2 回目再起動（`01:07:45 JST`）前の `qwen4-32k-20261220-005500.log`（`b13171 Vulkan llama-server.exe`, `UD-Q4_K_XL`, `mmproj-BF16.gguf`）は `00:54:58 JST` 起動 → 約 `01:00:37 JST`（`task 7796 n_gen=146`）で cleanup 行なく途絶（直後の `01:16–01:35` は正常終了）。`6008` 本文時刻（`0:47:50`）とサーバーログに不整合あり。1 回目の直接サーバーログは未発見。`12/20 01:07 JST` 以降 `12/26` 監査終端まで約 6 日間再発なし。**根本原因は未特定**（ディスプレイ非接続・GPU ドライバ・Qwen4 のいずれも断定禁止）。 [台帳](../EVOX2-UNEXPECTED-WINDOWS-RESTART-INCIDENT-LOG.md)
- **Windows 時刻同期未完了とドリフト（`VMICTimeProvider 158` との分離）**:
  - `Microsoft-Windows-Time-Service 158`（`VMICTimeProvider`）は非 Hyper-V ゲスト環境での既定停止（仕様）であり、NTP 同期未完了（`Local CMOS Clock` 滞留）とは別問題。
  - `SpecialPollInterval=16384` 秒（4 時間 33 分 4 秒）、`LastKnownGoodTime=2026-12-21T11:06:45Z`。`NtpClient` は `time.windows.com` へ到達し Event `37` を受信するが、短時間稼働で 2 回目到達前に電源断されると Event `35` 同期が成立しない仮説を特定。過去 `Kernel-General 1` は `-4.68〜-19.68 秒`（約 `+2.87〜+6.05 秒/日` 進み）、R1 時点で対 ThinkPad 相対差 **`+10.5〜+11.3 秒`**（EVO-X2 進み）。計測中の負方向時刻補正リスクに留意（今回は設定変更・強制同期なし、`BL-TIME-01〜03` へ記録）。 [TIME-SYNC-FINDINGS-R2.md](m01-m03-cumulative-audit-20261226/TIME-SYNC-FINDINGS-R2.md)
- **M-19 AMD 常駐 `cmd.exe`（Boot `80475`・個体限定照合候補）**:
  - `cmd.exe`（PID `12084`, PPID `10956` 終了済み・同一性未確認）→ `AMDRSServ.exe`（`9660`）→ `AMDRSSrcExt.exe`（`13056`） / `amdow.exe`（`13612`）。R1 Toolhelp32・ディスク上 AMD 署名 `Valid` 3 件と R2 管理者確認（Session 1, `CreationDate 2026-12-26 09:34:13 JST`, パス/CommandLine）が整合。**M-19 原判定 `HOLD` は変更しない**。再生成・PID 再利用・再起動時の自動継承禁止、汎用除外ルール・ホワイトリスト追加禁止。R2 で新規観測された `powershell.exe` PID `14264` は未確認（計測開始前に確認/終了が必要）。
- **監査中の操作記録（A0 `tree.txt` / R1 `Get-Disk`）**:
  - **A0**: 文書一覧取得時の出力リダイレクト誤りで実機専用 clone 直下に未追跡 `tree.txt`（`29,757 bytes`）を 1 件作成。個別承認に基づき同一性照合後に 1 件削除し、終了後 clean・HEAD 一致を確認済み。
  - **R1**: `task-82`（`ssh06`）の `Get-PhysicalDisk` / `Get-Disk` 付近で 17 秒待機し自然終了（exit 1, `CimJob_BrokenCimSession` / アクセス拒否）。SSH 接続・コマンドタイムアウトではなく、15 秒上限タイマーも自動キャンセル（`kill` 未実行）。
- **その他監査要点**: `System 80678` は `80097` と同一の BITS COM `DCOM 10016`（A0 の「差分同一組 0 件」を訂正）。`OpenSSH SCM 7034`（`80390` + prior 16 件）はすべて通常電源断（`User32 1074`）後。`disk 11`（`Harddisk1\DR1` 全 5 件）は Veeam/VDS/VSS と時刻近接（当時デバイス同一性未確定・現内蔵 SSD `Healthy/OK`）。`b13171` ROCm 異常終了 5 件（`49654..49794`）は Qwen4 ロード失敗と一致（2 件 RunId 完全一致、3 件 `RESULTS.md` 秒単位一致・`PARTIAL` 留保）。`AppX 2562` 本文欠落 31 件は原 XML 一貫。すべて個別承認候補であり、一括除外・自動編入は禁止。

## 2026-12-26 管理者一括点検スクリプト Phase 1 A4 候補保存時点の残存課題・制約

詳細: [event-audit-efficiency-phase1-a4-20261226/README.md](event-audit-efficiency-phase1-a4-20261226/README.md) · [HANDOVER-NEXT.md](event-audit-efficiency-phase1-a4-20261226/HANDOVER-NEXT.md)

- **状態**: A4 はレビュー済み・未正式採用候補（独立レビュー `READY_FOR_CANDIDATE_SAVE_WITH_CONDITIONS` / `READY_FOR_PHASE1_B_WITH_CONDITIONS`、BLOCKER 0 / HIGH 0 / MEDIUM 0 / LOW 2）。Phase 1-B 未実施・運用者承認待ち、管理者実行未承認、正式配置・GPU 検証 `HOLD`、`TOOL-PINS` 未更新。
- **未実行検証（Windows PS 5.1 / 実機待ち・静的/モデル検証 PASS と混同禁止）**: 本番関数直接テスト 28 件、mutation test 11 件、`Add-Type`/C#、Win32 Job Object、実 NTFS ACL/reparse、日本語 `w32tm`、DO 実コマンド型。
- **正式採用前または後続保守で対応**:
  - `A3-FIND-05` の残存項目（`job_*` キー一部非統一、64 KiB/削除失敗実機確認、`nativeReady=false` フォールバック `Dispose` 競合余地）。
  - `A4-FIND-01`（LOW）: `W32Time Stopped` 時の安全側 `exit 3` 昇格。
  - `A4-FIND-02`（LOW）: `test_registry.json` の PS ランタイム自己重複検査。
- **設計上の残存制約**: 起動前保護は運用者の手動配置・ACL/reparse/SHA-256 確認に依存、ハードリンク数未検査、`Process.Start`〜Job 登録間の競合窓、Job 外 COM サービス、Job 登録失敗時の孫プロセス残留可能性、`OverallTimeoutSeconds` は処理予算であり親プロセス内同期処理の厳密なハードタイムアウトではない。
- **位置づけ**: 実績のある条件での手動計測・初回手動計測・自動計測の 3 種類とも、一連の計測開始前の管理者点検として使用する設計（連続計測では原則各セルごとに繰り返さず、既存のセル単位の安全確認・監視・イベント差分確認・資源回復確認は省略しない）。

## 2026-12-26 B01 再開〜R7 で確認された既知問題・未解決事項（年末保存）

詳細: [B01 年末保存](m01-m03-cumulative-b01-year-end-save-20261226/README.md) · [全体経緯](m01-m03-cumulative-b01-year-end-save-20261226/B01-20261226-TIMELINE.md) · [イベント監査効率化課題一覧](m01-m03-cumulative-b01-year-end-save-20261226/EVENT-AUDIT-EFFICIENCY-ISSUES.md)

- **M-19 ツールの配置差（確認済み事実）**: 既存 automation clone（HEAD `a8b8a6ffd4e74f50de9d9d9a1704c47f38c3f959`、Tree `7efe22bd900e849ef464149e514896f6627a0f2b`）は 2026-11-28 固定版で M-19 が存在しない。B01 固定基準 `8d37e0f` の最小 2 ファイルを専用 root `C:\llama-build\automation\b01-m19-8d37e0f` へ配置済み（現在残存、既存 clone 無変更）。M-19 実行は exit 2 / `HOLD`（`identity_unavailable`）で原判定不変。履歴分岐や shallow clone の影響は断定していない。
- **ACL・実行主体（確認済み事実・制約）**: 親 `C:\llama-build\automation` の継承 Deny ACE 表示だけでは実効権限を断定できない。通常権限 `evox2-runner` による専用 root 作成・2 ファイル配置は成功（ACL・所有者変更なし）。ただし過去の配置成功だけで将来の実効権限や安全境界は保証しない。
- **プロセス同一性・管理者確認**: SSH（Session 0）から Session 1 の一部プロセスの生成 FILETIME・パスが取得できず管理者手動確認が必要になった。再起動後や PID 再利用後に過去の個体承認を自動継承しない。
- **イベント監査の効率課題（`EAE-01〜EAE-08`）**: 通常増分、既知 WER 再掲の大量発生、ページ予算・出力上限到達、Level 3 停止（R7 `System 80710` DCOM 10016）、停止維持と再確認負荷、管理者手動確認頻度、SSH 経由 PowerShell 引用・XPath 誤式（R5 空区間）。規則緩和・自動除外追加は未承認。
- **時刻同期・Virtual Disk Service（未解決）**: R7 運用者点検で W32Time 停止・`w32tm` 照会不能（`0x80070426`）、約 `11.862` 秒の時計後退（`System 80694`）を保持。Virtual Disk Service（`System 80704–80707`, 21:31:46–53 JST）の起動要求元は未確定（R5 保存 SSH コマンドにディスク照会なし、最初の時刻確認可能 SSH は最終停止約 56.66 秒後）。原因を特定要因に断定しない。
