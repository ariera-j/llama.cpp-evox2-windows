# HIP-3D-1 / HIP-3D-1A / HIP-3D-1B 自己レビュー報告書（2026-11-29）

## 1. レビュー対象

- [run_hip3d_suite.py](file:///home/antigravity/workspaces/evox2-controller/review/hip3d/run_hip3d_suite.py)
- [test_run_hip3d_suite.py](file:///home/antigravity/workspaces/evox2-controller/review/hip3d/test_run_hip3d_suite.py)
- [README.md](file:///home/antigravity/workspaces/evox2-controller/review/hip3d/README.md)

## 2. HIP-3D-1A 修正点の確認

1. **固定 hash 照合の実行順序（A）**：
   - controller 側：`verify_pinned_configuration()` で `hip3d-handoff-20261129.json` の SHA-256 (`001434e6...`) と埋め込み値の一致を起動前に確認。
   - 実機側：`build_pre_audit_ps()` で 24 成果物 SHA-256 全件照合と通常版混在拒否を、`Test-Evox2RuntimeArtifacts`、`dumpbin`、`llama-cli --list-devices`、`fixtures.py reference` の **前** に配置（`test_12` で静的順序を確認）。
2. **GPU 実行環境確認（B）**：
   - `GGML_CUDA_ENABLE_UNIFIED_MEMORY`、`GGML_CUDA_NO_PINNED`、`GGML_CUDA_NO_VMM`、`HIP_VISIBLE_DEVICES`、`ROCR_VISIBLE_DEVICES`、`CUDA_VISIBLE_DEVICES`、`GPU_DEVICE_ORDINAL`、`HSA_OVERRIDE_GFX_VERSION` を pre-audit と各ケース起動前に検査・記録。
   - `llama-cli --list-devices` で `ROCm0: AMD Radeon.*8060S` の単一列挙を要求（`test_13` で確認）。
3. **Python 実行ファイルの固定（C）**：
   - `C:\Python314\python.exe` に完全固定し、TheRock venv 優先および PATH fallback を削除（`test_12` で確認）。
   - pre-audit で `PythonExe`、`PythonSha256`、`PythonVersion`、`PythonSysExecutable`、`PythonBasePrefix` を取得・検証し、各ケース起動前に同一 Python SHA-256 を再照合（`test_14` で確認）。
4. **Runtime 依存関係と製品 SHA（D）**：
   - `Evox2.RuntimeDependencies.psm1` の schema に合わせて `RuntimePolicy`、`RuntimeDataTrees`、`RuntimeDependencies.External`、`RuntimeDependencies.DataTrees` を `RuntimeDetails` に記録。
   - `codex/vulkan-manifest-cpu-variants-20261124` の GitHub ref と固定製品 SHA `a650d641ee99198543697e1e3913c593059721f7` の一致を照合（`test_14` で確認）。

## 3. HIP-3D-1B 構文修正の確認

- `build_pre_audit_ps()` および `build_case_ps()` の二重引用符内変数参照（`$k:`, `$i:`, `$caseId:`）を `${k}:`, `${i}:`, `${caseId}:` へ修正し、正当な `$env:` 以外に同種の未波括弧コロン参照がないことを確認（`test_16` で検証）。
- controller 環境（Linux）には `pwsh` / `powershell` が未導入のため、実 PowerShell パーサ（`Parser.ParseInput`）による構文検査は未実施（新規インストールは不要ルールに従い未導入）。

## 4. 検証範囲の区別と未実施事項

- **Python mock 検証済み**：`py_compile` PASS、オフライン `unittest` **16/16 PASS**（0.116 秒）。PowerShell スクリプトの文字列・実行順序・`$input` 不使用・未波括弧コロン変数不在・controller 側合否/回収ロジックを検証。
- **未実施（実機操作禁止範囲のため）**：実機 Windows PowerShell 5.1 での `build_pre_audit_ps()` / `build_case_ps()` の実実行、HIP-3D-2 pre-audit、HIP-3E GPU 検証。
- **未確定実測値**：`C:\Python314\python.exe` の実機 SHA-256 / バージョン / `sys.base_prefix`、および `RuntimeDetails` の実データは HIP-3D-2 実機 pre-audit で確定する。
