# NEXT-DIAGNOSTIC-EXECUTION-HANDOFF（次工程引き継ぎ書）

## 1. 完了済み前提（本工程まで）

- **B-5 監視・監督ツール**: GitHub `main` 保存済み（`9789d94975fea9dc849b97366a1d8f1004d13a95`）、EVO-X2 live stage 配置・正常系 (`LIVE_HOST_ONLY_PASS`)・停止系 (`LIVE_HOST_STOP_PASS`) 実証済み。
- **B1-2 診断バイナリ**: EVO-X2 分離領域 `C:\llama-build\_logs\codex\b1-2a-r2-build\bin\Release\` に全 6 バイナリ生成・静的検証（ABI / `dumpbin` exports & dependents）完了済み。
  - `evox2-model-load-diag.exe`: `4366857b1bdcae30526a8cf4927652affb1d9523fb178cca03f8a6b0d182fc00`
  - `ggml-hip.dll`: `7c2a409af483a1959147cc138a528d313869f66bc31830bce1dea6a208da80d5`
  - `ggml-cpu.dll`: `b8466ce3b5920238f6849b487ef7e7ccafcec6cf671810c5f2d6f8e453e2dd7a`
  - `ggml-base.dll`: `4c0f55779541d31b00e6ea12025fd16ab5e09837e3d2a0637960bfb0e8268f41`
  - `ggml.dll`: `f36827e69339bb49129ec3778935cf1ca109e047d5d66b7e8673954e2baa0d1d`
  - `llama.dll`: `7c7d784aa35dd51b1d4d46589eb8b79560d781bd6443e3ae9ca0f7caa60d07de`
- **現 boot 状態**: `boot_record: 71271`（`boot_filetime: 134408486589425636` / 承認済み binding `boot_filetime: 134408486585000000`・LUID `0x00000000_0x0000d868`・BDF `0000:c3:00.0`・binding SHA `bae3e6862047c48c74d70309e2fef247a1c532afca63648a7ad865e7d65e5ee8`）。

## 2. 次工程（ChatGPT 独立レビュー承認後）の推奨手順

1. **B1-2 成果物の GitHub 反映判断**（独立レビューで採用確定後、`hip-i3b1-2` として記録するか、まず最小実機検証を行うかをオペレーター指示に従う）。
2. **B1-2 診断バイナリ実行用 `schema: 2` 承認設定 JSON の生成**
   - 必須 `gpu_binding` オブジェクトに現 boot の承認済み 8 項目（`hip_bdf`, `adapter_luid_high`, `adapter_luid_low`, `node_index`, `node_mask`, `vendor_id`, `boot_filetime`, `binding_sha256`）を格納する。
   - もし再起動が発生した場合は、先に GPU・時計再適格化を実施し新 boot の `gpu_binding` を確定すること。
3. **B-5 固定監督ツール配下での ROCmFP4 FAST PLE16 実モデルロード診断実行**
   - `evox2-model-load-diag.exe` 実行ディレクトリに TheRock ランタイム DLL（`amdhip64_7.dll`, `rocblas.dll`, `hipblas.dll` 等）が揃っていることを確認（`SetDefaultDllDirectories(LOAD_LIBRARY_SEARCH_APPLICATION_DIR | LOAD_LIBRARY_SEARCH_SYSTEM32)` 制約に適合させる）。
   - `gpu_physical_bound_bytes` / `gpu_nonlocal_bound_bytes` の承認値確定と `audit.py` による JSONL 事後監査を実施し、ROCmFP4 FAST PLE16 実モデルロードの最終目標へ進める。
