# 必須DLL閉包 確定済み／未確定一覧と TOCTOU 対策

## 1. DLL 閉包の区分と確定状態

| 分類 | ファイル名 | 依存形態 | 配置・静的 pin 状態 | Windows 実効ロード・実ファイル pin 状態 |
| --- | --- | --- | --- | --- |
| h3n CORE (6) | `ggml.dll` | EXE 通常 import | **確定済み** (`h3n-expected-runtime.tsv` / R9 自己照合) | 実機起動前未検証（`evox2-pp-a0.exe` 同階層固定） |
| h3n CORE (6) | `ggml-base.dll` | EXE 通常 import | **確定済み** (`h3n-expected-runtime.tsv` / R9 自己照合) | 実機起動前未検証 |
| h3n CORE (6) | `ggml-hip.dll` | `ggml_backend_load` 動的ロード | **確定済み** (`h3n-expected-runtime.tsv` / R9 自己照合) | 実機起動前未検証 |
| h3n CORE (6) | `amdhip64_7.dll` | `ggml-hip.dll` 通常 import | **確定済み** (`h3n-expected-runtime.tsv`) | 実機起動前未検証 |
| h3n CORE (6) | `hipblas.dll` | `ggml-hip.dll` 通常 import | **確定済み** (`h3n-expected-runtime.tsv`) | 実機起動前未検証 |
| h3n CORE (6) | `rocblas.dll` | `hipblas.dll` 通常 import | **確定済み** (`h3n-expected-runtime.tsv`) | 実機起動前未検証 |
| h3n 残り (5) | `amd_comgr.dll` | `amdhip64_7.dll` 通常 import | **確定済み** (`h3n-expected-runtime.tsv`) | 実機起動前未検証 |
| h3n 残り (5) | `rocm_kpack.dll` | `amdhip64_7.dll` 通常 import | **確定済み** (`h3n-expected-runtime.tsv`) | 実機起動前未検証 |
| h3n 残り (5) | `rocsolver.dll` | `hipblas.dll` 通常 import | **確定済み** (`h3n-expected-runtime.tsv`) | 実機起動前未検証 |
| h3n 残り (5) | `libhipblaslt.dll` | `rocblas.dll` 通常 import | **確定済み** (`h3n-expected-runtime.tsv`) | 実機起動前未検証 |
| h3n 残り (5) | `origami.dll` | `libhipblaslt.dll` 通常 import | **確定済み** (`h3n-expected-runtime.tsv`) | 実機起動前未検証 |
| 配置データ (250) | `rocblas\library\*`, `hipblaslt\library\*` | ランタイムデータ | **確定済み** (`h3n-expected-runtime.tsv` 事前 pin 対象) | module census 対象外（配置 pin 維持） |
| MSVC CRT (3) | `msvcp140.dll`, `vcruntime140.dll`, `vcruntime140_1.dll` | EXE / h3n 通常 import | **候補確定（実ファイル pin 未確定）** | **未確認**（EVO-X2 実機で絶対パス・由来・版・サイズ・SHA-256 を採取し capsule 拘束が必要） |
| UCRT 実ホスト (1+) | `ucrtbase.dll` (候補) | `api-ms-win-crt-*` の実ホスト | **候補確定（実ホスト解決先・pin 未確定）** | **未確認**（API-set 名を実ファイル証跡として受理禁止。EVO-X2 実機で実ホストを確定） |
| OpenMP (1) | `libomp140.x86_64.dll` | `ggml-base.dll` 通常 import | **候補確定（実ファイル pin 未確定）** | **未確認**（承認済み検索環境での実解決パス・由来・版・SHA-256 を実機確認が必要） |
| 遅延 import | `SHELL32.dll`, `ole32.dll` (`amd_comgr.dll` 遅延) | 遅延 import | `optional_delay_imports` で別管理 | **未確定**（`small-2-valid` で必須かは実機確認対象） |

## 2. TOCTOU・reparse・alias 対策 (`PinnedFileGuard`)

- **実装範囲** (`candidate-source/r1/run_pp.py`):
  - 起動前の `approved()` で、worker EXE・h3n DLL 11本・承認済み外部 DLL（CRT / UCRT 実ホスト / OpenMP）を対象に `PinnedFileGuard.pin()` を実行。
  - symlink / reparse point (`FILE_ATTRIBUTE_REPARSE_POINT`) および非正規パス・`\\?\` alias を拒否。
  - 開いたファイルハンドルから直接 SHA-256・サイズ・ファイル identity（Windows: `dwVolumeSerialNumber` + `nFileIndexHigh/Low` + `GetFinalPathNameByHandleW`、POSIX: `st_dev` + `st_ino`）を照合し、読取り専用ハンドルを post-run の `audit_internal_census()` 完了まで保持。
  - `audit_internal_census()` 内で `file_guard.verify_unchanged()` を実行し、実行中の置換・リネーム・reparse 化を検出する。
- **実機未確認事項（重要）**:
  - Windows の `CreateFileW(..., GENERIC_READ, FILE_SHARE_READ, ...)`（書込み・削除共有を拒否）でハンドルを保持した状態で、Windows loader (`CreateProcess` / `LoadLibrary` / `ggml_backend_load`) が正常にロード・実行できるかは **Windows 実機未検証**。
  - 実機で無害 worker により loader 互換性・共有モード・保持期間を検証するまで、実機起動可能な承認済み capsule は作成しない。
  - 大規模な新規カーネル／ドライバ監視基盤は導入しておらず、既存の `run_pp.py` 内の限定ハンドル保持に留めている。
