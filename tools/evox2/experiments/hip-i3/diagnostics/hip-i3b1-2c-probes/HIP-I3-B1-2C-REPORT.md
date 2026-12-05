# HIP-I3-B1-2C 実施報告書（HIP API 実測完了・64 MiB 限定 GPU 割当試験）

- 作成日時: 2026-12-04 22:24 JST
- 実行モデル: Gemini 4 Neon Medium
- ベース (`w68`): `ce6ce3646d7da98b028447b8f42697c78f26f897`（clean）、製品 SHA: `a650d641ee99198543697e1e3913c593059721f7`、C3-E commit: `9789d94975fea9dc849b97366a1d8f1004d13a95`
- 総合判定:
  - **Phase 1（読み取り専用 HIP/DXGI/D3D12 API 適格化）**: **`RO_GPU_QUAL_PASS`**（終了コード `0`、独立判定 PASS）
  - **Phase 2（64 MiB 限定 GPU 割当・5 秒保持・5 秒回復窓、試行 1 回）**: **`LIMITED_GPU_PROBE_PASS`**（終了コード `0`、独立判定 PASS、`pid_gpu_status: "verified"`、新規 OS イベント `0` 件）
  - **注記（未取得）**: 外部 ADLX モニタ（`evox2-adlx-gpu-monitor.exe`）はランナー側の参照パス不整合により本 run では未取得（`available: false`、0 補完なし）。
- 停止境界遵守: 実モデルアクセス・ロード・推論なし、大規模割当なし、既存 B-5 実機配置・`w68`・`build-h3n`・`build-h3t`・GitHub 無改変、`gpu_physical_bound_bytes = UINT64_MAX` / `gpu_nonlocal_bound_bytes = UINT64_MAX` / `model exit 3 / HOLD` 維持。

---

## 1. B1-2B 独立レビュー指摘 9 件への対応結果

| # | 指摘事項 | B1-2C 対応内容 | 検証結果 |
|---|---|---|---|
| 1 | `ro_gpu_qual_probe.cpp` が失敗でも exit 0 | `ro_gpu_qual_probe_r2.cpp` にて全必須条件を評価し、原 JSON を必ず出力しつつ未成立時は `exit 1` | 実機初回で `R0600` ズレを検知し `exit 1` で Phase 2 を自動 HOLD（実証済み） |
| 2 | Python 集計が exit 0 のみで PASS 判定 | `run_b12c_all.py` および `audit_ro_gpu_qual_probe()` で終了コード＋全必須 JSON 項目＋DLL pin を厳密検査 | ユニットテスト + 実機原 JSON 独立判定 PASS |
| 3 | `evox2_limited_gpu_probe.cpp` が heartbeat 未消費 | `evox2_limited_gpu_probe_r2.cpp` で `WaitForMultipleObjects({h_stop, h_beat})` により実効消費・タイムアウト判定を実装 | 実機 5 秒保持で `heartbeat_consumed: 6` 実証 |
| 4 | `emit_mem()` に割当前予算ガードなし | `pre_alloc` 後に RAM / Commit / DXGI local / HIP free の要求全量課金ガードを実装（不足時は `BUDGET_REJECT` exit 20） | ユニットテスト + 実機通過 |
| 5 | B-5 監督と限定 probe の契約差 | `prepare_limited_gpu_probe()` / `audit_limited_gpu_probe()` で `evox2-limited-gpu-probe.exe` 専用・任意 EXE 拒否・`probe_ready` PID/creation FILETIME 照合を確立 | ユニットテスト + 実機 `ready_handshake_ok: true` |
| 6 | `validate_observed_gpu_binding()` が実行経路未接続 | `prepare_b1()` (`schema == 2`) および `prepare_limited_gpu_probe()` の実行経路から必須呼び出しへ接続 | ユニットテスト PASS |
| 7 | 実機 `adapter-binding.json` 形式との不一致 | `parse_live_adapter_binding()` で実機原本（`adapter_luid` 文字列、`pci_instance`、3 BDF、`boot_filetime`）を厳密パース＋原バイト SHA-256 必須照合（省略不可） | 実機 `adapter-binding.json` SHA `bae3e686...` 完全一致 |
| 8 | `identified` JSON 行の Windows パス未エスケープ | `json_escape()` を全文字列フィールドへ適用 | 実機 JSONL 全 7 行パース PASS |
| 9 | 限定 probe 分離ディレクトリの必要 HIP DLL 配置未確定 | `amdhip64_7.dll`, `amd_comgr.dll`, `rocm_kpack.dll` の推移的依存を `dumpbin` で閉包確認し、両隔離ディレクトリへバイト一致配置 | 推移的依存閉包確認 + 両 probe ロード成功 |

---

## 2. ホスト保全・WER 1001 帰属根拠（Section 3）

- **同一 boot・保全**: `boot_record_id = 71271`、`Kernel-General/12.StartTime = 134408486585000000`、`w68` clean (`ce6ce364...`)、電源スキーム高パフォーマンス、競合プロセス 0 件、実機 `adapter-binding.json` SHA-256 `bae3e6862047c48c74d70309e2fef247a1c532afca63648a7ad865e7d65e5ee8` 一致。
- **WER 1001 全 39 件（`RecordId 46358..46398`）の原イベント全文確認**（`evidence/events-pre.json`）:
  - 内訳: `LiveKernelEvent` (`P1: 141` ×17, `P1: 193` ×15, `P1: 1cc` ×1)、`BlueScreen` (`P1: 133` ×2, `P1: d1` ×2, `P1: 19c` ×1)、`AppTermFailureEvent` ×1。
  - 添付ダンプファイルの日付レンジ: **`20260522` 〜 `20261121`**（過去ブートのダンプファイル群）。`20261204` / `evox2` / `llama` を含むイベントは **0 件**。
  - 結論: 今回の GPU 試験・監督・ビルドとは無関係な過去ブート WER キューの再処理であることを原イベント内容から直接立証した。

---

## 3. Phase 1：読み取り専用 HIP API 実測結果（確定値）

- DLL 検索方式: `SetDefaultDllDirectories(LOAD_LIBRARY_SEARCH_APPLICATION_DIR | LOAD_LIBRARY_SEARCH_SYSTEM32)` 戻り値確認 + `LoadLibraryExW(L"amdhip64_7.dll", nullptr, LOAD_LIBRARY_SEARCH_APPLICATION_DIR | LOAD_LIBRARY_SEARCH_SYSTEM32)`（`LOAD_LIBRARY_SEARCH_DEFAULT_DIRS` 不使用）。
- **重要発見・修正（FR-B12C-01）**: 初回実行で生文字列 `"hipGetDeviceProperties"` を `GetProcAddress` したため旧 ABI レイアウトが返り `gcn_arch_name` がズレて `exit 1` で自動 HOLD となった。`EVOX2_STR(hipGetDeviceProperties)`（= `"hipGetDevicePropertiesR0600"`）へ修正したことで完全解決した。
- **実測確定値（`evidence/ro_gpu_qual_probe_r2.stdout.json`）**:
  - **`hipRuntimeGetVersion`**: **`71526333`**（`rc = 0` — 後続 `driver-config.json` の固定根拠値）
  - **`hipGetDeviceCount`**: **`1`**（`rc = 0`）、**`hipGetDevice`**: **`0`**（`rc = 0`）
  - **`hipGetDevicePropertiesR0600`**: `name = "AMD Radeon(TM) 8060S Graphics"`, **`gcn_arch_name = "gfx1151"`**, **`integrated = 1`**, `pci_domain = 0`, **`pci_bus = 197` (`0xc5`)**, `pci_device = 0`, **`total_global_mem = 115,822,067,712 B`** (107.87 GiB)
  - **`hipDeviceGetPCIBusId`**: **`0000:c5:00.0`**（`rc = 0`）
  - **`hipMemGetInfo`**: **`free = 115,659,599,872 B`** (107.72 GiB)、**`total = 115,822,067,712 B`** (107.87 GiB)（`rc = 0`、`free <= total`）
  - **DXGI / D3D12**: `LUID = 0x00000000_0x0000d868`, `Vendor = 0x1002`, `Device = 0x1586`, **`D3D12 node_count = 1`**
  - **実ロード DLL**: 隔離ディレクトリ内の `amdhip64_7.dll` (`546fb3d6...`), `amd_comgr.dll` (`213db0be...`), `rocm_kpack.dll` (`97b59ca4...`) + System32 のみ（推移的依存閉包を `dumpbin` で確認済み）。

---

## 4. Phase 2：64 MiB 限定 GPU 割当試験結果（試行 1 回）

- `run_id`: `37353a163b8cfa0d289dd1bafa94650e`、対象 EXE: `evox2-limited-gpu-probe.exe`（`194,048 B`、`amdhip64_7.dll` 直接インポートなし）
- `child_pid`: `11848`、`creation_filetime`: `134408640749561263`（`probe_ready` と親 `GetProcessTimes` 完全一致）
- 割当条件: `ROCm0`、明示的 `hipMalloc(67,108,864 B)`（64 MiB）1 回のみ、GPU 演算なし、モデルアクセスなし、保持 5 秒、wall 上限 30 秒、heartbeat 間隔 500 ms。
- 実行結果: `hipMalloc rc = 0`、`hipFree rc = 0`、`heartbeat_consumed = 6`、`reason = "normal_complete"`、`exit_code = 0`、named event 3 種解放確認 (`events_cleaned_up = true`)、終了後残留プロセス `0` 件、試験中〜5 秒回復窓の新規 System/Application イベント **`0 / 0` 件**。
- **WDDM PID GPU カウンタ（外部 PDH 実測）**: `pid_gpu_status = "verified"`（2 サンプル取得：`Dedicated = 239,435,776 B`, `Shared = 6,152,192 B`）。
- メモリ課金の詳細分析は `MEMORY-ACCOUNTING-ANALYSIS.md` を参照。

---

## 5. オフラインテスト結果

- `b1-2c-supervisor-candidate/b1-2c-supervisor-tests-full.log`: **Ran 78 tests — 77 PASS / 1 SKIP / 0 FAIL**（既存 B-5 回帰 64 件 + B1-2B 9 件 + B1-2C 新規 5 テストクラス）。
