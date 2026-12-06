# Windows ビルド・限定検証手順（未実行）

HIP-5B-1 の成果物をレビューし、別承認でビルドする。GPU 実行には HIP-5B-2 の監督適格化と実行承認が必要。以下の手順は実機未実行。最初の対象は standalone PP-A0 EXE と pinned h3n。 [標準運用](https://github.com/ariera-j/llama.cpp-evox2-windows/blob/6e0c36e2d1f9b551c07e2005adf85cdb970702c0/docs/evox2/automation/RUNBOOK.md) · [TG-A0 ビルド実績](https://github.com/ariera-j/llama.cpp-evox2-windows/blob/6e0c36e2d1f9b551c07e2005adf85cdb970702c0/tools/evox2/experiments/hip-4/tg-a0-bench/hip4b2_build_and_cpu.ps1)

## ビルド前

1. 新規の短い ASCII 絶対パスの stage、runtime、監督ログ先を予約する。レビュー ZIP と `SHA256SUMS` を照合し、固定ヘッダは `ce6ce3646d7da98b028447b8f42697c78f26f897` から確認する。既存 worktree、常用配置、build-h3n を保持する。
2. VS2022 x64 + MSVC 14.44、PowerShell 5.1、既存 TheRock 10.0.0 の AMD Clang、gfx1151 を正本と照合する。build-h3n の build manifest、runtime tree、no-test-export/diagnostics の証跡、構成を再確認する。run root に baseline 11 DLL と gfx1151 data 250 ファイルを別コピーし、同梱 `pp-a0/h3n-expected-runtime.tsv` に対してコピー元・先のサイズと SHA-256、未認可の DLL/データ混在、検索経路を照合する。この表は成功した HIP-4B-2 の h3n staging inventory を由来とする。新規 EXE の pin はコンパイル後に別途取得する。
3. 同じ h3n の `ggml.lib` と `ggml-base.lib` を点検し、`dumpbin /linkermember:1` と DLL exports の照合を行う。TG-A0 の API 群に加えて `ggml_backend_alloc_ctx_tensors_from_buft_size`、`ggml_backend_dev_buffer_type`、`ggml_backend_buffer_get_base`、`ggml_backend_tensor_memset` の解決を確認する。import lib がない、ABI が合わない、元の pin を再現できない場合は HOLD。再ビルドや別 DLL の認定は別承認と来歴レビュー。
4. PATH、実行作業ディレクトリ、TheRock の環境設定を既存の安全な staging に固定。GPU 可視性 override、診断・候補版フラグ、同期挙動を変える override を事前に記録・検査する。PP-A0 は `GGML_CUDA_DISABLE_GRAPHS=1` をプロセス環境に要求し、compute override は unset または `f32`。unified memory は unset。実効 module path は監督でも確認する。DLL と EXE の作業領域は検証後から実行完了まで変更を禁止する。

## 独立 EXE のコンパイル

以下は h3n の import libs、固定ソースの include、解決済み作業パスを使う引数の例。 `$compiler`、`$ppStage`、`$runtime`、`$source`、`$ggmlLib`、`$ggmlBaseLib` は前段の検査で確定した絶対パス。新規 EXE の場所が未使用であることを確認する。TG-A0 と同様に `-###` と実コンパイルを別記録にし、監督下で上限付き実行する。product の configure/build はこの手順の対象外。

```powershell
$ppExe = Join-Path $runtime 'evox2-pp-a0.exe'
$ppArgs = @(
    '--target=x86_64-pc-windows-msvc', '-std=c++17', '-O2', '-DNDEBUG',
    '-DGGML_SHARED', '-DPP_A0_WINDOWS_GPU', '-fms-runtime-lib=dll', '-ffp-contract=off',
    "-I$source\ggml\include",
    (Join-Path $ppStage 'fixture.cpp'), (Join-Path $ppStage 'main.cpp'),
    (Join-Path $ppStage 'report.cpp'), (Join-Path $ppStage 'gpu.cpp'),
    $ggmlLib, $ggmlBaseLib, 'bcrypt.lib', '-o', $ppExe
)
& $compiler '-###' @ppArgs
# Dry-run、終了コード、引数、CRT と依存を照合してから別工程で実行。
& $compiler @ppArgs
```

EXE SHA-256、PE/x64、imports/dependents と link log を保存。 `ggml-hip.dll` は絶対パスから動的ロードし、import table で HIP が直接結合されていないことを確認する。過去の h3n import/export 記録で使用 API 名を静的照合済み。PP-A0 の Windows コンパイル・リンクと実行時の API/CRT 解決は未確認。PowerShell をスクリプトへ保存する場合は UTF-8 単一 BOM とし、予約変数 `$input` を使わない。

## 限定検証の順序

1. ThinkPad CPU worker の `plan` と W/X 指紋、case 名、count、EXE/pin、絶対パス、timeout と監督条件を承認入力にする。PP-A0 worker の正順序は以下。process index は独立起動回数の識別に使う。監督用ディレクトリ内の worker 出力は、basename が run ID と一致する未作成の絶対パス。

   ```text
   evox2-pp-a0.exe run MODE DISTRIBUTION T U PITCH OFFSET SEED WARMUP SAMPLES FIRST_STEP DEVICE_BUDGET HOST_BUDGET RUN_ID PROCESS_INDEX ABS_DLL ABS_NEW_OUTPUT
   ```

   初回候補の演算引数は `verify small-valid 2 32 2048 0 1 0 0 0 2147483648 2147483648`。外側監督の gate を通して単発 1 op。worker の pre/post support、単一 ROCm0 buffer、span、arena、各 allocation、readback、数値全 51,200 点、イベント、メモリ、終了後回復を照合する。CPU 演算器や GPU backend-op harness は使わない。
2. 初回が完全に回復し、次の別承認を得た後、T=2/16 の mixed 重複/sentinel、2048/40 B、非ゼロ offset の小規模ケースを追加する。all-sentinel の小規模ケースは別 pilot 候補。支持拒否や runtime 異常は原状保全して HOLD。範囲外 ID は CPU でだけ検証済み。
3. 確保・回復・timeout の実測と監督下の小規模数値確認後に T=1024 の主3条件を bounded pilot 化する。例えば timing で warmup=0、samples=1 は cold 1 + steady 1 + 数値 replay 1。通常の 5+20 に進む前に反復の上界と従来 60 秒 timeout への収まりをレビューする。採用後の独立3プロセスは各 run ごとに監督・回復を閉じ、都度 1 件ずつ起動する。主条件間のラウンド順序、P-MODE、time-window、見積もりとの差を保存する。追加分布は次回の判断材料にする。
4. `pp_a0_io.py audit` と期待 W/X 指紋、標準監視、RAM 詳細、ADLX、両イベントチャネル、子プロセス・回復ログを結び付ける。GPU 配置や dispatch、同期の実効挙動、ホスト/デバイスの実量、FP64 との数値誤差、性能、R2 の実機適格化は全て未実行。
