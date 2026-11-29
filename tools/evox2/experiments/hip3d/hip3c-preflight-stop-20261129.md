# HIP-3C Preflight 停止・原因記録（2026-11-29）

## 1. 判定

- **通常版 (`build-h3n`)**：**FAIL（Offline PreflightOnly の `VerifyDependencies` 段階で停止）**
- **テスト版 (`build-h3t`)**：**未実施（通常版停止およびラッパー引数制約のため未実行）**
- **PE export 確認 / CPU-only 参照検証**：**未実施（ビルド未完了のため未実行）**

## 2. 照合済み基準 SHA

- `rules-main` (`main`): `8034cb95eb225865e1a06885857842d144856463`（GitHub `refs/heads/main` と一致）
- 実験ブランチ (`codex/b12651-rocmfp4-hip3a-20261129`): `dfc49b218c97d978256507f23acf8c9f8032a5b2`（GitHub・実機 `w66` HEAD・`origin` ref と一致、作業ツリークリーン）
- 製品ブランチ (`codex/vulkan-manifest-cpu-variants-20261124`): `a650d641ee99198543697e1e3913c593059721f7`（GitHub・実機 `origin` ref と一致）
- `w66` 内 `tools/evox2/hip3a/` SHA-256：
  - `README.md`: `11EC22B6FCA50A97D98C336B2C7A47C692329D9FA130C605818FF2CAC613C5C8`
  - `cases.inc`: `CF1BD52455DCAA2681B2DA17CE7F327167D0FF36DE8F5C7AAC67149AA57EE74E`
  - `fixtures.py`: `D4BFBC7290FCE4D3AA4559DDA0BA797841C4C9B49EB6A1DC52271DA30BF487D2`

## 3. 停止原因

### 原因 1：依存入力監査（`Evox2.DependencyCache.psm1`）の `CMakeLists.txt` blob 不一致
- 実行コマンド：
  `.\tools\evox2\automation\Invoke-CodexBuild.ps1 -Backend ROCm -BuildDir build-h3n -Worktree -SourceCommit dfc49b218c97d978256507f23acf8c9f8032a5b2 -Offline -PreflightOnly`
- 実行 ID：`build-ROCm-Preflight-cd55ddd776e24d509214b66b16b6418f`（ExitCode `1`、所要 `3.813` 秒）
- エラー内容：
  `Dependency inputs differ from reviewed baseline f5e6915c28f10330885fcb9243a93ae98d3115ab. Review these files before building:`
  `ggml/src/ggml-hip/CMakeLists.txt: CMake configuration can change dependency acquisition`
- 理由：`Evox2.DependencyCache.psm1` の `$reviewedCMakeExceptions` は `ggml/src/ggml-hip/CMakeLists.txt` の許可 blob を HIP-2 の `b683a1d32fd8cf8e3bf15a788b16b1f2c083bd76` に固定している。HIP-3A (`dfc49b218`) で `tools/evox2/hip3a/harness.cpp` の 1 行が追加されたため、現在の blob は `aa9d2956cee703af4e7821532a1055f396b3d0ff` となっており、未許可差分として停止した（HIP-2C-1 と同一事象）。

### 原因 2：標準外側ラッパー `Invoke-CodexBuild.ps1` にテスト定義渡し引数がない
- `tools/evox2/automation/Invoke-CodexBuild.ps1` には `-ExtraCMakeArgs` が存在しないため、外側ラッパー単体ではテスト版用の `-DGGML_HIP_ROCMFP4_TEST:BOOL=ON` を渡すことができない（HIP-2C / HIP-2E-4C では `Build-ROCm.ps1` の `-ConfigureOnly` / `-BuildOnly` を直接呼び出していた）。

## 4. 失敗ログ保全先・実機健全性

- EVO-X2 失敗ログ：
  - `C:\llama-build\_logs\codex\build-ROCm-Preflight-cd55ddd776e24d509214b66b16b6418f.stdout.log`
  - `C:\llama-build\_logs\codex\build-ROCm-Preflight-cd55ddd776e24d509214b66b16b6418f.stderr.log`
  - `C:\llama-build\_logs\codex\build-ROCm-Preflight-cd55ddd776e24d509214b66b16b6418f.result.json`
  - `C:\llama-build\_logs\codex\build-ROCm-Preflight-cd55ddd776e24d509214b66b16b6418f.state.json`
- 作業ディレクトリ：`C:\llama-build\automation\w66` はクリーン維持、`build-h3n`・`build-h3t` ともに未作成（`False`）。
- 実機健全性（前後一致）：
  - OS 起動時刻（Wininit ID 12）：`2026/11/28 11:39:49`
  - System 最新 RecordId：`70275`（変化なし）
  - Application 最新 RecordId：`45132`（変化なし）
  - 物理空きメモリ（作業前）：`25,867 MiB`、Committed Bytes：`9,452,617,728 B`、Commit Limit：`137,060,225,024 B`
  - 残留プロセス：0 件
