# 入力マニフェスト仕様 (`evox2-startup-manifest-v1`, R2)

`Invoke-Evox2StartupCheck.ps1` は可変情報を本仕様の JSON マニフェストから読み取る。

## 必須・主要フィールド

| フィールド | 型 | 説明 |
|---|---|---|
| `schema_version` | string | 固定値 `"evox2-startup-manifest-v1"` |
| `experiment_id` | string | 実験識別ラベル |
| `repo_root` | string | 読み取り専用 Git 確認対象の専用 clone パス |
| `output_root` | string | 一意出力ディレクトリの親パス |
| `official_previous_cursors` | object | **必須**: `System`, `Application`, `boot_record`, `boot_filetime`, `official_verdict` (`"PASS"` 固定), `source_evidence_ref`（非空）。HOLD 観測値からの自動昇格は拒否される。 |
| `observed_prior_state` | object | **任意（参考情報）**: 前回 HOLD 観測のカーソル・`unapproved_event_count`・`prior_evidence_ref`。開始カーソルには使用しない。 |
| `event_limits` | object | `max_events_per_channel` (1..50000), `max_xml_chars` (512..262144), `max_message_chars` |
| `tool_paths` | object | 各項目が `{ "path": "...", "expected_sha256": "<64hex>" }` 形式（SHA-256 照合必須） |
| `services_to_check` | string[] | 明示列挙するサービス名一覧（1..64 件） |
| `competitor_process_names` | string[] | 競合・既存 worker 確認対象プロセス名 |
| `update_pending_reboot_keys` | string[] | 再起動待ち確認対象の固定レジストリキー |
| `fixed_files` | object[] | `{ "label", "path", "expected_sha256" }` の配列（1 件以上） |

例: [startup-manifest.example.json](../configs/startup-manifest.example.json), 53 ファイル版 [startup-manifest.hip5c2b-53files.example.json](../configs/startup-manifest.hip5c2b-53files.example.json)。
