# B05 ON 再開可否と操作者チェックリスト

## 1. 既存 B05 OFF の扱い（保全必須）

- 対象: `C:\llama-build\automation\e2c2-20261220\runs\e2c2-b05-off-001`
- `result.json` SHA-256: `e81ac7c8375c82a429396107f5d4e86a4ba691f0fdf2f613621b71c66d514883`（無変更保全）
- 記録値: PP `125.03 tok/s`, TG `11.57 tok/s`, Prompt `61789`, Gen `512`, MTP acceptance `303/413`, CLI exit `0`, status `HOLD` (`monitor_ended`), R1C 32/33 PASS, RAM/GPU 回復正常, `event_clean=true`
- 扱い: 操作者レビューによる条件付き採用候補。再計測および元 `HOLD` の上書きは行わない。

## 2. B05 ON 再開可否の比較

### 案 A: R1D-R1 をレビュー後に実運用へ反映して計測（推奨）

- **採用条件**:
  - 本レビュー ZIP の `Invoke-Attended.r1d-r1.diff`、`REPORT.md`、`r1d-r1-test-results.json`（34/34 PASS）を操作者が承認すること。
  - WER 39 件（`Application 53401–53439`）が過去 `47400–47438` との XML 識別子 39/39 完全一致の再掲であることを操作者が確認・処置承認すること。
  - `ai` 対話セッションで既存 `cmd`/`powershell` 4 件（`17964, 2552, 4896, 9560`）が競合プロセスでないこと、および P-MODE / LUID を再確認すること。
- **変更対象ファイルと期待 SHA-256**:
  - `C:\llama-build\automation\e2c2-20261220\Invoke-Attended.ps1`（1 ファイルのみ）
  - 変更前（R1B）: `6329632921a284ba887c3601f94d0f58c84ae4e2c4b8dc1d30a272153be71ac1`
  - 変更後（R1D-R1）: `f4082d7ed8c4ec563353a4fdf86fa42362309520dbe12a273e374315406a45e1`
  - 無変更確認: `Read-PpEventDelta.ps1` (`afe2b1268b0c29cfe943ef7e0e8f34920a0ed0dacf7b9f76bc3fb88907ab472d`)
- **既存ファイルのバックアップ手順**:
  ```powershell
  Copy-Item -LiteralPath 'C:\llama-build\automation\e2c2-20261220\Invoke-Attended.ps1' `
            -Destination 'C:\llama-build\automation\e2c2-20261220\Invoke-Attended.ps1.bak-r1b' -Force
  Get-FileHash -Algorithm SHA256 'C:\llama-build\automation\e2c2-20261220\Invoke-Attended.ps1.bak-r1b'
  ```
- **反映後の確認手順**:
  1. `Invoke-Attended.ps1` の SHA-256 が `f4082d7ed8c4ec563353a4fdf86fa42362309520dbe12a273e374315406a45e1` と一致することを確認。
  2. `Invoke-Attended.ps1 -Mode Plan -Case b05-on`（exit 0、Run ディレクトリ非消費）を確認。
  3. `Invoke-Attended.ps1 -Mode Check -Case b05-on`（exit 0、`runtime_hashes_ok=274`, `external_hashes_ok=23`, `tool_hashes_ok=132`）を確認。
  4. 有人 `ai` セッションで、現在の `TargetLuid`・`ExpectedBootFileTime`（`134422094525000000` 相当、直前再取得値を使用）・操作者確認済みカーソル（`ReviewedSystem=78667`, `ReviewedApplication=53443`、開始前に追加イベントがないか再確認）を明示指定して B05 ON を実行。
- **WER レビューの残課題**:
  - `evox2-runner` 権限では `Report.wer` 本体の再読取り・原発生 FILETIME 再取得は不可。過去 XML 識別子 39/39 一致（`wer-39-comparison.tsv`）で十分か、管理者による追加確認を行うかは操作者判断。

### 案 B: 既存 R1B のまま計測継続（代替案）

- **安全条件**: 既存 R1B の全安全停止条件・イベント判定・閾値はそのまま維持されている。
- **リスク**: Resource 監視の正常終了が CLI 正常終了よりわずかに早い場合、`monitor_ended` による不要な `HOLD` が再発する可能性がある（B05 OFF と同様）。
- **再発時に操作者が確認すべき証跡**: `result.json` の `child_exit`, `stop_reason`, `event_clean`, `ram_detail.SystemRecovery`, `ram_detail.GpuRecovery`, `residual_pids`, `adlx_exit`, `resource_exit`, `cli_metrics`。
- **計測前に必要な条件**: 案 A と同様に、WER 39 件の確認・処置承認、確認済みカーソル指定、P-MODE / LUID / 競合プロセス確認が必須。
