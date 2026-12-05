# HIP-I3-B1-2D-B 実施報告書（B-5 監督下での 64 MiB 限定 GPU 実機検証）

- 作成日時: 2026-12-04 23:23 JST
- 実行モデル: Gemini 4 Neon Medium
- 入力正本: `HIP-I3-B1-2D-A-MEMORY-AND-SUPERVISOR-REVIEW-20261204.zip`（`117,565 B`、外部 SHA-256 `c520ff07bdcd12ffe16f3e2621e9882587b65630f0ff5feba3874dc7602cbb0a`、内部 `SHA256SUMS` 34/34 一致、`INPUT-SHA256SUMS` 6 ZIP 全件一致）
- ベース (`w68`): `ce6ce3646d7da98b028447b8f42697c78f26f897`（clean）、製品: `a650d641ee99198543697e1e3913c593059721f7`、C3-E commit: `9789d94975fea9dc849b97366a1d8f1004d13a95`
- 独立 replay 最終判定: **`LIVE_LIMITED_GPU_PASS`**（`profile: "limited-gpu-64mib"`, `model: "HOLD"`, `pid_gpu: "verified"`, `monitor_source: "live"`, 自動修正 **0 回**, リトライ **0 回**）

---

## 1. ローカル回帰・Controller 明示鍵差分

- **累積 88 テスト回帰**（`evidence/b1-2d-b-88-tests.log`）: **Ran 88 tests — 87 PASS / 1 SKIP / 0 FAIL**（Windows 専用 1 件のみ Linux で SKIP）。
- **Controller 明示鍵 SSH/SCP オプション差分**（`evidence/controller-explicit-ssh.diff`）: B-5 原版 `run_hip_i3_load.py` の `SSH_OPTIONS` に `-o IdentitiesOnly=yes -o ForwardAgent=no -i <OPERATOR_SSH_KEY_PATH>` を追加（既存 `c3-b5-controller` 実証済み差分と同一）。

---

## 2. 候補配置・31 pin 照合・PS 5.1 構文検査・実機原本訂正（`evidence/b1-2d-b-preflight.json`）

- **新規配置先**: `C:\llama-build\automation\hip-i3c3-b12da`、ログ root: `C:\llama-build\_logs\codex\hip-i3c3-b12da`（既存 `hip-i3c3-b3`・`w68`・`build-h3n`・`build-h3t`・B1-2 診断ビルド・製品は完全無改変）。
- **31 pin 全件照合**: **`31 / 31` 完全一致**、reparse point なし。
  - `C:\llama-build\automation\hip-i3c3-b3\standard\adapter-binding.json`: `464 B` / `bae3e6862047c48c74d70309e2fef247a1c532afca63648a7ad865e7d65e5ee8`（原本直接参照）
  - `C:\llama-build\automation\hip-i3c3-b3\standard\evox2-adlx-gpu-monitor.exe`: `485582503bd3d351c662a2219b39960ad17b432d122efe9a4d2dc8cdeadf3d78`（原本直接参照）
- **限定 probe 原本のサイズ・SHA 訂正確認**:
  - 実機原本 `C:\llama-build\_logs\codex\b1-2c-limited-probe\evox2-limited-gpu-probe.exe` の実測値は **`186,368 B`** / SHA-256 **`7bba9042027e3a814abfb8cf841a88591896beb3ab191fe7dc41532057944200`** であり、B1-2C `summary.json` および `WINDOWS-PINS.tsv` と完全一致した。B1-2C 本文の `194,048 B` は誤記として正式訂正する。
  - 同ディレクトリ内は `evox2-limited-gpu-probe.exe`, `amdhip64_7.dll`, `amd_comgr.dll`, `rocm_kpack.dll` の厳密 4 ファイルのみ（余分な DLL なし）。
- **Windows PowerShell 5.1 構文検査**: `hip-i3c3-b12da` 配下全 10 ファイル（`.ps1` / `.psm1`）を `[System.Management.Automation.Language.Parser]::ParseFile()` で検査し、**`10 / 10` 構文エラー 0 件（PASS）**。
- **非 CIM 事前保全確認**:
  - `boot_record_id = 71271`、`Kernel-General/12.StartTime = 134408486585000000`
  - `w68` (`ce6ce364...`, `clean: true`)、競合プロセス `0` 件、電源スキーム高パフォーマンス、空き物理 RAM `27,275,968,512 B` (25.40 GiB)、空き Commit `128,729,395,200 B` (119.89 GiB)
  - 事前イベント差分: System 8 件（すべて `[情報]`: Time-Service / Kernel-General 時刻同期のみ）、Application 0 件。

---

## 3. 64 MiB 限定 GPU 試験結果および独立 Replay

- **RunId**: `d4b6f03ff9e33c8207dbdc0957bb8ace`
- **承認 capsule**: `live-run/d4b6f03ff9e33c8207dbdc0957bb8ace/approval.json`（SHA-256 `6b4cef0b65ef3bb6ac05e3882bc7cd506c3d8659144f65ee501e59c853cc7445`、`scope: "limited-gpu-probe"`, `profile: "limited-gpu-64mib"`, `fault: "none"`, `runs: 1`）
- **実行・回収結果**:
  - `run_hip_i3_load.py limited-gpu-64mib`: `exit 0`（`transport-result.json`: `ssh_code: 0`）
  - `run_hip_i3_load.py recover`: `exit 0`（`recovery-result.json`: `scp_code: 0`、全 27 原ログ回収・manifest SHA 全件一致）
- **独立 replay 判定（`live-run/d4b6f03ff9e33c8207dbdc0957bb8ace/independent-result.json`）**:
  - `status`: **`LIVE_LIMITED_GPU_PASS`**
  - `model`: **`HOLD`**
  - `pid_gpu`: **`verified`**（B-5 Target PDH 厳密生パス・PID `12828`・creation FILETIME `134408674795797720` 一致、start から 4,500 ms 以内に 2 サンプル取得）
  - `samples`: `adlx: 34`, `events: 41`, `ram: 61`, `host: 10`, `pid: 2`
  - `heartbeat_consumed`: **`21`**
  - `recovery`: `ram` / `host` / `adlx` すべて `post_coverage: true`, `final_recovery: true`, `sustained_recovery: true`
  - `lifecycle.json`: 全監視・子プロセス（`pre`, `child`, `pid`, `ram`, `host`, `adlx`, `events`, `post`）の `handle_closed: true`, `identity_confirmed: true`, 終了コード `0`、named event 解放確認。

---

## 4. メモリ課金実測サマリ（B-5 全監視同時取得）

- **子プロセス内 (`raw/child.stdout.log`, PID `12828`)**:
  - `hipMemGetInfo.free`: `115,659,599,872` → `115,592,491,008` (**-67,108,864 B = -64.00 MiB**) → `hipFree` 後 `115,659,599,872`（完全回復）
  - `DXGI LOCAL CurrentUsage`: `0` → `225,382,400 B` (214.94 MiB)、`DXGI NON_LOCAL`: 全区間 `0 B`
  - `avail_phys`: `pre_alloc 27,005,337,600` → `post_alloc 26,981,904,384` (**-22.35 MiB**)、`avail_commit`: `128,345,899,008` → `128,084,221,952` (**-249.55 MiB**)
- **外部 ADLX (`raw/adlx.csv`, 34 サンプル)**:
  - `gpu_vram_mb`: 開始前 `368 MB` → 5 秒保持中 2 サンプル **`596 MB`（`+228 MB`）** → 終了後 **`368 MB` へ完全回復**（ADLX 時計契約・VRAM 回復 PASS）。
- **外部 B-5 Target PDH (`raw/resources.csv`, 2 サンプル)**:
  - PID `12828` (`evox2-limited-gpu-probe.exe`) の `Dedicated` / `Shared` 実測が start 後 4,500 ms 以内に成立し、`pid_gpu: "verified"` を達成。
- **課金方針の維持**: `gpu_physical_bound_bytes = UINT64_MAX`, `gpu_nonlocal_bound_bytes = UINT64_MAX`, `pinned_nonlocal_bound_bytes = UINT64_MAX`, `model exit 3 / HOLD` を維持。物理 RAM・NON_LOCAL・pinned の扱いは次工程で運用者決裁を得る。
