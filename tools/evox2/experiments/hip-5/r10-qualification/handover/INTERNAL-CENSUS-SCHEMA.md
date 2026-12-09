# PP-A0 内部モジュール採取 Schema 仕様 (`pp-a0-module-census-v1`)

## 1. Sidecar ファイル配置と確定順

- ファイル名: `<worker_output_dir>/module-census.json`
- 一時ファイル名: `<worker_output_dir>/module-census.json.tmp`
- 確定手順:
  1. `gpu.cpp::measure()` にて `out.reference_ms = ms(ref)` 直後・`backend_teardown` マーカー直前に1回採取し、`measurement::census` に保持。
  2. `measure()` 終了による RAII で GPU 資源（`ggml_backend_buffer` / `ggml_backend`）を解放。
  3. `run_gpu()` の `file_output` フェーズにて `write_module_census()` を `write_report()` より前に実行し、`.tmp` へ全量書込み・flush・close 後、同一ディレクトリ内で `module-census.json` へ rename 確定。
  4. 続けて `write_report()` で `schedules.json` / `ops.csv` / `result.json` を確定し、最後に終端マーカー (`complete` または `numeric_fail`) を出力。
- 既存 `result.json` (`pp-a0-result-v1`) および `ops.csv` の schema・タイマー定義（`files_ms` を含む）は一切変更しない。

## 2. Sidecar JSON Schema (`pp-a0-module-census-v1`)

UTF-8、厳密 JSON（重複キー・NaN/Infinity・未知キー・256 KiB 超過を拒否）。

| フィールド | 型 | 制約 |
| --- | --- | --- |
| `schema` | string | 固定値 `"pp-a0-module-census-v1"` |
| `run_id` | string | capsule `run_id` と一致（`[A-Za-z0-9_-]{1,80}`） |
| `process_index` | uint32 | capsule `process_index` と一致（`1..2^32-1`） |
| `pid` | uint32 | R1 元 handle で取得した `owned.identity.pid` と一致 |
| `creation_filetime` | string | 10進 uint64 文字列（先頭0禁止）、`owned.identity.filetime` と一致 |
| `qpc_frequency_hz` | string | 10進 uint64 文字列、`> 0` |
| `validate_qpc` | string | 10進 uint64 文字列、`PP-A0 phase=validate ... qpc=<N>` と一致 |
| `capture_begin_qpc` | string | 10進 uint64 文字列 |
| `capture_end_qpc` | string | 10進 uint64 文字列 |
| `teardown_qpc` | string | 10進 uint64 文字列、`PP-A0 phase=backend_teardown ... qpc=<N>` と一致 |
| `capture_ms` | number | 有限非負実数（採取処理のみの所要時間。既存性能タイマーと分離） |
| `enumeration_passes` | integer | 固定値 `2`（2回列挙のハンドル集合一致確認を実施した証跡） |
| `module_count` | integer | `len(modules)` と一致、`1..512` |
| `modules` | array[string] | 1回の snapshot で列挙された絶対パス一覧（1..512件、各 `< 32768` UTF-16 単位、制御文字・`..`・`\\?\`・API-set 名禁止） |

### 順序条件

同一 worker スレッドの同一 QPC 軸において厳密な不等式を要求する：

```text
validate_qpc < capture_begin_qpc <= capture_end_qpc < teardown_qpc
```

境界同 tick（`validate_qpc == capture_begin_qpc` または `capture_end_qpc == teardown_qpc`）は順序未証明として C++・Python 双方で拒否する。

## 3. stdout マーカー拡張

- `validate`: `PP-A0 phase=validate utc_ms=<int64> qpc=<uint64>`
- `backend_teardown`: `PP-A0 phase=backend_teardown utc_ms=<int64> qpc=<uint64>`
- その他のフェーズマーカーは従来形式のまま変更しない。
- `supervisor.py` の `Gate.worker_phase` 状態機械は無変更のまま、`run_pp.py` が `qpc=<uint64>` を抽出・照合し `worker_phase_qpc` として journal に記録する。

## 4. Capsule 閉包 Schema (`pp-a0-module-closure-v1`)

`module_evidence_mode: "internal-census-v1"` の capsule は `module_closure` を必須とする。

```json
{
  "schema": "pp-a0-module-closure-v1",
  "h3n_required": [
    "amd_comgr.dll", "amdhip64_7.dll", "ggml-base.dll", "ggml-hip.dll",
    "ggml.dll", "hipblas.dll", "libhipblaslt.dll", "origami.dll",
    "rocblas.dll", "rocm_kpack.dll", "rocsolver.dll"
  ],
  "external_required": {
    "msvcp140.dll": { "path": "...", "origin": "...", "version": "...", "bytes": 1, "sha256": "<64-hex>", "role": "crt" },
    "vcruntime140.dll": { "path": "...", "origin": "...", "version": "...", "bytes": 1, "sha256": "<64-hex>", "role": "crt" },
    "vcruntime140_1.dll": { "path": "...", "origin": "...", "version": "...", "bytes": 1, "sha256": "<64-hex>", "role": "crt" },
    "ucrtbase.dll": { "path": "...", "origin": "...", "version": "...", "bytes": 1, "sha256": "<64-hex>", "role": "ucrt-host" },
    "libomp140.x86_64.dll": { "path": "...", "origin": "...", "version": "...", "bytes": 1, "sha256": "<64-hex>", "role": "openmp" }
  },
  "optional_delay_imports": []
}
```

- プレースホルダや未確認ハッシュ・API-set 名（`api-ms-win-*`, `ext-ms-*`）は `approved()` で起動前に拒否される。

## 5. R1 監査成果物 (`census-audit.json` / `outcome.json`)

- `census-audit.json` (`schema: "pp-a0-census-audit-v1"`): 採用 sidecar の `sidecar_sha256`, `sidecar_bytes`, identity, QPC 4境界, `verified_modules`, `toctou_guard_verified` を保存。
- `outcome.json`: `module_evidence_mode`, `audit_failure_class` (`null` / `"evidence_fail"` / `"numeric_fail"` / `"monitor_fail"`), `internal_census_verified`, `census_sha256` を記録。
- `connect.py` は `internal-census-v1` において `outcome.json` の `internal_census_verified == true`・有効 `census_sha256`・`audit_failure_class == null`・observer 終了監査成立をすべて満たさない限り接続 PASS を確定しない。
