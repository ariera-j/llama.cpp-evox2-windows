# APPROVAL-AND-TIMING：承認・実行タイムラインおよび前工程実績

---

## 1. 前フェーズ（HIP-I3-B1-2E-C）エージェント実績（運用者提供記録）

- **使用モデル**: Gemini 4 Neon Medium
- **週間クォータ変化**: `31.64%` → `29.26%`（消費 `2.38%`）
- **5時間クォータ変化**: `74.47%` → `65.96%`（消費 `8.51%`）
- **Context 使用量**: `104.7K` → `208.7K`
- **手動承認回数**: 運用者手動承認 `14` 回以上、成果物内操作記録 `16` 件（差は未確定）
- **進捗確認メッセージ**: `1` 回
- **推論再試行回数**: `0` 回（PowerShell 後処理ハングあり）

---

## 2. 本フェーズ（HIP-I3-B1-2E-D）実行承認・修正記録

- **使用モデル**: Gemini 4 Hydrogen Medium
- **承認区分**: 運用者在宅中の 32k および 64k 各単発 1 回の性能計測（128k/256k・追加モデル・自動再試行なし）
- **補助処理修正回数**: `0` 回（`b12ed_precheck.py`・`b12ed_local_matrix.psd1`・`b12ed_matrix_32k_64k.psd1` すべて初回で正常動作）

---

## 3. 本フェーズ（B1-2E-D）サンドボックス外承認操作記録

| # | 時刻 (JST) | 操作内容 | 結果 |
|---|---|---|---|
| 1 | 12:21:33 | `scp`: `b12ed_precheck.py`, `b12ed_local_matrix.psd1`, `b12ed_matrix_32k_64k.psd1` を EVO-X2 へ転送 | 成功 (`rc=0`) |
| 2 | 12:22:02 | `ssh`: `b12ed_precheck.py` + `Invoke-BenchmarkMatrix.ps1 -PlanOnly` 実行 | 成功 (`rc=0`, 全項目 GO & `M001/M002` 展開確認) |
| 3 | 12:22:28 – 12:28:16 | `ssh`: `Invoke-BenchmarkMatrix.ps1 -OnlyCase 32k -MaxRuns 1 -StopOnError` | 成功 (`rc=0`, `Status=OK`, `5.533 min`) |
| 4 | 12:28:30 (中断→12:41:23 完了) | `scp -r`: `b12ed_precheck.json` + 32k 単発ログ + 32k Matrix バッチログ回収（途中回線断により再実行で完了） | 成功 (`rc=0`) |
| 5 | 12:42:10 – 12:50:22 | `ssh`: 32k 後イベント差分検査 + `Invoke-BenchmarkMatrix.ps1 -OnlyCase 64k -MaxRuns 1 -StopOnError` | 成功 (`rc=0`, `Status=OK`, `7.864 min`) |
| 6 | 12:50:34 | `ssh`: 64k 後回復・残留・P-MODE・イベント差分確認 (`b12ed_postcheck.json`) | 成功 (`rc=0`, 残留 `0`, 異常イベント `0`) |
| 7 | 12:50:47 | `scp -r`: `b12ed_postcheck.json` + 64k 単発ログ + 64k Matrix バッチログ回収 | 成功 (`rc=0`) |
| 8 | 12:53 頃 | `install -m 0640`: 検証済み ZIP を `/srv/evox2-handover/` へ公開 | 公開工程で実施 |
