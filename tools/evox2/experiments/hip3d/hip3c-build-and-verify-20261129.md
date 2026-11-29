# HIP-3C-2〜4 ビルド・成果物・PE export・CPU 参照検証記録（2026-11-29）

## 1. 総合判定

- **通常版 (`build-h3n`, `GGML_HIP_ROCMFP4_TEST=OFF`)**：**PASS**
- **テスト版 (`build-h3t`, `GGML_HIP_ROCMFP4_TEST=ON`)**：**PASS**
- **PE export 確認**：**PASS**（通常版 `ggml-hip.dll` 0 件、テスト版 `ggml-hip.dll` 3 件、両版 `ggml-base.dll` CPU codec 2 件）
- **CPU-only 参照検証**：**PASS**（catalog 9 件順序一致、両版 `ggml-base.dll` で数値参照 6/6 SHA-256 完全一致）

## 2. 固定基準・worktree

- 文書 `main`：`bed600b820ab6b14ba074a3e876985b8993fc3ae`
- ビルド対象 SHA：`ce6ce3646d7da98b028447b8f42697c78f26f897`（`codex/b12651-rocmfp4-hip3a-20261129`）
- 共通ツール修正 `main` SHA：`d5819dbeeb1a4833b43f0a5213840fb9e8928405`
- HIP-3B-1 演算実装 SHA：`dfc49b218c97d978256507f23acf8c9f8032a5b2`
- 製品 SHA（変更禁止）：`a650d641ee99198543697e1e3913c593059721f7`
- worktree：`C:\llama-build\automation\w68`（clean）

## 3. ビルド工程・所要時間・終了コード

| 工程 | 対象 | 終了コード | 所要時間 (s) | ログ stem / ID (`C:\llama-build\_logs\codex\`) |
|---|---|---:|---:|---|
| 通常版 PreflightOnly | `build-h3n` | 0 | 3.345 | `build-ROCm-Preflight-85d1cfff35034cabaa35525493042e0d` |
| 通常版 Release ビルド | `build-h3n` | 0 | 443.358 | `build-ROCm-Build-b9d05563ef7f474ebba97f7e1aeed293` |
| テスト版 PreflightOnly | `build-h3t` | 0 | 3.225 | `build-ROCm-Preflight-6b98f30653a6450f8e88d3ef11781e89` |
| テスト版 ConfigureOnly | `build-h3t` | — (完了) | 6.214 | `hip3c-configure-3ef6fbe4c4bb43a1b5b5f25351b0d622` |
| テスト版 BuildOnly | `build-h3t` | 0 | 428.290 | `hip3c-build-da8876a0678e4f7a8d169e24e5c16e0d` |

- テスト版 `ConfigureOnly` では `Start-Process -PassThru` で `-Wait` を使わず `Handle` 未保持だったため、ラッパー側の `$proc.ExitCode` 読取りのみ空値となったが、ログ `Configure-only complete: C:\llama-build\automation\w68\build-h3t`、実 `CMakeCache.txt`、および `impl-Release.ninja` の生成を確認して次工程へ進んだ。

## 4. CMake Cache・Ninja・Manifest・CLI smoke

- **通常版 (`build-h3n`)**：`GGML_HIP=ON`, `AMDGPU_TARGETS=gfx1151`, `GGML_BACKEND_DL=ON`, `GGML_CPU_ALL_VARIANTS=OFF`, `GGML_NATIVE=OFF`, `LLAMA_BUILD_UI=OFF`, `LLAMA_USE_PREBUILT_UI=OFF`, `FETCHCONTENT_FULLY_DISCONNECTED=ON`（`GGML_HIP_ROCMFP4_TEST` 未指定、`impl-Release.ninja` に `harness.cpp` / `GGML_HIP_ROCMFP4_TEST` 0 件、`--offload-arch=gfx1151` 151 件）。
- **テスト版 (`build-h3t`)**：上記に加え `GGML_HIP_ROCMFP4_TEST:BOOL=ON`、`impl-Release.ninja` に `-DGGML_HIP_ROCMFP4_TEST` と `hip2a/harness.cpp.obj` / `hip3a/harness.cpp.obj` を確認、`--offload-arch=gfx1151` 153 件。
- **Manifest / CLI / RuntimeDependenciesV1**（両版とも一致）：
  - `BuildIdentity.Status = Verified`, `Source.Commit = ce6ce3646d7da98b028447b8f42697c78f26f897`, `Backend = ROCm`
  - `llama-cli --version`：Exit `0` (`version: 1.0.0-dev (build 12705, commit ce6ce3646)`)
  - `llama-cli --list-devices`：Exit `0` (`ROCm0: AMD Radeon(TM) 8060S Graphics (110456 MiB, 110301 MiB free)`)
  - `RuntimePolicy.Verification = DllAndRuntimeDataHashesVerified`
  - `Test-Evox2RuntimeArtifacts`（`llama-cli.exe`, `llama-bench.exe`, `llama-server.exe`）：すべて `Verified / RuntimeDependenciesV1`

## 5. PE export・CPU-only 参照検証

- **通常版 `ggml-hip.dll`**：`evox2_hip*` export **0 件**。
- **テスト版 `ggml-hip.dll`**：`evox2_hip2a_case`、`evox2_hip2e_sched_case`、`evox2_hip3a_case` の **3 件**（各 1 件）。
- **両版 `ggml-base.dll`**：`rocmfpx_dequantize_row_fp3`、`rocmfpx_validate_row_data_fp3` の **2 件**。`dumpbin /dependents` にて GPU DLL への依存がないことを確認。
- **catalog 9 件**：`3`, `3-X`, `4`, `4-V`, `S-FP3-ID-CPU`, `S-FP3-ID-PIN`, `N-FP3-META`, `N-FP3-BUF`, `S-FP3-PIN-REJECT`（順序一致）。
- **CPU 参照 6 件**（通常版・テスト版とも完全一致）：
  - `3`: `0693cf78b3b6fa966ecad22937900dbd21e390c00acba198f35d80cb9ebdc24a`
  - `3-X`: `07fcc077e308a91928559cd1d834a26ec0d4de4053d0cb4db85cb2c1a8d86f26`
  - `4`, `4-V`, `S-FP3-ID-CPU`, `S-FP3-ID-PIN`: `6e5a0a0fae91e6bcfe5744e327ecd6149b30aacb64a59132541e29a1b1f307df`

## 6. 健全性・引き継ぎデータ

- 実機健全性：作業前後の OS 起動時刻同一、System RecordId `70275` 不変、Application RecordId `45134 → 45136`（`Microsoft-Windows-Security-SPP` ID 16394/16384 のみ、重大イベント 0 件）、Available MBytes `25724 → 25619`、Committed `9.53 GB → 9.60 GB`、WDDM Dedicated `454299648 B` 不変、残留プロセス 0 件、`w68` clean。
- HIP-3D 引き継ぎ JSON：[hip3d-handoff-20261129.json](file:///home/antigravity/workspaces/evox2-controller/review/hip3c/hip3d-handoff-20261129.json)
