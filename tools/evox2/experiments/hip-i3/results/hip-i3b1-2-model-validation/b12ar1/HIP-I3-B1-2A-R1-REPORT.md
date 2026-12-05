# HIP-I3-B1-2A-R1 実施報告

- 作成日時: `2026-12-04T21:00 JST`
- 実施エージェント: Antigravity / Gemini 4 Neon (Medium)
- 判定: **HOLD（固定 B1-1 C++ ソース `model-load-diag.cpp` の `hipDeviceGetLuid` 未定義によるコンパイルエラー）**
  - **ビルド環境問題（ROCm device library）は完全解消**（`HIP_DEVICE_LIB_PATH` の適用により `acc.cu` 先行検証および全 `ggml-hip` `.cu` カーネル、`ggml-base.dll`、`ggml-cpu.dll`、`llama-evox2-diag.cpp` が正常コンパイル）。
  - 全 233 ターゲット中、**唯一** `[221/233]` の固定 B1-1 ソース `tools/evox2/hip-i3b1/model-load-diag.cpp`（lines 118, 253）のみが `hipDeviceGetLuid` 未宣言で失敗。固定 C++ ソースの無断改変は禁止のため即座に HOLD とした。

## 1. 成功済みビルド構成 (`build-h3n`) との比較と原因特定

- `ninja -C C:\llama-build\automation\w68\build-h3n -f build-Release.ninja -t commands` および `rules-main/tools/evox2/build/Build-ROCm.ps1` を正本照合した結果、`build-h3n` の `clang++` コマンド自体には `--rocm-path` 引数はなく、環境変数 **`HIP_DEVICE_LIB_PATH=C:\TheRock\build\.venv\Lib\site-packages\_rocm_sdk_devel\lib\llvm\amdgcn\bitcode`**（`ocml.bc` 存在確認済み）および `CMAKE_C_FLAGS="-Wno-error=incompatible-pointer-types"` が使用されていた。
- 前回 B1-2A（失敗）との差分は `HIP_DEVICE_LIB_PATH` と `CMAKE_C_FLAGS` の 2 点のみであり、今回これを正確に適用したことで ROCm device library エラーは完全に解消した。
- 診断 OFF 基準は既存 `w68/build-h3n`・`build-h3t` をそのまま保全（未変更）。

## 2. 分離ビルド実測結果 (`raw/b12a-r1-build-result.json`)

- 分離ソース: `C:\llama-build\_logs\codex\b1-2a-r1-src`（`w68` `ce6ce3646d7da98b028447b8f42697c78f26f897` `git archive` + `hip-i3b1.patch` `f497c04b3dd85e853eddf40242296bfeca607c2ad5b50629e12ea68d34c826dd`）
- 分離ビルド: `C:\llama-build\_logs\codex\b1-2a-r1-build`（所要 `125.65 s`、全 stdout 原本 `64757792` B / SHA-256: `8d0a85cae9befc977783046fabc3299f8ee7e43af6f2ec9ebb86c5a5ebc317ac`）
- 生成済みライブラリ（ビルド途中生成物）:
  - `ggml-base.dll`: `923648` B / `851d799b1de0100304ad537fbbbc015d8a7b6e081c858aa4b2b421532a867dbf`
  - `ggml-cpu.dll`: `1495552` B / `2141a73ed5d77b138314ea642f0dea77062493d9bd4f2ade7ffa9c3e695007df`
- **唯一の失敗箇所 (`[221/233]`)**:
  ```
  tools/evox2/hip-i3b1/model-load-diag.cpp:118:15: error: use of undeclared identifier 'hipDeviceGetLuid'; did you mean 'hipDeviceGetUuid'?
  tools/evox2/hip-i3b1/model-load-diag.cpp:253:70: error: too many arguments to function call, expected 2, have 3
  ```
- **原因**: TheRock 10.0.0 (`_rocm_sdk_devel`) の `hip/hip_runtime_api.h` は `hipDeviceGetLuid` を宣言しておらず、`amdhip64_7.dll` も `hipDeviceGetLuid` を export していない（`2B-2` / `R4A-5` の `hip-probe.json` で既に確認済み）。B1-1 の `model-load-diag.cpp` が `hipDeviceGetLuid` 前提で書かれていたため、TheRock 10.0.0 環境では `hipDeviceGetPCIBusId`（BDF `0000:c5:00.0`）＋ WDDM/DXGI LUID 照合へ更新する固定 B1-1 パッチの改訂（例: `HIP-I3-B1-2`）が必要である。

## 3. 前後保全確認 (`build-h3n-ground-truth.json` / `raw/b12a-r1-build-result.json`)

- 現 boot: `134408486585000000`（record `71271`）、P-MODE `Performance (MethodId=2)`、空き RAM `25.46 GiB`、空き commit `119.90 GiB`、空きディスク `988.6 GB`、新規 System/App イベント `0` 件（`71468 / 46336`）、競合プロセス `0` 件。
- `w68`（`ce6ce364...`, clean）・`build-h3n`・`build-h3t`・27 live pins・GitHub `9789d949...` すべて不変。
