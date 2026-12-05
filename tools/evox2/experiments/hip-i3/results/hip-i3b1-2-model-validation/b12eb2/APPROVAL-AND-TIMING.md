# APPROVAL-AND-TIMING：承認・実行タイムラインおよび前フェーズ実績

---

## 1. 前フェーズ（HIP-I3-B1-2E-B1）実行実績（運用者提供記録）

- **使用モデル**: Gemini 4 Neon Medium
- **手動承認回数**: `12` 回
- **週間クォータ変化**: `38.24%` → `33.86%`（消費 `4.38%`）
- **5時間クォータ変化**: `100%` → `83.36%`（消費 `16.64%`）
- **Context 使用量**: `354.8K` → `450.7K`
- **自律修正回数**: `3` 回（新 boot 再適格化、SetupAPI ネイティブ化、`c5:00.0` vs NPU `c6:00.1` 識別）
- **C++ ビルドやり直し回数**: `0` 回

---

## 2. 本フェーズ（HIP-I3-B1-2E-B2）承認・設定メタデータ

- **使用モデル**: Gemini 4 Neon Medium
- **承認参照 (`review_ref`)**: `CHATGPT-HIP-I3-B1-2E-B1-20261205-CONDITIONAL-GO`
- **運用者承認 (`operator_ref`)**: `OPERATOR-HIP-I3-B1-2E-B2-20261205-ONE-SHOT-LOAD-ONLY`
- **実行 RunId**: `19a0a5b28bab254285d29d2879621e2a`
- **承認カプセル SHA-256**: `fe5b0fae088d0812196a871f588053d41c7244876b98dcece4e51fe2aa0742df`
- **原版候補カプセル SHA-256**: `74fc4790b4e33a03a66df35c69edffbfd671767b68ac5ee904cb12ed05a01d07`（未改変保持）
- **承認有効期限 (`expires_utc`)**: `1796437877`
- **SSH 設定差分**: `controller-explicit-ssh.diff`（SHA-256: `7e199423d7fe445e2610ee1857c3b0b180b22fa6c8165806e090ad33638f4ab3`、`AGENTS.md` 必須オプション `-o IdentitiesOnly=yes -o ForwardAgent=no -i <OPERATOR_SSH_KEY_PATH>` を `run_hip_i3_load.py` に明示）
- **試行回数**: `1` 回（自動リトライなし）

---

## 3. 本フェーズ（B1-2E-B2）サンドボックス外承認コマンド一覧（計 6 回予定）

| # | 時刻 (JST) | 操作内容 | 結果 |
|---|---|---|---|
| 1 | 2026-12-05 10:32:22 | `scp`：承認カプセル + `b12eb2_precheck.py` を EVO-X2 へ配置 | 成功 (`rc=0`) |
| 2 | 2026-12-05 10:32:40 | `ssh`：`b12eb2_precheck.py` 実行（P-MODE / ADLX 68ms / boot / イベント / メモリ確認） | 成功 (`rc=0`) |
| 3 | 2026-12-05 10:33:15 | `scp`：`b1-2e-b2-precheck.json` をローカル回収 | 成功 (`rc=0`) |
| 4 | 2026-12-05 10:36:15 – 10:47:44 | `run_hip_i3_load.py model-experiment` 1回実行（約 11m 29s） | 終了 (`ssh_code=1`, `remote-manifest.json` 受領完了) |
| 5 | 2026-12-05 10:48:52 – 10:49:09 | `run_hip_i3_load.py recover`（全33生ファイル SCP 回収 + 独立リプレイ実行） | 回収・リプレイ完了（`independent-result.json`: `FAIL / HOLD`） |
| 6 | 2026-12-05 10:56 頃 | `install -m 0640`：検証済みレビュー ZIP を `/srv/evox2-handover/` へ公開 | 公開工程で実施 |

---

## 4. 実行タイムライン（EVO-X2 側 `ticks_ms` / QPC 実測）

| フェーズ / イベント | `ticks_ms` | 経過（基準: `spawn`） | 備考 |
|---|---:|---:|---|
| 監督プロセス起動 (`supervisor_start_100ns`) | — | `-72.1 s` | `134409085643667711`（モデル 93.48 GB の SHA-256 検証等を含む、pre まで `61.175 s`） |
| `run_open` / `pre` 監査開始 | `5623125` | `-13.34 s` | `Get-HipI3PreAudit.ps1` (`code=0`, `CLEAR`) |
| 監視ワーカー群起動 (`ram/host/adlx/events`) | `5632156` | `-4.31 s` | 4監視同時起動・初期リース確立 |
| `child` (`evox2-model-load-diag.exe`) `spawn` | `5636468` | `0.000 s` | PID `8932` |
| `ready` / `start` | `5636765` | `+0.297 s` | ハンドシェイク完了 |
| `before_load` | `5636906` | `+0.438 s` | HIP/DXGI/RAM ベースライン採取 |
| `pre_arena` (`ROCm0`) | `5637125` | `+0.657 s` | GGUF 1,239 テンソル計画完了 |
| `post_arena` (`ROCm0` `92,951,820,544 B`) | `5639031` | `+2.563 s` | **アリーナ確保 `1.906 s`**、`pid` 監視起動 |
| `progress = 0`（テンソル読込開始） | `5639062` | `+2.594 s` | 非同期 GPU アップロード開始 |
| `progress = 1`（全 1,239 テンソル読込完了） | `5682421` | `+45.953 s` | **テンソル読込 `43.359 s`** |
| `model_freed` / `backend_free` / `driver_end` | `5682796` | `+46.328 s` | **`exit_code = 0`** |
| `child` プロセス終了確認 (`process_exit`) | `5682859` | `+46.391 s` | `code = 0`, `identity_confirmed = true` |
| `pid` / `ram` / `host` 監視終了 | `5683703` – `5694859` | `+47.2 s` – `+58.4 s` | 全監視 `code = 0`、VRAM/Commit 回復確認済み |
| **ADLX 行82 `future monitor capture` 発生** | `5794375` | **`+157.907 s`** | **子プロセス終了から 111.5 秒後**、`adlx_timestamp_ms=5794410`（+35 ms、許容 34 ms を 1 ms 超過） |
| `adlx` 監視終了（220s 完走） | `5852468` | `+216.000 s` | `code = 0` |
| `post` 監査完了 / `events` 終了 / `named_events` 閉鎖 | `5861531` – `5863500` | `+225.1 s` – `+227.0 s` | 全8プロセス `code = 0`、`post` 監査 `CLEAR` |
