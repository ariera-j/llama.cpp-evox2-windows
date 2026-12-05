# NEXT-MODEL-LOAD-GAPS（ROCmFP4 FAST PLE16 実モデルロードに向けた残余未成立条件）

## 1. 本工程（B1-2C）までに成立済みの条件

- B-5 監督ツール（GitHub `9789d949...`、正常系・停止系実機実証済み）。
- B1-2 診断バイナリ 6 本（EVO-X2 実機ビルド・ABI/dumpbin 静的検証・6/6 pin/ACL 確認済み）。
- HIP/DXGI/D3D12 読み取り専用適格化完全成立（`hip_runtime_version = 71526333`, `0000:c5:00.0`, `gfx1151`, `D3D12 node_count = 1`, `hip_mem_free = 107.72 GiB`, `DXGI LOCAL Budget = 110.90 GiB`）。
- 64 MiB 限定 GPU 割当・解放・heartbeat 消費・WDDM PID Dedicated/Shared 取得 (`verified`)・5 秒回復窓・新規イベント 0 件。
- B1-2C 監督接続候補（実機 `adapter-binding.json` 原バイト SHA-256 照合統合・78 テスト 77 PASS / 1 SKIP）。

## 2. 実モデルロードまでに残る未成立条件（HOLD 解除要件）

1. **物理メモリ課金上限（`gpu_physical_bound_bytes`）の大規模実測根拠**（最優先）:
   - 現状 `UINT64_MAX`（要求全量課金）のままでは、空き物理 RAM 25.38 GiB 上で 86.57 GiB (`92,951,820,544 B`) のモデルロードは保守プリゲートで HOLD となる。
   - `MEMORY-ACCOUNTING-ANALYSIS.md` の段階的割当試験（例: 1→8→32→64 GiB）により、`avail_phys` と `avail_commit` の実測上界を立証する必要がある。
2. **外部 ADLX 監視パスの接続確認**:
   - 本工程の限定ランナーは `evox2-adlx-gpu-monitor.exe` の実機配置パス参照が外れて未取得となった。次工程では既存 live B-5 配置（`C:\llama-build\_logs\codex\hip-i3c3-b3` または R4B-2 確認済みパス）を pin 付きで接続し、ADLX VRAM と WDDM PID Dedicated/Shared を同時取得する。
3. **B1-2 診断バイナリ実行用隔離ディレクトリの完全構成と承認 capsule 固定**:
   - `evox2-model-load-diag.exe` + 5 DLL（B1-2A-R2）+ `build-h3n` の runtime DLL 群（`amdhip64_7.dll`, `amd_comgr.dll`, `rocm_kpack.dll`, `rocblas.dll`, `hipblas.dll`, `libhipblaslt.dll`, `origami.dll`, `rocsolver.dll` + `rocblas\library` 150 ファイル）の完全 pin 確定。
   - `hip_runtime_version = 71526333` および現 boot `gpu_binding` 8 項目を含む `config schema 2` 承認設定の固定。
4. **B1-2C 監督接続候補のレビュー承認・配置**および **`model` 実行の独立 1 回承認**。
5. **製品統合前の必須確認（別工程）**: `LLAMA_EVOX2_LOAD_DIAG=OFF` の実ビルド比較。
