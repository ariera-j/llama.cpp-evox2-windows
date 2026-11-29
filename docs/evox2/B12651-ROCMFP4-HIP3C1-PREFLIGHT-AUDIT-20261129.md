# HIP-3C-1 初回 Preflight 停止と HIP-3C-1A 依存入力監査例外（2026-11-29）

## 1. HIP-3C-1 初回 Preflight 停止記録

- **対象 worktree**：`C:\llama-build\automation\w66`（clean、`codex/b12651-rocmfp4-hip3a-20261129`、HEAD `dfc49b218c97d978256507f23acf8c9f8032a5b2`）
- **実行コマンド**：
  ```powershell
  .\tools\evox2\automation\Invoke-CodexBuild.ps1 -Backend ROCm -BuildDir build-h3n -Worktree -SourceCommit dfc49b218c97d978256507f23acf8c9f8032a5b2 -Offline -PreflightOnly
  ```
- **実行 ID**：`build-ROCm-Preflight-cd55ddd776e24d509214b66b16b6418f`
- **終了コード**：`1`（Outcome: `Failed`）
- **所要時間**：`3.813` 秒（`3.812825` 秒）
- **停止フェーズ**：`VerifyDependencies`
- **停止理由**：
  ```text
  Dependency inputs differ from reviewed baseline f5e6915c28f10330885fcb9243a93ae98d3115ab. Review these files before building:
  ggml/src/ggml-hip/CMakeLists.txt: CMake configuration can change dependency acquisition
  ```
- **ログ保存先（EVO-X2）**：`C:\llama-build\_logs\codex\build-ROCm-Preflight-cd55ddd776e24d509214b66b16b6418f.{stdout.log,stderr.log,result.json,state.json}`
- **運用判断**：Preflight 停止を受け、Configure・ビルド・PE export・CPU 参照検証は実行せず停止した。`w66` は clean のまま保全し、`build-h3n`・`build-h3t` は未作成のまま維持した。

## 2. CMakeLists.txt 変更の独立確認と監査例外

- **固定監査基準 SHA**：`f5e6915c28f10330885fcb9243a93ae98d3115ab`
- **既存 HIP-2 許可 blob**：`b683a1d32fd8cf8e3bf15a788b16b1f2c083bd76`（`ggml/src/ggml-hip/CMakeLists.txt`）
- **既存 ROCmFPx 許可 blob**：`cfdb9a0ac0fe698592cf448657fc81bf7d247cdc`（`ggml/src/CMakeLists.txt`）
- **新規 HIP-3 追加 blob**：`aa9d2956cee703af4e7821532a1055f396b3d0ff`（`ggml/src/ggml-hip/CMakeLists.txt`）
- **確認結果**：
  - `dfc49b218c97d978256507f23acf8c9f8032a5b2` の `git ls-tree` および `git hash-object --path=ggml/src/ggml-hip/CMakeLists.txt` がともに `aa9d2956cee703af4e7821532a1055f396b3d0ff` と一致。
  - `b683a1d32fd8cf8e3bf15a788b16b1f2c083bd76` からの差分は `if (WIN32 AND GGML_HIP_ROCMFP4_TEST)` 内の `target_sources(ggml-hip PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}/../../../tools/evox2/hip3a/harness.cpp")` 追加 1 行のみ。
  - `f5e6915c28f10330885fcb9243a93ae98d3115ab..dfc49b218c97d978256507f23acf8c9f8032a5b2` 間で FetchContent、外部依存、取得元、バージョン、package、submodule に変更がないことを確認。
- **監査例外の適用条件（維持）**：
  - `AuditedCommit` と固定監査基準 SHA `f5e6915c28f10330885fcb9243a93ae98d3115ab` の厳密一致
  - 対象パス（`ggml/src/ggml-hip/CMakeLists.txt`）の完全一致
  - 実ファイル存在および `git hash-object` による blob 完全一致
  - `tracked` 差分のみ除外し、未追跡・削除・他 CMake/package/submodule/ignored module 変更はすべて拒否

## 3. 共通ツール修正と回帰テスト結果

- **修正ファイル**：
  - `tools/evox2/build/Evox2.DependencyCache.psm1`（`$reviewedCMakeExceptions` に HIP-3 blob を 1 行追加）
  - `tools/evox2/build/Test-Evox2DependencyInputs.ps1`（`dfc49b218c97d978256507f23acf8c9f8032a5b2` を参照する HIP-3 例外回帰テストを追加）
- **回帰テスト（EVO-X2 Windows PowerShell 5.1）**：
  - `w67` (`main`) および `w68` (`codex/b12651-rocmfp4-hip3a-20261129`) の両方で `Test-Evox2DependencyInputs.ps1` を実行し、`Dependency audit tests passed.`（終了コード `0`）を確認。
  - 確認項目：HIP-2 正確 blob PASS、HIP-3 正確 blob PASS、HIP-2/HIP-3 の 1 行追加・内容変更の拒否、HIP-3 正確 blob＋未レビュー CMake 変更共存の拒否、異なる監査基準 SHA での例外非適用、未追跡状態の正確 blob 拒否、ファイル削除拒否、他 CMake/package/submodule/ignored module 拒否、一時リポジトリ後処理正常。
- **保存コミット・blob 一致**：
  - `main` 共通ツール修正 SHA：`d5819dbeeb1a4833b43f0a5213840fb9e8928405`
  - 実験ブランチ（`codex/b12651-rocmfp4-hip3a-20261129`）新 SHA（**次回 HIP-3C ビルド対象 SHA**）：`ce6ce3646d7da98b028447b8f42697c78f26f897`
  - 両ブランチの修正後 blob 一致：
    - `tools/evox2/build/Evox2.DependencyCache.psm1`: `b2ac1e1f956ff6c0f186a074e7ebd0a287f6ac45`
    - `tools/evox2/build/Test-Evox2DependencyInputs.ps1`: `dcce7d857d9beb599bdd7feab95c34d3290bb77d`
  - worktree：`C:\llama-build\automation\w67`（main 側作業先）、`C:\llama-build\automation\w68`（実験ブランチ側、clean）。`w66` は初回停止時の状態のまま保全。

## 4. 次回 HIP-3C 再開方式（今回未実行）

### A. 通常版（`build-h3n`、`GGML_HIP_ROCMFP4_TEST=OFF`）
標準外側ラッパー `Invoke-CodexBuild.ps1` を使用する。

```powershell
Set-Location C:\llama-build\automation\w68
.\tools\evox2\automation\Invoke-CodexBuild.ps1 -Backend ROCm -BuildDir build-h3n -Worktree -SourceCommit ce6ce3646d7da98b028447b8f42697c78f26f897 -Offline -PreflightOnly
.\tools\evox2\automation\Invoke-CodexBuild.ps1 -Backend ROCm -BuildDir build-h3n -Worktree -SourceCommit ce6ce3646d7da98b028447b8f42697c78f26f897 -Offline
```

### B. テスト版（`build-h3t`、`GGML_HIP_ROCMFP4_TEST=ON`）
`Invoke-CodexBuild.ps1` に `-ExtraCMakeArgs` がないため、HIP-2C と同様に標準外側ラッパーで Offline PreflightOnly を通過させた後、同一 PowerShell 5.1 プロセス内で VS2022 x64 Native Tools と TheRock 10.0.0 環境を準備して `Build-ROCm.ps1` を `-ConfigureOnly` / `-BuildOnly` で直接呼び出す。

```powershell
Set-Location C:\llama-build\automation\w68
.\tools\evox2\automation\Invoke-CodexBuild.ps1 -Backend ROCm -BuildDir build-h3t -Worktree -SourceCommit ce6ce3646d7da98b028447b8f42697c78f26f897 -Offline -PreflightOnly
```

続けて、同一 Windows PowerShell 5.1 プロセス内で環境準備および Configure / Build を実行する：

```powershell
$vs = Join-Path ([Environment]::GetEnvironmentVariable("ProgramFiles(x86)")) "Microsoft Visual Studio\2022\BuildTools"
$vsdev = Join-Path $vs "Common7\Tools\VsDevCmd.bat"
cmd.exe /d /c "call `"$vsdev`" -arch=x64 -host_arch=x64 -no_logo && set" | ForEach-Object {
    if ($_ -match "^([^=]+)=(.*)$") { [Environment]::SetEnvironmentVariable($Matches[1], $Matches[2], "Process") }
}
& "C:\TheRock\build\.venv\Scripts\Activate.ps1"
$legacy = "(?i)[\\/]ROCm[\\/]7\.2(?:[\\/]|$)"
$env:Path = ($env:Path -split ";" | Where-Object { $_.Trim('"') -notmatch $legacy }) -join ";"
Get-ChildItem Env: | Where-Object { $_.Name -match "^(HIP|ROCM|HSA|LLVM|CMAKE)" -and $_.Value -match $legacy } | ForEach-Object { Remove-Item -LiteralPath "Env:$($_.Name)" }
$rocmRoot = (rocm-sdk path --root).Trim()
$rocmBin = (rocm-sdk path --bin).Trim()
$rocmCmake = (rocm-sdk path --cmake).Trim()
$env:HIP_PATH = $rocmRoot
$env:ROCM_PATH = $rocmRoot

$wrapper = ".\tools\evox2\build\Build-ROCm.ps1"
$common = @{
    BuildDir = "build-h3t"
    DependencyCacheRoot = "C:\llama-build\automation\_deps"
    Parallel = 4
    ExpectedRocmSdkVersion = "10.0.0"
    AmdGpuTarget = "gfx1151"
    RocmPath = $rocmRoot
    RocmBin = $rocmBin
    RocmCmakePath = $rocmCmake
}
$extra = @("-DLLAMA_BUILD_UI=OFF", "-DLLAMA_USE_PREBUILT_UI=OFF", "-DFETCHCONTENT_FULLY_DISCONNECTED=ON", "-DGGML_HIP_ROCMFP4_TEST:BOOL=ON")
& $wrapper @common -ExtraCMakeArgs $extra -ConfigureOnly
# Verify CMakeCache.txt and impl-Release.ninja before running BuildOnly
& $wrapper @common -BuildOnly
```

## 5. 未実施事項

- 通常版（`build-h3n`）およびテスト版（`build-h3t`）の Configure・Ninja・Release ビルド
- manifest・CMake Cache・CLI スモーク・PE export 照合・CPU-only 参照検証
- GPU 限定数値検証（HIP-3D）、実モデルロード、推論、製品統合
