# FAILURE-REGISTER（B1-2C 発生事象・原因・対処記録）

前工程原証跡は上書きせず、B1-2C で観測された事象と修正結果を記録する。

| ID | 発生フェーズ | 事象 | 原因 | 対処・結果 | 状態 |
|---|---|---|---|---|---|
| FR-B12C-01 | EVO-X2 Phase 1 初回実行 (rc=1, HOLD) | `amdhip64_7.dll` ロード・`hipRuntimeGetVersion` (`71526333`)・`hipDeviceGetPCIBusId` (`0000:c5:00.0`)・`hipMemGetInfo` はすべて成功したが、`hipGetDeviceProperties` の `gcn_arch_name` が空・`integrated=829974119` (`"gfx1"`) となり `qualification_ok=false` / `rc=1` で Phase 2 を自動 HOLD | TheRock 10.0.0 の `hip_runtime_api.h` では `hipGetDeviceProperties` が `hipGetDevicePropertiesR0600` へマクロ展開されるが、probe 内で生文字列 `"hipGetDeviceProperties"` を `GetProcAddress` したため旧 ROCm 5.x 構造体レイアウト版が呼ばれた | 両 probe を `EVOX2_STR(hipGetDeviceProperties)`（2 段マクロ展開 → `"hipGetDevicePropertiesR0600"`）へ修正（自動修正 1 回目）。再実行で `gcn_arch_name="gfx1151"`, `integrated=1`, `pci_bus=197` を正しく取得し Phase 1・Phase 2 ともに PASS | 解消済み |
| FR-B12C-02 | EVO-X2 Phase 2 付帯 ADLX 取得 | `adlx_pre` / `adlx_post` が `{"available": false, "error": "adlx exe not found"}` | `run_b12c_all.py` が参照したパスに `evox2-adlx-gpu-monitor.exe` が存在しなかった | 欠測を 0 補完せず `available: false` のまま原証跡に記録。次工程で既存 live B-5 の承認済み ADLX パスを明示 pin して接続する | 未取得として記録（次工程対応） |
