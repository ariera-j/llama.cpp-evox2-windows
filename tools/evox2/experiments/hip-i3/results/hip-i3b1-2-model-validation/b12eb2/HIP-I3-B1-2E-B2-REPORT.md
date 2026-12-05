# HIP-I3-B1-2E-B2 実モデルロード・配置証明レポート

- **実施日**: 2026-12-05 (JST)
- **担当エージェント**: Gemini 4 Neon Medium (Antigravity)
- **ローカル参照リポジトリ (`rules-main`) HEAD**: `9789d94975fea9dc849b97366a1d8f1004d13a95`
- **実行 RunId**: `19a0a5b28bab254285d29d2879621e2a`
- **対象モデル**: `C:\llama\models\agentionai\Qwen3.8-Flash-Next-ROCmFP4-FAST-v2-ple16.gguf`
  - Size: `93,484,237,760 B` (`87.064 GiB`)
  - SHA-256: `552a7a162f6a620c3aa0850d070086bc2b95094e0a4e8b860694c7f212cb59d8`（`raw/model-pin.json` 実測一致）
- **契約**: `evox2-uma96-load-only-v1` / `profile: model-experiment` / `scope: model-load-experiment` / `load_mode: none`
- **承認カプセル**: `approved-19a0a5b28bab254285d29d2879621e2a.json`（SHA-256: `fe5b0fae088d0812196a871f588053d41c7244876b98dcece4e51fe2aa0742df`、原版 `MODEL-CAPSULE-CANDIDATE.json` SHA-256 `74fc4790b4e33a03a66df35c69edffbfd671767b68ac5ee904cb12ed05a01d07` は未改変で保存）

---

## 1. 総合判定（公式リプレイ結果と観測事実の分離）

### 1.1 公式独立リプレイ判定（`independent-result.json`）

```json
{
  "status": "FAIL",
  "profile": "model-experiment",
  "model": "HOLD",
  "pid_gpu": "unverified",
  "process_audit": {"pre": {"state": "CLEAR"}, "post": {"state": "CLEAR"}},
  "reason": "supervisor reported incomplete"
}
```

- **公式判定は `FAIL / model: HOLD`**（`ssh_code = 1`、`lifecycle.json` で `candidate_complete: false`、`audit_hip_i3_c3.py:565` が `"supervisor reported incomplete"` で中断）。
- 規則に従い、**自動リトライは実施していない**（1回のみ実行）。固定監督コード・診断ドライバ・pin・メモリ契約・安全上限は一切未改変。

### 1.2 失敗の直接原因（実測ログにより特定）

- **モデルロード本体およびプロセス終了は完全に正常完了**していた（`evox2-model-load-diag.exe` は `exit_code = 0`、`pre/child/pid/ram/host/adlx/post/events` 全8プロセスが `code = 0` / `handle_closed = true` / `identity_confirmed = true`、`forced = []`、`pending = []`、`unconfirmed = false`）。
- 失敗原因は **子プロセス終了（`ticks_ms = 5682859`）から 111.5 秒後の postflight 待機中（`ticks_ms = 5794375`）** に発生した **ADLX サンプル #82 の 1 ms 超過クロックスキュー** 1件のみ：
  - `monitor-evidence.jsonl` 行438（`source: "adlx"`, `index: 82`, `received_ms: 5794375`）において `adlx_timestamp_ms = 5794410` が `received_ms` を **+35 ms** 上回り、68 ms 許容幅の片側（34 ms）を **1 ms 超過**（`5794410 - 34 = 5794376 > 5794375`）して `missing: "future monitor capture"` となった。
  - `clock.jsonl` アンカー2514（`lo = 5794375`, `qpc = 57944104029` = `5794410.40 ms`）の通り、`evox2-adlx-gpu-monitor.exe` の QPC 由来 `adlx_timestamp_ms` に対し `GetTickCount64()` が約 35 ms 遅れる tick 量子化差により発生したもの（全111行中 1行のみ、他110行および active ロード中の全501件中500件は `missing: null`）。
  - この 1行により `hip_i3_supervisor.py:783` が postflight 中に `self.failed = True` を設定し、`lifecycle.json` の `candidate_complete` が `false` となったため、`audit_hip_i3_c3.py` が `audit_model_driver`・`audit_live` 実行前に中断した（`pid_gpu: "unverified"` もこの早期中断による未評価であり、PID GPU カウンタ自体は `resources.csv` に全22行 `Complete` で取得済み）。

---

## 2. 実行前確認（EVO-X2 Pre-check）結果

`b1-2e-b2-precheck.json`（SHA-256: `80d420756c748e43d233fa8c26d2d7229554e5f203f3c4d001e7047acf889c9d`）により全条件 GO を確認してから1回実行した。

| 確認項目 | 観測値 | 判定 |
|---|---|---|
| GMKtec P-MODE | `ProbeSucceeded: true`, `Mode: "Performance"`, `MethodId: 2`, `RawValue: 1` (`IP3-WMI-method2`) | GO |
| B-5 厳格 ADLX clock 確認 | `rc = 0`, `rows = 5`, `clock_ok = true`, `max_skew_ms = 18 ms`（68 ms 契約内） | GO |
| 現 boot 一致 | `boot_record_id = 71535`, `boot_start_filetime = 134409030025000000`（不変） | GO |
| 競合プロセス | `conflicts = 0` | GO |
| 承認ファイル検証 | `approval_ok = true`（`195 pins` 整合） | GO |
| 空き物理 RAM / Commit | Available `27,718,795,264 B` (`25.82 GiB`), Commit `8,086,102,016 / 137,060,225,024 B`（空き `120.12 GiB`） | GO |
| 現 boot System / WER イベント | GPU / Display / WHEA / BugCheck / 電源異常 0件（WER 1001 内の BlueScreen 15件は全て `081526`–`112126` の過去ダンプ再キュー、LiveKernelEvent も `20260522`–`20261121` の過去分） | GO |

---

## 3. 実モデルロード・配置証明の観測事実（`raw/driver.jsonl`）

公式リプレイは上記の通り `supervisor reported incomplete` で早期中断したため公式判定は `FAIL / HOLD` であるが、回収済み `raw/driver.jsonl`（3,575,272 B、6,230行）および参考診断としての `audit_model_driver()` 読み取り専用実行により、モデルロードと GPU 配置の実測事実を確認した。

- **ドライバ実行結果**: `evox2-model-load-diag.exe`（PID `8932`）は `exit_code = 0` で正常終了。
- **オフロード状況（`child.stderr.log`）**:
  - `load_tensors: offloaded 49/49 layers to GPU`
  - `load_tensors: CPU model buffer size = 497.31 MiB`
  - `load_tensors: ROCm0 model buffer size = 88645.76 MiB`
  - `load_all_data: using async uploads for device ROCm0, buffer type ROCm0, backend ROCm0`
- **テンソル単位の配置証明（`raw/driver.jsonl` + 参考診断 `audit_model_driver` = `PLACEMENT_PASS`, `errors: []`）**:
  - 総テンソル数: `gguf_count = 1,239`, `planned_tensor = 1,239`（**1,239/1,239 `match: true`**）, `tensor = 1,239`
  - **ROCm0 配置**: **1,238 テンソル**
    - `payload_bytes = 92,951,740,260 B`
    - `unique_buffer_bytes = 92,951,820,544 B`（`86.568 GiB`、事前固定アリーナと完全一致）
    - 全 1,238 テンソルで `hip.device_memory = true`, `hip.managed = false`, `hip.physical_device = 0`, `hip.type = 2` (`hipMemoryTypeDevice`), `hip.status = 0`, `host = false`, `cpu_default = false`, `cpu_mapped = false`, `data_present = true`, `base_present = true`
    - 対象量子化一致: `q4_0_rocmfp4_fast: 50`, `q3_0_rocmfpx: 16`（`ple_ngram_embd.0..15.weight` 全16テーブルが `ROCm0` 上に配置）
  - **CPU 配置**: **1 テンソル**（`token_embd.weight`, `q6_K`, `521,472,000 B` = `497.31 MiB`, `cpu_mapped = false`, `data_present = true` — `fast-reference.json` 計画と完全一致）
  - **CPU_Mapped（mmap フォールバック）**: **0 件**（`[]`）
  - **解放**: `model_freed` (`ticks_ms = 5682796`) → `backend_free` (`ticks_ms = 5682796`) → `driver_end` (`exit_code = 0`, `ticks_ms = 5682796`)

---

## 4. 計測値サマリ（Section 7 必須項目）

未取得項目は 0 で補完せずそのまま明記する。

| 指標 | 実測値 | 出典・備考 |
|---|---|---|
| **モデル SHA-256 検証時間（監督起動〜pre開始）** | `61.175 s`（`supervisor_start_100ns` → `pre_start_100ns`、93.48 GB の SHA-256 計算 + pin 検証を含む） | `driver-config.json` / `lifecycle.json`（単独の SHA-256 のみのタイマは独立記録なし） |
| **アリーナ確保時間（`ROCm0` `92,951,820,544 B`）** | `1,906 ms`（`1.906 s`：`pre_arena` `ticks_ms=5637125` → `post_arena` `ticks_ms=5639031`） | `driver.jsonl` seq 2497 → 2498 |
| **テンソル読込時間（全 1,239 テンソル）** | `43,359 ms`（`43.359 s`：`progress=0` `ticks_ms=5639062` → `progress=1` `ticks_ms=5682421`） | `driver.jsonl` seq 2508 → 4986（実効転送 ~2.16 GB/s、DiskRead ピーク `3,159.7 MiB/s`） |
| **総ロード時間（ドライバ spawn〜driver_end）** | `46,328 ms`（`46.328 s`：`spawn` `5636468` → `driver_end` `5682796`；`before_load` `5636906` → `after_load_before_visit` `5682437` は `45,531 ms`） | `supervisor.jsonl` / `driver.jsonl` |
| **最大 VRAM（ADLX）** | `89,422 MB`（ベースライン `365 MB`、最大温度 `33.0 °C`、最大 GPU 電力 `48.0 W`） | `adlx.csv` 行5–25 |
| **最大 VRAM（HIP `hip_total - hip_free`）** | `93,279,883,264 B`（`86.874 GiB` / `hip_total = 115,822,067,712 B` = `107.868 GiB`） | `driver.jsonl` seq 4983（`hip_free` 最小 `22,542,184,448 B` = `20.994 GiB`） |
| **最小 Available 物理 RAM（driver / RAM監視）** | driver: `25,589,776,384 B`（`23.832 GiB`） / `ram-detail.csv`: `25,164,787,712 B`（`23.437 GiB`） | `driver.jsonl` seq 4986 / `ram-detail.csv` 行196（開始時 `25.627 GiB`、上限余裕大） |
| **最小 Available Commit（driver / RAM監視）** | driver: `33,764,388,864 B`（`31.446 GiB`） / `ram-detail.csv`: `33,342,504,960 B`（`31.053 GiB`、Commit 最大 `103,717,720,064 B` = `96.595 GiB` / 上限 `127.647 GiB`） | `driver.jsonl` seq 2742 / `ram-detail.csv` 行196（`CommitPercent` 最大 `75.67%`） |
| **HIP / DXGI budget 差分** | `local_usage`: `0.147 GiB` → 最大 `86.807 GiB`（`+86.660 GiB`）、`local_budget`: `110.902 GiB` → 最小 `110.752 GiB`（`-0.150 GiB`）、`nonlocal_usage`: 終始 `0 B`、`nonlocal_budget`: 終始 `0 B` | `driver.jsonl`（全 2,497 サンプルで `allow: true`、全チェック `true`） |
| **WDDM PID Dedicated / Shared（`resources.csv`）** | `TargetGPUDedicated_GiB`: 最大 `86.97 GiB` / `TargetGPUShared_GiB`: 最大 `0.072 GiB` / `TargetGPULocal_GiB`: 最大 `87.042 GiB` / `TargetGPUNonLocal_GiB`: 終始 `0 GiB`（`PerfMonPidGpuStatus = Complete` 22/22行） | `resources.csv`（注: 公式 `independent-result.json` の `pid_gpu` は早期中断のため `"unverified"`） |
| **解放後回復時間（`model_freed` 後）** | Commit: `ram-detail.csv` 行198（解放直後 ≤0.25s）で `9.14 GB`、行202（~1.0s）で `8.49 GB`（開始 `8.40 GB` 比 +94 MB へ回復） / ADLX VRAM: 次サンプル行27（`5684407`、解放後 `1.61 s` 以内）で `365 MB`（ベースライン完全復帰） | `ram-detail.csv` / `adlx.csv` / `driver.jsonl` seq 6229 |
| **実行中 OS / GPU 重大イベント** | **0 件**（`events.jsonl` 115行中 `major = 0`、System/App 新規エラーなし、`pre/post` プロセス監査ともに `CLEAR`） | `events.jsonl` / `pre.stdout.log` / `post.stdout.log` |

---

## 5. 残課題と次工程への判断材料

1. **実モデルロードと 96 GiB UMA 環境での物理的成立性**:
   - `Qwen3.8-Flash-Next-ROCmFP4-FAST-v2-ple16.gguf`（93.48 GB）は EVO-X2 上で **約 46.3 秒** で全 1,238/1,238 GPU テンソルを `ROCm0` 固定アリーナ（`92,951,820,544 B`、`hipMemoryTypeDevice`、`managed=false`）にロードし、物理 RAM 最小空き `23.44 GiB`・Commit 最小空き `31.05 GiB`・温度最大 `33 °C`・電力最大 `48 W`・重大イベント 0 件で完全に解放・終了できることが実測された。
2. **公式リプレイ PASS 化（必要な場合）の唯一のブロッカー**:
   - ADLX postflight サンプル #82 の **+35 ms（34 ms 許容を 1 ms 超過）**。
   - 解決案は (a) ADLX 監視終了後の postflight で不要な 220 秒完走を待たず `POST_MS` 達成時点で完了扱いとするか、(b) `evox2-adlx-gpu-monitor.exe` の QPC タイムスタンプと `GetTickCount64()` の量子化差（実測 34–35 ms）を clock anchor の QPC 基準で評価する、のいずれか（いずれも現行固定コード外の変更となるため、独立レビューと運用者承認を待つ）。
3. **次工程（短時間推論・速度計測）**:
   - 詳細は同梱の `PERFORMANCE-HANDOFF.md` を参照。
