# HIP-3C：FP3 GET_ROWS Windows HIP Release ビルド完了記録（2026-11-29）

- **総合判定**：**通常版 PASS / テスト版 PASS**
- **ビルド対象 SHA**：`ce6ce3646d7da98b028447b8f42697c78f26f897`（`codex/b12651-rocmfp4-hip3a-20261129`、演算実装は `dfc49b218c97d978256507f23acf8c9f8032a5b2`）
- **更新前 `main` SHA**：`bed600b820ab6b14ba074a3e876985b8993fc3ae`
- **製品 SHA（変更禁止）**：`a650d641ee99198543697e1e3913c593059721f7`
- **worktree**：`C:\llama-build\automation\w68`
- **ツールチェーン**：VS2022 `17.0` x64/x64、MSVC `14.44.35229.0`、CMake `3.31.6-msvc6`、Ninja `1.12.1`、TheRock `10.0.0` (`gfx1151`)、AMD Clang `23.0.0git`

> [!NOTE]
> 本記録は Windows HIP Release ビルド、成果物検証、PE export 照合、および CPU-only 参照検証の完了記録であり、実機 GPU 演算・実モデルロード・推論は含まない。

---

## 1. 工程別結果・所要時間

| 構成 | 工程 | 結果 | 所要時間 (s) | 終了コード / 判定根拠 |
|---|---|---|---:|---|
| **通常版 (`build-h3n`)** | Offline PreflightOnly | **PASS** | 3.345 | ExitCode `0` (`build-ROCm-Preflight-85d1cfff35034cabaa35525493042e0d`) |
| **通常版 (`build-h3n`)** | Release ビルド | **PASS** | 443.358 | ExitCode `0` (`build-ROCm-Build-b9d05563ef7f474ebba97f7e1aeed293`) |
| **テスト版 (`build-h3t`)** | Offline PreflightOnly | **PASS** | 3.225 | ExitCode `0` (`build-ROCm-Preflight-6b98f30653a6450f8e88d3ef11781e89`) |
| **テスト版 (`build-h3t`)** | ConfigureOnly | **PASS** | 6.214 | 完了ログ・実生成物・後続ビルド成功により判断（※） |
| **テスト版 (`build-h3t`)** | BuildOnly | **PASS** | 428.290 | ExitCode `0` (`hip3c-build-da8876a0678e4f7a8d169e24e5c16e0d`) |

（※）テスト版 `ConfigureOnly` では `Start-Process -PassThru` で `Handle` 未保持だったため、ラッパー側で取得した終了コードは空値となった。終了コード `0` は取得していないが、ログ `Configure-only complete: C:\llama-build\automation\w68\build-h3t`、`CMakeCache.txt` / `impl-Release.ninja` の生成、および後続 `BuildOnly` の ExitCode `0` 完了により正常完了と判断した。

---

## 2. CMake Cache・Ninja・Manifest・CLI smoke

- **通常版 (`build-h3n`)**：`AMDGPU_TARGETS=gfx1151`, `GGML_HIP=ON`, `GGML_BACKEND_DL=ON`, `GGML_CPU_ALL_VARIANTS=OFF`, `GGML_NATIVE=OFF`, `LLAMA_BUILD_UI=OFF`, `LLAMA_USE_PREBUILT_UI=OFF`, `FETCHCONTENT_FULLY_DISCONNECTED=ON`（`GGML_HIP_ROCMFP4_TEST` 未指定、`impl-Release.ninja` に `harness.cpp` / `GGML_HIP_ROCMFP4_TEST` **0 件**、`--offload-arch=gfx1151` **151 件**）。
- **テスト版 (`build-h3t`)**：上記に加え `GGML_HIP_ROCMFP4_TEST:BOOL=ON`、`impl-Release.ninja` に `-DGGML_HIP_ROCMFP4_TEST` と `tools/evox2/hip2a/harness.cpp.obj` / `tools/evox2/hip3a/harness.cpp.obj` を確認、`--offload-arch=gfx1151` **153 件**。
- **Manifest / RuntimeDependenciesV1 / CLI smoke（両版とも一致）**：
  - `BuildIdentity.Status = Verified`, `Source.Commit = ce6ce3646d7da98b028447b8f42697c78f26f897`, `Backend = ROCm`
  - `RuntimePolicy.Verification = DllAndRuntimeDataHashesVerified`
  - `Test-Evox2RuntimeArtifacts`（`llama-cli.exe`, `llama-bench.exe`, `llama-server.exe`）：すべて **`Verified / RuntimeDependenciesV1`**
  - `llama-cli --version`：Exit `0`（`version: 1.0.0-dev (build 12705, commit ce6ce3646) | built with Clang 23.0.0 for Windows AMD64`）
  - `llama-cli --list-devices`：Exit `0`（`ROCm0: AMD Radeon(TM) 8060S Graphics (110456 MiB, 110301 MiB free)`）

---

## 3. PE export・CPU-only 参照検証

- **通常版 `ggml-hip.dll`**：`evox2_hip*` テスト専用 export **0 件**（`evox2_hip2a_case`, `evox2_hip2e_sched_case`, `evox2_hip3a_case` いずれも不在）。HIP-2 から保留していた通常版のテスト export 不在確認も、本 HIP-3 累積ビルドにて完了した。
- **テスト版 `ggml-hip.dll`**：テスト専用 export **3 件**（`evox2_hip2a_case`, `evox2_hip2e_sched_case`, `evox2_hip3a_case` 各 1 件）。
- **両版 `ggml-base.dll`**：CPU codec export **2 件**（`rocmfpx_dequantize_row_fp3`, `rocmfpx_validate_row_data_fp3`）。`dumpbin /dependents` にて GPU DLL 依存がないことを確認。
- **CPU-only 参照検証（`tools/evox2/hip3a/fixtures.py`）**：
  - `enumerate`：正規 catalog 9 件の順序一致。
  - `reference --codec <ggml-base.dll>`：通常版・テスト版とも数値参照 6/6 の SHA-256 完全一致（`3`: `0693cf78...`, `3-X`: `07fcc077...`, `4`/`4-V`/`S-FP3-ID-CPU`/`S-FP3-ID-PIN`: `6e5a0a0f...`）。

---

## 4. 主要成果物の SHA-256

| 成果物 | 通常版 (`build-h3n\bin\Release`) | テスト版 (`build-h3t\bin\Release`) |
|---|---|---|
| `evox2-build.json` | `259EC11F5B4BE34218B6737A2B14F7A71DD2F83F5D04D66F79E42CDA88478824` | `76B71BEE23C3A806AE51BD61A86460AECC5A2D1D009B4163BEBAA30D7C3EAC59` |
| `ggml-hip.dll` | `0011AA3B85DD62CD117A65789E00A1156B70388C312F88BBF5495CAEEFBB0D37` | `43161AE14A5534BAA9227454E265824CEA37E276624B2E7C612D79FD34E5EBD9` |
| `ggml-base.dll` | `D653C5552EAAEB4682F157CC8FE3E8F1450BDF0121BD8977339BD1DDBE65DF5C` | `0FC593689DAF948D4AFC5B82062201532A836C4D996A55282F201288465F1AB6` |
| `ggml.dll` | `8D5E4C78CF62F9A5CB12BBF7F4384AA89A711CD7CF2618086EAD4BFCCA713C92` | `FA6DA67ECB35998CCAB61E3335360698490094344B7A1D1D6E3ACDEBB1579D7A` |
| `ggml-cpu.dll` | `39EEABF505C5F0BC7563AB4CA917A7E0AF4BCD543225A32284C501043E5D7F6B` | `C6E547A4ACDB78A81189F14E9BBBCC18657CD2D25D622361A0E1A817E66ED598` |
| `llama-cli.exe` | `AEB4A42E8F35C8139A3845D6DEAE5E97FA2E5297819F5A073DB632ADC902D36D` | `81D753DE4B666C66C6B7BFAB6771660EA8D9C818E9CC04165FD40921FF84F9DE` |

- テスト版全 24 成果物・fixture の固定情報は [hip3d-handoff-20261129.json](../../tools/evox2/experiments/hip3d/hip3d-handoff-20261129.json)（SHA-256 `001434e66865ff1064bdc11b43bdcd3e083361b115ce1f9e875e689285dbf253`）に保存した。
