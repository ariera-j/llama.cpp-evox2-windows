# 2. 独立replay結果・時系列集計・D4最終判定

## 2.1 固定ハーネスによる独立replay

```bash
PYTHONDONTWRITEBYTECODE=1 python3 review/hip-i3b2-1/windows_dummy_fault_harness.py replay \
  --raw review/hip-i3c2d4b/raw \
  --capsule review/hip-i3c2d4/capsules/1e10aae80eec46278a9e30f5a979251c.json \
  --manifest review/hip-i3c2d4b/remote-manifest.json \
  --result review/hip-i3c2d4b/independent-result.json \
  --approval-sha 2ae7b80b1098ab32e27acceef629e4879a644368ff2a4c19fd69585afb95d307
```

- **終了コード**: `0`
- **判定**: `status="DUMMY_FAULT_PASS"`, `scenario="disconnect-cooperative"`, `monitor_source="synthetic"`, `verified_scope="dummy_fault_supervision"`
- **D4-A成果物保全**: `review/hip-i3c2d4/SHA256SUMS`（`dec26db5...`）およびZIP（`5762a247...`）は未変更。

## 2.2 PID・creation FILETIMEおよび時系列集計（`GetTickCount64` ms）

- **Supervisor**: PID `3796`、creation FILETIME `134404397964295019`
- **Child**: PID `2712`、creation FILETIME `134404397966848476`（`spawn`, `driver_ready`, `exit` で全一致）

| 項目 | 値 |
|---|---|
| Supervisor開始 | `132628921` |
| Initial lease | `132628937`（`deadline=132633921`） |
| Child spawn | `132628937`（`wall_dl=132688937`, `ready_dl=132633937`） |
| Driver ready | `132629000` |
| Ready / First heartbeat / Start | `132629000` / `132629000` / `132629000` |
| Challenge / Lease更新回数 | `2` / `1`（初期leaseのみ） |
| Heartbeat回数 | `4`（`last_beat_ms=132629750`） |
| 最終lease期限 | `132633921` |
| Stop / Stop理由 | `132629937` / `upstream disconnected`（lease期限前にOpenSSH EOFで協調停止発動） |
| `stop_set` | `132629937` |
| Grace期限 | `132634937`（`exit_deadline_ms=132639937`） |
| `terminate` | なし（`null`） |
| Exit | `132629953`（`from_phase=stopping`） |
| Child実終了コード | `2` |
| Stop -> Exit 所要時間 | `16 ms` |
| `supervisor_error` / `operator_required` | なし（0件） |
| Supervisor実終了コード | **未取得**（SSH切断後の終了のため直接取得不可） |

## 2.3 最終運用判定

1. 固定 `replay` 判定：`DUMMY_FAULT_PASS`（`disconnect-cooperative`, `monitor_source=synthetic`, `verified_scope=dummy_fault_supervision`）。
2. 実機終了・資源回復を含む最終運用判定：**PASS**（D4-A `UNCONFIRMED` -> 回収・実機確認・独立 `replay` 完了、`POST_PROCS=0`、資源回復確認済み）。実モデルロードはHOLDを維持する。
