# APPROVAL-AND-TIMING（承認回数・実時間・失敗・再試行記録）

## 1. 実行モデルおよび前工程（B1-2B）確定記録

- 使用モデル: **Gemini 4 Neon Medium**
- 前工程 B1-2B 確定値:
  - 手動承認回数: **11 回**
  - `BypassSandbox` 回数: **11 回**
  - 自動修正回数: **3 回**

## 2. 本工程（HIP-I3-B1-2C）実績

- オフライン回帰・接続・負例テスト（78 tests）: `32.058 秒`（77 PASS / 1 SKIP / 0 FAIL、サンドボックス内実行）
- EVO-X2 Phase 1（読み取り専用 HIP/DXGI/D3D12 適格化）: `0.259 秒`（`rc=0`, `RO_GPU_QUAL_PASS`）
- EVO-X2 Phase 2（64 MiB 限定 GPU 割当・5 秒保持・5 秒回復窓、試行 1 回）: `11.7 秒`（子実行 `5.3s` + 回復窓 `6.0s`、`rc=0`, `LIMITED_GPU_PROBE_PASS`, `pid_gpu_status="verified"`）

### 手動承認 (`BypassSandbox`) 内訳

| # | 時刻 (JST) | 操作内容 | 結果 | 区分 |
|---|---|---|---|---|
| 1 | 22:17:42 | `scp -r` による `b1-2c-stage` への初期転送（3 ファイル） | PASS (rc=0) | 初回 |
| 2 | 22:18:56 | `ssh -T` による `run_b12c_all.py` 初回実行 | HOLD (rc=1: Phase 1 で `hipGetDeviceProperties` 旧 ABI 検知 → Phase 2 自動未実行) | 初回（安全 HOLD） |
| 3 | 22:19:26 | `scp` による Phase 1 原証跡回収（原因特定用） | PASS (rc=0) | 原因確認 |
| 4 | 22:20:44 | `scp` による `EVOX2_STR(hipGetDeviceProperties)` (`R0600`) 修正版 2 ファイル転送 | PASS (rc=0) | 自動修正 1 回目 |
| 5 | 22:21:00 | `ssh -T` による `run_b12c_all.py` 再実行（Phase 1 PASS + Phase 2 64 MiB 初回 1 回実行 PASS） | PASS (rc=0, `B1_2C_ALL_PASS`) | リトライ 1 回目（Phase 2 は初回 1 回のみ） |
| 6 | 22:21:40 | `scp` による `b1-2c-out.zip` 最終回収 | PASS (rc=0) | 最終回収 |
| 7 | 22:25 予定 | `/srv/evox2-handover/` への ZIP 公開・`chmod 0640`・外部 SHA-256 検証 | 予定 | 公開 |

- 合計 `BypassSandbox` 実行回数: **7 回**（自動修正 **1 回**、限定 GPU 試験本体の自動再実行 **0 回**・試行 1 回のみ）
