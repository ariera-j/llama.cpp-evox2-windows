# HIP-2E-4C：修正版 scheduler ハーネス Windows ビルド・監督ツール固定記録

- **実施日時**：2026-11-29 10:57〜11:18 JST
- **担当モデル**：Gemini 4 Hydrogen (Medium)
- **総合判定**：**PASS（HIP-2E-4C-1〜4C-6 全工程通過）**

## 1. 基準 SHA・作業先

| 項目 | 確定値 |
|---|---|
| 更新前 `main` | `d0bf0911c135594e19038488613f9211a1dd5a3e` |
| 製品基準 SHA（変更禁止） | `a650d641ee99198543697e1e3913c593059721f7` |
| ビルド元 SHA | `04962bb45a0a933245404ae76311e7e4ee11e67d`（`codex/b12651-rocmfp4-hip2e4-20261129`） |
| 検証済み worktree（clean detached） | `C:\llama-build\automation\w65` |
| BuildDir / ReleaseDir | `C:\llama-build\automation\w65\build-h2e4` / `C:\llama-build\automation\w65\build-h2e4\bin\Release` |

## 2. 工程別結果と成果物 SHA-256

- **Offline Preflight**：PASS（`4.302` 秒、`build-ROCm-Preflight-6f6dd5e51f994e1093f00575091053c5.result.json`、`ggml/src/ggml-hip/CMakeLists.txt` blob `b683a1d32fd8cf8e3bf15a788b16b1f2c083bd76`、offline BoringSSL キャッシュ検証通過）
- **ConfigureOnly**：PASS（`8.099` 秒、PID `2496`、`GGML_HIP=ON`, `AMDGPU_TARGETS=gfx1151`, `GGML_HIP_ROCMFP4_TEST=ON`, `GGML_BACKEND_DL=ON`, `GGML_CPU_ALL_VARIANTS=OFF`, `GGML_NATIVE=OFF`, UI 無効, `FETCHCONTENT_FULLY_DISCONNECTED=ON`, `harness.cpp` 登録確認）
- **BuildOnly**：PASS（`435.403` 秒、PID `14564`、`PRE_PHYS_GIB=25.39 -> POST_PHYS_GIB=25.298`）
- **成果物検査・CPU 参照**：PASS
  - `evox2-build.json`: `C5A578CFABE7D420E89A1D29F70862E91FC96E85E1657C5C48431693B41F2422`（`Verified`, `ROCm0: AMD Radeon(TM) 8060S Graphics`, `DllAndRuntimeDataHashesVerified`, `Test-Evox2RuntimeArtifacts = Verified / RuntimeDependenciesV1`）
  - `ggml-hip.dll`: `8143A5EBDC9F9E3AD00E5B46B87316F37D45755462BCD891E1244F4685A86082`（`evox2_hip2a_case` 1 件、`evox2_hip2e_sched_case` 1 件）
  - `ggml.dll`: `9277F23959DB9BBF0881B2E9C8923B0F690D0633D79F33A8D0E7148D9A3FCC6E`（`ggml_backend_load` 1 件）
  - `ggml-base.dll`: `1CAA34BAA6C4504A2C0663B9BD4900F3E2EA9FCA7866923872D0103022249E85`
  - `ggml-cpu.dll`: `A21E69331428316A5B5EE5A539A8066FD45B14B36B3F701BBC44D425D25A2769`（`ggml_backend_init` 1 件）
  - `llama-cli.exe`: `F351BEA9ABFE81652CC037B3FDA7D1C9AFD214C9A4648D638FB19B97D0FBC62C`
  - `libomp140.x86_64.dll`: `4A20C1E5C115C29771A12324513EB109BADAC72180F79481527AD79D996FFB33`
  - `fixtures.py enumerate`（14 件、新 catalog `5d5a2e08...0258a6`）および CPU 参照 13 件すべて一致（`S-HC-PIN-REJECT` は `allocation-only` 負例のため参照値なし）
- **監督ツール固定・検証**：
  - 未固定版 SHA-256：`eca7a2401d6139c770dd25de8dd2c1715ca99b7918811d4a369d886931797ad4`（Git blob `d4c2cf3544b6e99e59691393f260afd0cc354e94`）
  - 固定版 SHA-256：`174e37ee58b2a1d30c3246a45cc21349956bf317798fe40baa7db559f6a68a12`（変更は `PINNED` 9 項目のみ）
  - mock テスト **13/13 PASS**（0.159s）、PowerShell 5.1 構文エラー 0 件、`--pre-audit-only`（`hip2e4-preaudit-20261129`）PASS（全 14 ケース `NOT RUN`）。
  - レビュー用 ZIP `hip2e4c-review.zip` SHA-256：`7a349f0960fdf07d849b47c4b9dd7a6d131b8d981634234b40af064dbca1ed01`（ChatGPT 独立確認 GO）。
