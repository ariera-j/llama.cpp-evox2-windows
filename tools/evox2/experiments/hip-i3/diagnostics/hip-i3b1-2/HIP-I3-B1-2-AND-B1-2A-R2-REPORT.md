# HIP-I3-B1-2 / B1-2A-R2 総合報告書

- 作成日時: 2026-12-04 21:33 JST
- 実行モデル: Gemini 4 Neon Medium
- 対象工程: HIP-I3-B1-2（TheRock GPU 識別 API 互換修正・オフライン検証）および HIP-I3-B1-2A-R2（EVO-X2 分離ビルド・静的検証）
- ベースコミット (`w68`): `ce6ce3646d7da98b028447b8f42697c78f26f897`（clean）
- 最終判定: **B1-2 実装・オフライン検証 PASS / B1-2A-R2 分離ビルド・静的検証 PASS**（GPU 実行・モデルロードは承認範囲外のため未実行）

## 1. 実施概要

1. **B1-2A-R1 フルログ全エラー抽出 (`evidence/b12a-r1-all-errors.log`)**
   - 62 MB の B1-2A-R1 ビルドログから全コンパイルエラーを抽出し、失敗箇所が `tools/evox2/hip-i3b1/model-load-diag.cpp` の 2 行（`:118` `hipDeviceGetLuid` 未宣言、および連鎖エラー `:253`）のみであることを確定した。
   - 実機 TheRock 10.0.0 ヘッダ（`C:\TheRock\build\.venv\Lib\site-packages\_rocm_sdk_devel\include\hip\hip_runtime_api.h`）を照合し、`hipDeviceGetLuid` は非存在、`hipDeviceGetPCIBusId` が 2325 行目に宣言されていることを確認した（`evidence/hip_runtime_api_decls.txt`）。

2. **B1-2 限定修正（`b1-2/hip-i3b1-2.patch`, `b1-2/B1-1-to-B1-2-*.diff`）**
   - 既存 B1-1（`rules-main/tools/evox2/experiments/hip-i3/diagnostics/hip-i3b1-1`）は改変せず、独立した B1-2 候補として以下を限定修正した。
   - **`driver/model-load-diag.cpp`**:
     - `hip_api` 構造体の `hipDeviceGetLuid` を `hipDeviceGetPCIBusId`（`EVOX2_HIP_GET` による動的解決、`amdhip64_7.dll` への直接リンクなし）へ置換。
     - `driver::identify()` にて `hipDeviceGetPCIBusId` で取得した小文字正規化 PCI BDF（`xxxx:xx:xx.x` 形式検証）を承認済み `config["gpu_binding"]["hip_bdf"]` と照合（ハードコード BDF なし）。
     - 承認済み `gpu_binding` の全 8 項目（`hip_bdf`, `adapter_luid_high`, `adapter_luid_low`, `node_index`, `node_mask`, `vendor_id=0x1002`, `boot_filetime`, `binding_sha256`）を検証し、DXGI `EnumAdapterByLuid` → `GetDesc2`（非ソフトウェア・AMD `0x1002`）→ `QueryVideoMemoryInfo`（対象 `node` の `LOCAL` / `NON_LOCAL`）を検証。
     - `runtime` JSONL に `hip_pci_bus_id`, `identity_source: "hip_pci_bus_id+approved_binding"`, `vendor_id`, `boot_filetime`, `binding_sha256` を記録。
     - `wmain()` で `config["schema"] == 2` を要求（B1-1 `schema == 1` と明確に分離）。
     - 既存の `gpu_physical_bound_bytes` / `gpu_nonlocal_bound_bytes` 制約、`model exit 3 / HOLD`、および llama.cpp / ggml 側フックは一切変更なし。
   - **`audit.py`**:
     - `validate_config()` で `schema in (1, 2)` を受付。`schema == 1` では `gpu_binding` 混入を拒否（既存 B1-1 テスト完全互換）、`schema == 2` では 8 項目すべてを厳格検証。
     - `validate_startup()` で `schema == 2` 時に `runtime` イベントと承認済み `gpu_binding` の完全一致を強制。

3. **オフライン検証（`b1-2/b1-2-offline-tests.log`）**
   - 既存 B1-1 回帰テスト (`test_hip_i3b1.py`): **32 PASS / 3 SKIP**（100% 維持）
   - 新規 B1-2 テスト (`b1-2/tests/test_hip_i3b1_2.py`): **10 PASS / 0 FAIL**
     - 正常系（schema=2 HIP BDF + 承認済み binding + DXGI LUID + node）
     - BDF 不一致、LUID 不一致、PCI ID 欠落・形式不正、旧 boot / binding 不正・SHA256 不正、非 AMD ベンダー、node/mask 不一致、runtime version / モジュールパス不一致、schema 1 vs schema 2 分離、`identity_source` 検証、ソース不変条件（`hipDeviceGetLuid` 不在・ハードコード BDF 不在・境界設定維持）
   - 合計: **45 tests ran (42 PASS, 3 SKIP, 0 FAIL)**。

4. **B1-2A-R2 実機分離ビルドおよび静的検証（`evidence/summary.json`）**
   - 分離ソース: `C:\llama-build\_logs\codex\b1-2a-r2-src`（`w68` `ce6ce3646d7da98b028447b8f42697c78f26f897` `git archive` + `hip-i3b1-2.patch` SHA-256 `884d4ae70a6194be0ef2aa0d8e9abe3c6e774b9f566d54fec0573de053d9ffe0`）
   - 分離ビルド: `C:\llama-build\_logs\codex\b1-2a-r2-build`
   - B1-2A-R1 実証済み環境（`VsDevCmd.bat -arch=x64 -host_arch=x64`, `HIP_DEVICE_LIB_PATH`, `CMAKE_C_FLAGS="-Wno-error=incompatible-pointer-types"`, `LLAMA_EVOX2_LOAD_DIAG=ON`, `LLAMA_EVOX2_HIP_INCLUDE_DIR`）を再利用。
   - **ABI 静的検証 (`clang++ -std=c++17 -fsyntax-only abi_check.cpp`)**: PASS
     - `sizeof(llama_evox2_tensor_v1) == 232`
     - `offsetof(llama_evox2_tensor_v1, ne) == 56`
     - `offsetof(llama_evox2_tensor_v1, span) == 120`
     - `offsetof(llama_evox2_tensor_v1, type_id) == 184`
   - **`model-load-diag.cpp.obj` 先行コンパイル (`-j 1`)**: PASS（エラー 0 件）
   - **本ビルド (`evox2-model-load-diag ggml-hip ggml-cpu -j 16`)**: PASS（総所要時間 **128.136 秒**、エラー 0 件）

## 2. 生成バイナリ一覧（静的計測のみ・未実行）

| ファイル | サイズ (B) | SHA-256 |
|---|---:|---|
| `evox2-model-load-diag.exe` | 403,968 | `4366857b1bdcae30526a8cf4927652affb1d9523fb178cca03f8a6b0d182fc00` |
| `ggml-hip.dll` | 80,094,208 | `7c2a409af483a1959147cc138a528d313869f66bc31830bce1dea6a208da80d5` |
| `ggml-cpu.dll` | 1,495,552 | `b8466ce3b5920238f6849b487ef7e7ccafcec6cf671810c5f2d6f8e453e2dd7a` |
| `ggml-base.dll` | 923,648 | `4c0f55779541d31b00e6ea12025fd16ab5e09837e3d2a0637960bfb0e8268f41` |
| `ggml.dll` | 86,528 | `f36827e69339bb49129ec3778935cf1ca109e047d5d66b7e8673954e2baa0d1d` |
| `llama.dll` | 4,218,368 | `7c7d784aa35dd51b1d4d46589eb8b79560d781bd6443e3ae9ca0f7caa60d07de` |

## 3. 静的シンボル・依存関係検証 (`dumpbin`)

- **`evox2-model-load-diag.exe` (`/dependents`)**: `llama.dll`, `dxgi.dll`, `ggml.dll`, `ggml-base.dll`, `KERNEL32.dll`, CRT のみ。**`amdhip64_7.dll` への直接インポートなし（PASS）**。
- **`ggml-hip.dll` (`/dependents`)**: `ggml-base.dll`, `hipblas.dll`, `amdhip64_7.dll`、および `.hipFatB` / `.hip_fat` セクション存在確認（PASS）。
- **`ggml-base.dll` (`/exports`)**: `ggml_evox2_alloc_guarded_v1`（ordinal 231, RVA `0001E480`）確認（PASS）。
- **`llama.dll` (`/exports`)**: `llama_evox2_set_gate_v1`（ordinal 65, RVA `00305B60`）、`llama_evox2_visit_v1`（ordinal 66, RVA `00305F30`）確認（PASS）。

## 4. ポストビルド保全確認（`evidence/post-build-host-preservation.json`）

- `w68` HEAD: `ce6ce3646d7da98b028447b8f42697c78f26f897`、`clean: true`（不変）
- 既存ビルド・前工程証跡: `build-h3n\bin\Release\llama-cli.exe`、`build-h3t`、`b1-2a-r1-src`、`b1-2a-r1-build` すべて保全確認。
- 現 boot: `boot_record: 71271`（`boot_filetime: 134408486589425636`、再起動なし）
- イベントカーソル: `sys_max: 71495`, `app_max: 46357`
- メモリ健全性: `avail_phys_bytes: 27,294,801,920`（約 25.42 GiB / 31.65 GiB）、`avail_commit_bytes: 128,709,365,760`（約 119.87 GiB / 127.65 GiB）
- GPU 実行・GPU 確保・モデルアクセス・GitHub commit/push: いずれも未実施（承認範囲厳守）。
