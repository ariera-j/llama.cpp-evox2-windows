# B12651 ROCmFP4 HIP-I3-C3 累積検証記録（2026-12-04）

本記録は、EVO-X2（Ryzen AI Max+ 395 / Radeon 8060S / UMA 96 GiB / Windows 11 Build 26300.10075）において実施した **HIP-I3-C3（ライブ監視接続・GPU/時計適格化・再開監査・通常系・監視途絶時安全停止）** の累積検証結果をまとめたものである。

- 固定実験基準: `main = 93bab31cbd31f6338a5c9cbf1b90cad11776b557` / `HIP-2 = 04962bb45a0a933245404ae76311e7e4ee11e67d` / `HIP-2/3 cumulative = ce6ce3646d7da98b028447b8f42697c78f26f897` / `Production = a650d641ee99198543697e1e3913c593059721f7`
- 採用コード配置: `tools/evox2/experiments/hip-i3/supervisor/hip-i3c3-b5/` および `tools/evox2/experiments/hip-i3/audit/r4-r4/`（製品版・常用ベンチ監視へは未統合、実機固有 `adapter-binding.json` は公開リポジトリ非収録）

## 1. C3-A〜C3-D の検証経過と判定一覧

| 工程 | 対象・目的 | 判定 | 主要成果物 SHA-256 / RunId |
|---|---|---|---|
| C3-C1R | `synthetic-periodic` Windows 実機検証 | **PASS** | `HIP-I3-C3-C1R-VALIDATION-20261202.zip` (`722b5621...`) |
| C3-C2A-2B-1R/2 | WDDM アドレス probe・HIP/ADLX 時計適格化 | **PASS** | `2B-1R` (`65b919f8...`), `2B-2` (`865cdfa1...`) |
| 旧 C3-C2B | B-3 live-host-only 初回試験（異常終了） | **FAIL** | `RunId: 2fae548acadb429eb21eb859d91c3624`（`post: NOT_OBSERVED`, `recovery: UNPROVEN` を保全維持） |
| C3-B-4-R1 | `Monitor-LlamaProcess.ps1` HostOnly 修正 | **採用** | `19197` B / `1a1fc4e4782677529d6f8c7ad68b20b1945de5d5e57db7a6a4fb454968490692` |
| C3-B-4-R4-R4 | 通常 shutdown 境界・時刻補正対応再開監査 | **採用** | `HIP-I3-C3B-4-R4-R4-REVIEW-20261204.zip` (`3f5f2c9d...`), Windows `release-pins.tsv` (`c47d8599...`) |
| C3-C2B-R4A-5 | 現 boot 再開監査 + GPU 13 証跡採取 | **CLEAR / ADLX HOLD** | `RunId: 60e45ceeea5e401e8309b776c77d4bb1`（`FULL_SHUTDOWN_START`, `DIRECT_LIFETIMES_ENDED`, `poststage_process_gate: CLEAR`; Row 1 `hi - received = 67 ms > 66 ms` で時計契約不整合を検出） |
| C3-B-5 | ADLX tick ドメイン future 上限 `2 * CLOCK_MARGIN = 68 ms` 限定修正 | **採用** | `hip_i3_live_adapter.py` (`14574` B / `c9b3b996017e618182f57f421a069336fd4d15613a3a324a5fbdb825c49963a2`), R4A-5 原証跡 replay PASS |
| C3-C2B-R4B-1/2 | SDK 正本 D3DKMT 実ロード DLL 証明・13-role `gpu-review.json` 確定・3 ファイル配置・PS 5.1 単独疎通・`live-host-only` 正常系 | **`LIVE_HOST_ONLY_PASS`** | `RunId: f80b103d98ab49c68349ce24253cc01e`（capsule `997c18cf...`）、R4-R4 `current_environment = PASS` |
| C3-D | RAM 監視途絶 (`ram-update-stall`) 安全停止・回復検証 | **`LIVE_HOST_STOP_PASS`** | `RunId: 7a1a41254a394aa68899ff35cb03f2cc`（capsule `4aceaa71...`） |

## 2. ADLX tick 時計契約（B-5）と GPU/DLL 適格化

- **B-5 限定修正**: `CLOCK_MARGIN = 34`・`ANCHOR_MAX_SPAN = 32` および RAM/PDH/event/lease/heartbeat/model gate は不変のまま、アンカー幅を用いない ADLX tick ドメイン（対称区間 `±34 ms`）のみ `future_limit = 2 * CLOCK_MARGIN = 68 ms` に整合させた。無加工 R4A-5 原証跡（11 サンプル・332 アンカー・20010 ms）および旧 2B-2 原証跡の独立 replay PASS を確認。
- **GPU identity・DLL 適格化（現 boot `134408486585000000`, record `71271`）**:
  - DXGI / SetupAPI / HIP (`0000:c5:00.0`) / WDDM (`bus=197, dev=0, fn=0`, `physical_adapter_count=1`) / ADLX `PNPString` が完全一致。
  - Windows SDK `10.0.26100.0` `d3dkmthk.h` 正本（`KMTQAITYPE_ADAPTERADDRESS = 6`, `KMTQAITYPE_PHYSICALADAPTERCOUNT = 30`）に基づく実呼出と `GetModuleHandleExW(FROM_ADDRESS)` / `TH32CS_SNAPMODULE` により、D3DKMT 実行 DLL（`win32u.dll`, `gdi32.dll`, `gdi32full.dll`）、ADLX 実ロード DLL（`amdadlx64.dll` 1.5.0.124, `atiadlxx.dll`）、HIP DLL（`amdhip64_7.dll` 10.0.3581.0）の 6 ファイル pin を確認。

## 3. 再開監査（R4-R4）・異常電源断復旧・性能健全性方針

- **通常シャットダウン後の再開**: R4-R4 固定監査により `Kernel-General/12`・`13`・`Kernel-Boot/27 (BootType=0)`・`Kernel-General/1` 時刻変更履歴の整合を検証し、`FULL_SHUTDOWN_START` と旧 run の `DIRECT_LIFETIMES_ENDED` を確定する。旧 run のプロセス寿命終了とリソース回復（`UNPROVEN`）は明確に区別する。
- **異常電源断時の復旧と性能健全性**: 異常再起動・電源断発生時は自動再開せず運用者による物理復旧・イベント確認を行い、`P-MODE = Performance (MethodId=2)`、RAM/commit 余裕、負荷中 VRAM クロック・PP/TG 健全性を確認する（詳細は `tools/evox2/experiments/hip-i3/audit/r4-r4/RECOVERY-AND-PERFORMANCE.md`）。

## 4. 実監視試験結果（R4B-2 正常系・C3-D 安全停止）

- **R4B-2 `live-host-only` 正常系（`RunId: f80b103d98ab49c68349ce24253cc01e`）**:
  - 独立 replay (`audit_hip_i3_c3.py`, `exit 0`): **`LIVE_HOST_ONLY_PASS`**（`model = HOLD`, `pid_gpu = not_applicable`）
  - fixture `30328 ms`（子 `exit 0`）、監督全体 `97422 ms`、lease `35/35`、heartbeat `120` 消費、サンプル `ram=157 / host=23 / adlx=34 / events=41`、RAM/host/ADLX 回復全成立、named event 解放・残留 0。
- **C3-D `ram-update-stall` 安全停止（`RunId: 7a1a41254a394aa68899ff35cb03f2cc`）**:
  - 独立 replay (`audit_hip_i3_c3.py`, `exit 0`): **`LIVE_HOST_STOP_PASS`**（`model = HOLD`, `pid_gpu = not_applicable`）
  - 時系列（単調時計 `ticks_ms`）: `fixture_start = 8181578` → `fault_injected = 8183078` → `stop_issued = 8183984`（`monitor missing or stale: pid_ram,ram`）→ `child_exit = 8184000`（期待 `exit 2`）。
  - `fault → stop = 906 ms`、`stop → exit = 16 ms`、lease `7/7`、heartbeat `10` 消費、サンプル `ram=50 / host=9 / adlx=34 / events=41`、回復窓 `73468 ms` で RAM/host/ADLX 回復全成立、named event 解放・強制終了 0・残留 0。
  - **RAM サンプル時刻の補足**: `monitor-evidence.jsonl` 上の最終 Running サンプルは `received_ms = 8183828` だが、forwarding-stall 注入により監督側（`supervisor.jsonl` seq 71）が最後に受理した RAM サンプルは `8183062`（capture `8182980..8183053`）であり、capture 下限から停止まで `1004 ms`（`ram_gap_ms = 1000 ms` 超過後の監督ループで停止）である。監視プロセス自体は継続稼働しており注入意図に合致する。

## 5. 未確認事項と残課題

1. **`live-strict` / PID GPU 監視（未確認）**: 非 GPU 待機 fixture では `PerfMonPidGpuStatus = Unavailable` のため未検証。後続の限定 GPU 診断プロセスで PID 別 Dedicated/Shared カウンタ成立を確認する。
2. **B1-1 診断バイナリ・FAST/FP3 配置証明・物理メモリ課金上限**: 累積 SHA `ce6ce364...` + `hip-i3b1.patch` の診断ビルド、小規模限定 GPU 試験、および `gpu_physical_bound_bytes` / `gpu_nonlocal_bound_bytes`（現状 `UINT64_MAX`）の上限根拠確定を経てから、`model exit 3 / HOLD` の解除と ROCmFP4 FAST PLE16 実モデルロードへ進む。
