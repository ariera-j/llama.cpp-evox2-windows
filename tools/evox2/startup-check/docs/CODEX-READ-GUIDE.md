# Codex 向け結果読み取り手順 (`CODEX-READ-GUIDE.md`)

1. **整合性検証**: まずレビュー用コピーの `SHA256SUMS` を検証する。
   ```bash
   python3 -B Verify-Evox2StartupPackage.py --verify-dir <review_copy_dir>
   ```
2. **取得権限・状態の確認**: `collection-status.json` と `SUMMARY.md` を読み、以下を確認する。
   - `elevation_context.elevation_label`（`elevated_admin` の成功を `non_elevated_standard` の成功と混同しない）。
   - 各項目の `exit_status`（`ok`, `partial`, `service_not_found`, `access_denied`, `timeout`）。
3. **環境・更新・資源**:
   - `environment.json`: OS build/UBR、現 boot `record_id` / `filetime_str`、DXGI LUID、P-MODE、Git clean 状態。
   - `updates.json`: `pending_reboot.any_pending`、サービス状態、2 点観測でのプロセス活動（`cpu_status` 欠測時は未確定）。
   - `resources.json`: `GetPerformanceInfo` 物理 RAM/Commit、PDH GPU Dedicated/Shared、競合プロセス。
4. **イベント・WER・固定入力**:
   - `events-system.jsonl` / `events-application.jsonl`（またはサニタイズ済みレビュー表）を既存の固定 `events.py` (`EventAudit`) に入力して分類する。本ツール出力だけで安全許可・カーソル拘束を行わない。
   - `wer-targets.json` で重複排除済み対象と `RecordID` 対応を確認し、`wer-metadata.json` が承認済み読み取り結果を持つ場合は `read_approval_only=true` / `event_disposition_approved=false` を確認した上で、`relation_to_boot` と `abs_delta_sec_exact` を参照する。
   - `fixed-inputs.json` で `fail_count == 0` を確認する。
