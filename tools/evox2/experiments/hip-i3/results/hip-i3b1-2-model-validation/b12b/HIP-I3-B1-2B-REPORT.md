# HIP-I3-B1-2B 実施報告書（実行前適格化・B1-2 監督接続・限定 GPU 試験準備）

- 作成日時: 2026-12-04 22:00 JST
- 実行モデル: Gemini 4 Neon Medium
- `rules-main` SHA: `35d3f3184b1fd736b29995769c7f73672a01f555`（clean）
- ベース (`w68`): `ce6ce3646d7da98b028447b8f42697c78f26f897`（clean）、製品 SHA: `a650d641ee99198543697e1e3913c593059721f7`、C3-E commit: `9789d94975fea9dc849b97366a1d8f1004d13a95`
- 総合状態: **保全・6 バイナリ/DLL 適格化・DXGI/D3D12 node 実測・B1-2 監督接続・限定 GPU probe ビルド PASS ／ HIP API 直接実測（`hipRuntimeGetVersion` / `hipMemGetInfo` / `hipDeviceGetPCIBusId`）は `LoadLibraryExW` フラグ制約により未取得（次工程持ち越し）**
- 停止境界遵守: 実モデルアクセス・ロード・推論未実施、限定 GPU 割当 probe 未起動、既存 B-5 実機配置・`w68`・`build-h3n`・`build-h3t`・GitHub 無改変、`UINT64_MAX` および `model exit 3 / HOLD` 維持。

---

## 1. BDF・boot 時刻の訂正記録（Section 3）

前工程（`NEXT-DIAGNOSTIC-EXECUTION-HANDOFF.md` および `test_hip_i3b1_2.py`）の誤記を以下の通り正式訂正した。

| 項目 | 誤記（前工程） | 正値（R4B-2 原本・本工程実機確認済み） | 根拠 |
|---|---|---|---|
| 実機 PCI BDF | `0000:c3:00.0` | **`0000:c5:00.0`**（PCI bus=197, dev=0, fn=0） | R4B-2 `adapter-binding.json` 原本 |
| GPU LUID | `0x00000000_0x0000d868` | **`0x00000000_0x0000d868`**（decimal `55400`） | DXGI `EnumAdapterByLuid` 実測一致 |
| 現 binding SHA-256 | `bae3e686...` | **`bae3e6862047c48c74d70309e2fef247a1c532afca63648a7ad865e7d65e5ee8`** | R4B-2 固定 pin |
| boot record | `71271` | **`71271`** | `Kernel-General/12` 実測 |
| 正しい boot FILETIME | `134408486589425636`（`TimeCreated`） | **`134408486585000000`**（`StartTime` = `2026-12-04T09:04:18.5000000Z`） | `evidence/events-and-boot.json`（XML `EventData/StartTime` 直接抽出） |

- B1-2 `model-load-diag.cpp` には BDF のハードコードが存在しないため、この訂正に伴う再ビルドは不要。
- 本工程の新規テスト（`test_hip_i3_b1_2b_bridge.py`）は実機確定値 `0000:c5:00.0` と `134408486585000000` を基準とし、`c3/c5` 不一致および `StartTime`/`TimeCreated` 取り違えの拒否テストを追加した。

---

## 2. 現 boot・非 CIM 保全監査・全イベント差分（Section 4）

非管理者 SSH での CIM（`Get-CimInstance`）は一切使用せず、Win32 `GlobalMemoryStatusEx` + `Get-WinEvent`（XML `StartTime` 抽出）+ `powercfg` + `tasklist` + `git --no-optional-locks` により取得した（`evidence/events-and-boot.json`, `evidence/summary.json`）。

- **同一 boot 確認**: `boot_record_id = 71271`、`boot_start_filetime = 134408486585000000`（`StartTime = 2026-12-04T09:04:18.5000000Z`、`TimeCreated = 134408486589425636`）。
- **電源・メモリ**: 電源スキーム `8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c (高パフォーマンス)`、空き物理 RAM `27,248,685,056 B`（約 25.38 GiB / 31.65 GiB）、空き Commit `128,674,521,088 B`（約 119.84 GiB / 127.65 GiB）。
- **保全対象**: `w68`（`ce6ce364...`, `clean: true`）、`build-h3n`、`build-h3t`、`b1-2a-r1-src/build`、`b1-2a-r2-build`、`hip-i3c3-b3`（107 ファイル SHA-256 記録 `evidence/live-b3-pins.json`）すべて保全、競合プロセス 0 件。
- **System イベント差分（`RecordId > 71468` → `71495`、計 27 件、`12:11:31Z`〜`12:13:20Z`）**:
  - `Microsoft-Windows-WindowsUpdateClient`: 17 件（ID 44×6, ID 19×6, ID 43×5、すべて `[情報]`）
  - `Microsoft-Windows-Kernel-General`: 8 件（ID 16、すべて `[情報]`）
  - `Service Control Manager`: 2 件（ID 7040、すべて `[情報]`）
  - Display / amdkmdag / WHEA / BugCheck / Resource-Exhaustion / Error / Critical: **0 件**。
- **Application イベント差分（`RecordId > 46336` → `46398`、計 62 件）**:
  - `Windows Error Reporting (ID=1001)`: 39 件（すべて `[情報]`、`2026-12-04T12:34:18.627Z`〜`12:34:19.293Z` の **0.665 秒間**に `LiveKernelEvent` P1:193/1cc および `AppTermFailureEvent` の既存キューが一括バースト再処理された記録。本工程実行時刻 `21:52〜21:57 JST` とは独立）。
  - `Microsoft-Windows-AppXDeploymentServer/Operational (ID=2562)`: 16 件
  - `Microsoft-Windows-Security-SPP (ID=16394/16384)`: 6 件（`[情報]`）
  - `Microsoft-Windows-AppModel-State (ID=4)`: 1 件（`[情報]`）
- **注記**: 前工程 B1-2A-R2 の pre 証拠（CIM 権限エラー欠落分）は失われたままとして扱い、本工程の観測値で遡及補完していない。

---

## 3. 6 バイナリおよび Runtime 依存 DLL 適格化（Section 5）

- **`C:\llama-build\_logs\codex\b1-2a-r2-build\bin\Release` の固定 6 バイナリ**（`evidence/b1-2a-r2-6-binaries.json`）:
  - 全 6 件についてサイズ・SHA-256 完全一致、reparse point なし（`reparse: false`）、`icacls` 取得済み。
- **成功済み `build-h3n\bin\Release` の完全ランタイム一覧**（`evidence/h3n-runtime-dll-inventory.json`）:
  - 20 ファイル（`amdhip64_7.dll`, `amd_comgr.dll`, `rocm_kpack.dll`, `rocblas.dll`, `hipblas.dll`, `libhipblaslt.dll`, `origami.dll`, `rocsolver.dll`, `evox2-build.json`, 他 ggml/llama DLL 群）の SHA-256・reparse なしを確定。
  - `rocblas\library`: 150 ファイル、総計 `16,956,915 B`。
- **`amdhip64_7.dll` の直接依存関係（`evidence/dumpbin_amdhip64_7.txt`）**:
  - `rocm_kpack.dll`, `amd_comgr.dll`（TheRock 側）+ `SETUPAPI.dll`, `KERNEL32.dll`, `USER32.dll`, `GDI32.dll`, `ADVAPI32.dll`（System32 側）。
  - 既存 `build-h3n` や `b1-2a-r2-build` への DLL 追加・上書きは一切実施していない。

---

## 4. 読み取り専用 GPU identity・D3D12 node・DXGI/HIP 適格化（Section 6）

`evidence/ro_gpu_qual_probe.stdout.json`（PID `16172`、creation FILETIME `134408626260730219`、明示的 GPU バッファ割当なし・演算なし）：

- **DXGI 1.4（実測 PASS）**:
  - `hr_factory = 0x00000000`, `hr_enum = 0x00000000`, `hr_desc = 0x00000000`
  - `adapter_luid = 0x00000000_0x0000d868` (`0 / 55400`)、`vendor_id = 0x1002 (4098)`、`device_id = 0x1586 (5510)`、`flags = 0`（非ソフトウェア）、`description = "AMD Radeon(TM) 8060S Graphics"`
  - `dedicated_video_memory = 102,895,403,008 B`（95.83 GiB）、`shared_system_memory = 16,990,504,960 B`（15.82 GiB）
  - **`local`: `hr = 0x00000000`, `Budget = 119,080,601,600 B`（110.90 GiB）, `CurrentUsage = 0 B`**
  - **`nonlocal`: `hr = 0x00000000`, `Budget = 0 B`, `CurrentUsage = 0 B`**
- **D3D12 独立 node 数根拠（実測 PASS）**:
  - `D3D12CreateDevice` (`C:\windows\SYSTEM32\d3d12.dll`): `hr_create = 0x00000000` → **`GetNodeCount() == 1`**。
  - これにより D3DKMT `physical_adapter_count=1` とは独立に、単一 node 構成（`node_index = 0, node_mask = 1`）を SDK API で立証した。
- **HIP API 直接実測（未取得・次工程持ち越し）**:
  - `hip.dll_loaded = false`, `load_error = 126 (ERROR_MOD_NOT_FOUND)`。
  - 原因: `ro_gpu_qual_probe.cpp` にて `SetDefaultDllDirectories(LOAD_LIBRARY_SEARCH_APPLICATION_DIR | LOAD_LIBRARY_SEARCH_SYSTEM32)` 設定後、`LoadLibraryExW(L"amdhip64_7.dll", nullptr, LOAD_LIBRARY_SEARCH_APPLICATION_DIR)` と単体フラグを渡したため、System32 側の `SETUPAPI.dll` 等が検索対象外となった。
  - 対策: `LOAD_LIBRARY_SEARCH_DEFAULT_DIRS` へ 1 行修正すれば AppDir + System32 のみ検索され即解決する（自動修正上限 3 回に達したため本工程では再実行せず、未取得の事実をそのまま記録する）。

---

## 5. B1-2 監督接続候補・オフライン検証（Section 7）

既存 B-5 実機配置を改変せず、`b1-2b-supervisor-candidate/` に分離候補を作成した。
- `hip_i3_contract.py`: `B1_2` ハッシュ集合追加、`LIMITS["schema"]` を `(1, 2)` 化、`validate_gpu_binding()`（8 項目厳格検証）および `validate_observed_gpu_binding()`（実機 binding + `Kernel-General/12.StartTime` + 独立 `node_count` 照合）追加。
- `hip_i3_b1_interface.py`: `check_b1_ready()` のネスト JSON 型一致検証強化（driver JSONL 行 `schema=1` / driver config `schema=2` / C3 capsule `schema=5` を厳格分離）。
- `run_hip_i3_load.py`: `model` コマンド `exit 3 / HOLD` 維持。
- **テスト結果（`b1-2b-supervisor-candidate/b1-2b-supervisor-tests-full.log`）**:
  - B-5 既存回帰 + 新規 B1-2B 接続負例テスト（c3/c5 不一致、StartTime/TimeCreated 取り違え、承認 vs 実機 binding 不一致、config schema 不一致、node 根拠欠測、旧 boot/pin、物理課金上限未確定 HOLD、model exit 3）: **Ran 73 tests — 72 PASS / 1 SKIP / 0 FAIL**。

---

## 6. 限定 GPU 割当 probe 候補の分離ビルド（Section 8）

- ソース: `probes/evox2_limited_gpu_probe.cpp`（ROCm0 のみ、明示的 `hipMalloc` 上限 **64 MiB**、最大 1 allocation、lease/stop/wall 期限管理、必須 `hipFree`）。
- ビルド結果（`C:\llama-build\_logs\codex\b1-2b-limited-probe\evox2-limited-gpu-probe.exe`）:
  - サイズ: `174,080 B`、SHA-256: `e7c58175d7f5bb1615acc20e2e30c146f55a7fb4b1551090581db62f0e81203c`
  - `dumpbin /dependents`（`evidence/dumpbin_limited_probe.txt`）: **`amdhip64_7.dll` への直接インポートなし（PASS）**。
  - **実行有無: `executed: false`（未起動・独立レビュー待ち）**。
  - なお、独立レビュー後の実機実行前に、`ro_gpu_qual_probe.cpp` と同様に `LoadLibraryExW` 第 3 引数を `LOAD_LIBRARY_SEARCH_DEFAULT_DIRS` へ 1 行修正して再ビルドする必要がある。
