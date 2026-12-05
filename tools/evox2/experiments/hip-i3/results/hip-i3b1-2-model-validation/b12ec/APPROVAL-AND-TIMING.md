# APPROVAL-AND-TIMING：承認・実行タイムラインおよび B2 実績

---

## 1. 前フェーズ（HIP-I3-B1-2E-B2）エージェント実績（運用者提供記録）

- **使用モデル**: Gemini 4 Neon Medium
- **週間クォータ変化**: `33.86%` → `31.64%`（消費 `2.22%`）
- **5時間クォータ変化**: `83.36%` → `74.47%`（消費 `8.89%`）
- **Context 使用量**: `450.7K` → `104.7K`（圧縮あり）
- **手動承認回数**: 約 `6` 回（操作記録 `6` 回）
- **実モデルロード試行回数**: `1` 回（再試行 `0` 回）

---

## 2. 本フェーズ（HIP-I3-B1-2E-C）実行承認・条件

- **使用モデル**: Gemini 4 Neon Medium
- **承認区分**: 運用者在宅中の別限定実験としての初回短時間推論 1 回（B2 load-only 承認は流用せず）
- **推論試行回数**: `1` 回（自動再試行 `0` 回）
- **32k / 64k 本計測**: 未実行（`-PlanOnly` 展開まで）

---

## 3. 本フェーズ（B1-2E-C）サンドボックス外承認操作記録

| # | 時刻 (JST) | 操作内容 | 結果 |
|---|---|---|---|
| 1 | 11:09:30 | `scp`: `b12ec_preflight.py` を EVO-X2 へ転送 | 成功 (`rc=0`) |
| 2 | 11:10:25 | `ssh`: `b12ec_preflight.py` 実行（boot / P-MODE / RAM 6サンプル回復 / ADLX / `w68/build-h3n` / モデル確認） | 成功 (`rc=0`, 全項目 GO) |
| 3 | 11:11:04 | `scp`: `b12ec_preflight.json`, `b12ec_cli_help.txt` をローカル回収 | 成功 (`rc=0`) |
| 4 | 11:12:21 | `scp`: `b12ec_local.psd1`, `b12ec_prompt.txt`, `b12ec_dryrun.ps1` を転送 | 成功 (`rc=0`) |
| 5 | 11:12:35 | `ssh`: `b12ec_dryrun.ps1` 実行（`Measure-LlamaCli.ps1 -DryRun` + 入力確認） | 成功 (`rc=0`) |
| 6 | 11:14:37 | `scp`: `b12ec_run_short.ps1` を転送 | 成功 (`rc=0`) |
| 7 | 11:16:35 | `ssh`: `b12ec_run_short.ps1` 実行（初回短時間推論 1 回） | `llama-cli` & `Measure-LlamaCli.ps1` は `11:22:40` 頃に `OK / rc=0` 完了（後処理ハングにより 12:03 キャンセル） |
| 8 | 11:22:17 | `ssh`: 実行中ログ確認（既に推論完了・出力確認済みを確認） | 取得完了 |
| 9 | 12:04:25 | `ssh`: 終了後状態・イベント差分・P-MODE 確認 (`b12ec_postcheck.json`) | 成功 (`rc=0`) |
| 10 | 12:05:23 | `scp -r`: `b12ec_postcheck.json` + 推論・監視原ログ16ファイル全件回収 | 成功 (`rc=0`) |
| 11 | 12:06:55 | `ssh`: 残留 PowerShell プロセス確認（PID `9856` 特定） | 成功 (`rc=0`) |
| 12 | 12:07:23 | `ssh`: `local.codex.psd1` 確認 + 残留回収試行 | `local.codex.psd1` 取得成功 |
| 13 | 12:08:14 | `scp`: `b12ec_local_matrix.psd1`, `b12ec_matrix_32k_64k.psd1`, `b12ec_planonly.ps1` を転送 | 成功 (`rc=0`) |
| 14 | 12:08:35 | `ssh`: `b12ec_planonly.ps1` 実行（32k/64k 入力 SHA-256 取得、`-ConfigPath` 引数誤りで PlanOnly のみ失敗） | 入力 SHA-256 確定 |
| 15 | 12:09:29 | `ssh`: `Stop-Process -Id 9856 -Force` + RAM 回復確認 + `Invoke-BenchmarkMatrix.ps1 -Plan ... -PlanOnly` | 成功 (`rc=0`, RAM `24.38 GiB` 回復 & `M001/M002` 展開確認) |
| 16 | 12:12 頃 | `install -m 0640`: 検証済み ZIP を `/srv/evox2-handover/` へ公開 | 公開工程で実施 |

---

## 4. 短時間推論タイムライン（`20261205-111736-974-cli-rocm-b12705-ctx2048-6f85b6143a35`）

| 時刻 (JST) / 経過 | イベント | 備考 |
|---|---|---|
| `11:17:46` | ADLX 監視・RAM 詳細監視 (250 ms) 開始 | Pre 3秒、ベースライン RAM 空き `25.926 GiB`, VRAM `393 MB` |
| `11:17:49` (`0.00 s`) | `llama-cli.exe` (PID `13348`) 起動 | `load_mode = none`, `ROCm0`, `49/49 layers` |
| `11:17:51` (`+2.36 s`) | `ROCm0` モデルアリーナ `88,645.76 MiB` + `CPU` `497.31 MiB` 確保 | `offloaded 49/49 layers to GPU` |
| `11:21:42` (`+233.08 s`) | モデルロード完了 → `llama_context` 構築開始 | KV `48 + 12 MiB`, RS `112.57 MiB`, compute `420.05 MiB` |
| `11:21:42` (`+233.18 s`) | Warmup 開始 → `1.633 s` で完了 | `model loaded` (`+234.93 s`) |
| `11:21:45` (`+235.14 s`) | PP (27 tokens) → TG (32 tokens) 実行 | PP `1,273.82 ms` (`21.20 tok/s`), TG `2,651.60 ms` (`11.69 tok/s`), ADLX ピーク `90,152 MB / 40 °C / 68 W / 79%` |
| `11:21:48` (`+239.07 s`) | `llama-cli.exe` 正常終了 (`ExitCode = 0`) | メモリ解放 |
| `11:21:50` – `11:21:54` | Post 監視完了 | VRAM `393 MB` 復帰、RAM 空き `25.901 GiB` (`WithinTolerance`)、Commit `7.814 GiB` |
