# FAILURE-REGISTER（エラー・不具合および修正記録）

| ID | 発生フェーズ | 事象 | 原因 | 対応・恒久対策 | 状態 |
|---|---|---|---|---|---|
| FR-B12-01 | ローカルコード精査（ビルド前） | `model-load-diag.cpp` にて `u64(gb, "node_index")` および `u64(gb, "adapter_luid_low")` を既定 `zero=false` で呼び出していた | 既存ヘルパー `u64(obj, key, bool zero = false)` は `0` を拒否する仕様であり、実機の `node_index=0` で必ず失敗する潜在バグ | ビルド前に発見し `u64(gb, "adapter_luid_low", true)` / `u64(gb, "node_index", true)` へ修正、パッチ再生成 | 解消済み（ビルド前） |
| FR-B12-02 | ローカルオフラインテスト作成 | `test_hip_i3b1_2.py` 初回実行時に `AuditError` / `PASS` / `reason` キーの想定差異で失敗 | `audit.py` は例外送出ではなく `{"status": "REJECT", "errors": [...]}` / `{"status": "PLACEMENT_PASS"}` を返す契約 | 既存 `test_hip_i3b1.py` の契約に合わせてテストアサーションを修正し、45 件（42 PASS / 3 SKIP）全合格を確認 | 解消済み |
| FR-B12-03 | EVO-X2 B1-2A-R2 初回実行 (rc=2) | `run_b12a_r2_build.py` が `ABORT_DIRTY_BASE` (exit 2) で即時停止 | `BASE_REPO` に `C:\llama-build\automation\llama.cpp-evox2-windows` を指定したが、ベースコミット `ce6ce364...` の正本は `C:\llama-build\automation\w68` | `BASE_REPO` を `C:\llama-build\automation\w68` へ修正し、B1-2A-R1 と同じ `git archive` + `--no-optional-locks` + `-DCMAKE_PREFIX_PATH` 構成に統一して再実行、1 発 PASS | 解消済み |
| FR-B12-04 | EVO-X2 ビルドスクリプト内 `pre_state`/`post_state` | `Get-CimInstance Win32_OperatingSystem` が `HRESULT 0x80041003 (PermissionDenied)` | `evox2-runner` は非管理者アカウントであり WMI `Win32_OperatingSystem` クエリ権限がない | Win32 `GlobalMemoryStatusEx` (`ctypes`) + `Get-WinEvent` (`System`/`Application`/Kernel-General ID 12) で別途ポストビルド保全確認を取得し `post-build-host-preservation.json` に保存 | 解消済み |
| FR-B12-05 | EVO-X2 ポストビルド保全確認ワンライナー (rc=1) | `python -c "...; class M..."` で `SyntaxError` | Python でセミコロン直後に `class` 文を置けない構文制約 | `ssh -T ... "python -"` による標準入力パイプ形式へ変更し即時 PASS | 解消済み |
