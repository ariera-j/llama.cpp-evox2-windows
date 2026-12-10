# HIP-5B-3B-R11D-2-R2F-A 完了報告（2026-12-10）

## 1. 正式判定

- **R11D-2-R2F-A 判定**: **PASS**（オフライン限定設計・実装・検証完了）
- **位置づけ**: オフライン限定実装・検証の PASS であり、Windows 実機適格化 PASS、R2E の正式 HOLD 解除、HIP-5C-1 開始許可を意味しない。R2E の正式総合判定は **HOLD** のまま不変。

## 2. 固定入力の照合結果

- **参照リポジトリ**: `https://github.com/ariera-j/llama.cpp-evox2-windows/`
- **GitHub `main` (`rules-main`)**:
  - Commit SHA: `317d2b25f92fd430e08bd7b8ddaf8c59ab97cd50`
  - Tree SHA: `0f40ab70e9494a5b6a8fe172ffbeba82e19061cd`
- **R12-SAVE レビュー ZIP**: `/srv/evox2-handover/HIP-5B-3-R12-SAVE-REVIEW-20261210.zip`
  - 外側 SHA-256: `ab9c9e1cd7a713a47614fc9326337fbb64209243997c0c9aef9ca2a9534661ee`（一致）
  - 内部 `SHA256SUMS`: `MANIFEST.json`, `REPORT.md`, `changed-files.txt`, `post-push-verify.json` 全 4/4 OK。
- **参照規則・既存記録**: `AGENTS.md`, `AGENT-RULES.md`, `EVOX2-ENVIRONMENT.md`, `RUNBOOK.md`, `KNOWN-ISSUES.md`, `BENCHMARK-RULES.md`, `tools/evox2/README.md`, `ROCMFP4-FAST-PLE16-HIP-5B-3-R11-R2E-CUMULATIVE-20261210.md`, `HIP-5B-3B-R10B-R3B-REPORT.md` を確認。

## 3. 39件の既知WER再掲の照合・分類結果

R2E 保存証跡 `after-small-events.stdout`（Application `48292`–`48331` 計 40 件）を R3B 原証跡 `evidence/r3b/wer-preboot-match.tsv`（Application `47400`–`47438` 計 39 件）および R2E `wer-historical-match.json` と照合した。

- `48292`: `Microsoft-Windows-Security-SPP` (EventID 16384) -> `allowed_info` (1 件)
- `48293`–`48331`: `Windows Error Reporting` (EventID 1001, Level 4) -> `known_wer_repost` (39 件、内訳: `LiveKernelEvent` 33 件、`BlueScreen` 5 件、`AppTermFailureEvent` 1 件)
  - うち R2E 実行中に停止契機となった `events-6295612.stdout`（`48293`–`48319`）の 27 件および終了後 `48320`–`48331` の 12 件すべてについて、`ReportId`、`StorePath`（`\\?\` 接頭辞正規化後）、`EventName`（事象種別）、`P1` の全項目が R3B 原証跡と 1 件ずつ一致（不一致 0 件）。
  - 全 39 件の `utc_ms`（2026-12-09T16:15:14Z 台）は R3B `prior_utc`（2026-12-07T12:40:49Z–50Z）より厳密に後であることを確認。

詳細対応表: `evidence/wer-39-classification.json`。

## 4. 限定分類処理の設計・実装概要

変更対象は `tools/evox2/experiments/hip-5/r10-qualification/candidate-source/r1/events.py` のみ（`supervisor.py`、`connect.py`、`Read-PpEventDelta.ps1`、後継 EXE は無変更）。

### 分類区分

1. `known_wer_repost` (`wer.status = "known_wer_repost"`):
   - `channel == "Application"`、`provider == "Windows Error Reporting"`、`id == 1001`、`level == 4`。
   - `xml` および `message` が非空・解析成功し、`<System>`（Provider, EventID, Level, EventRecordID, Channel, TimeCreated SystemTime vs `utc_ms`）がイベント属性と一致。
   - `<EventData>` の一意な `Name` 属性 `EventName`, `P1`, `StorePath`, `ReportId`（UUID 形式）が存在し、`StorePath` が許可された WER パス（`C:\ProgramData\Microsoft\Windows\WER\ReportQueue\` または `ReportArchive\`、`..` なし）であり、`message` 本文の `Event Name:`, `P1:`, `Report Id:`, `StorePath` と矛盾しない。
   - 固定 R3B 事前照合台帳 `KNOWN_WER_REPOSTS`（39 件、重複キーなし）において `report_id` と `store_path` が同一エントリに一致し、かつ `event_type` と `p1` が完全一致（空文字は `AppTermFailureEvent` のみ許可し、ワイルドカード扱いしない）。
   - `event["utc_ms"] > entry["prior_utc_ms"]` を満たす。
   - 原イベントは削除せず、`COUNTS`（`known_wer_repost`）に計上し、返却行 `wer` および `EventAudit.wer_audits` に `observed`, `prior_record`, `prior_utc`, `prior_source`, `matched_fields`, `reason` を監査証跡として保存する。`disturbed` は `False` のまま維持する。
2. `safety_hold` (`wer.status = "new_wer"`): `report_id`・`store_path` のいずれも過去台帳に一致しない新規 WER。
3. `safety_hold` (`wer.status = "unproven_wer"`): `ReportId` のみ一致・`StorePath` のみ一致・両者が別エントリに一致・`EventName` または `P1` 不一致など同一性を証明できない WER。
4. `safety_hold` (`wer.status = "indeterminate_wer"`): XML 欠損/破損、`<System>`/`message` 矛盾、必須識別項目欠損、不正 `StorePath`/`ReportId`、`level != 4`、`utc_ms <= prior_utc_ms`、過去台帳欠損/重複等により判定不能な WER。

### 拒否・禁止事項の遵守

EventID 1001 一律除外、事象種別一律無視、プロセス名除外、RecordID 固定範囲除外、件数一致のみでの同一性認定、欠測のワイルドカード扱い、解析失敗の PASS 倒し、System 障害や独立安全条件（RAM/presence/プロセス同一性/回復等）の緩和・隠蔽はすべて実装していない。

## 5. オフライン検証・故障注入・回帰テスト結果

- **新規 WER 再掲・故障注入テスト**（`tests/r11/test_r2f_a_wer_repost.py`）: **12 / 12 PASS**
  - 正常系 2 件（39 件全件照合＋分類監査、R2E `Connection`/`Gate` 反実仮想 replay）
  - 拒否系・故障注入 10 件（ReportId のみ一致、StorePath のみ一致、事象種別/P1 不一致、必須項目欠損、過去証跡なし新規 WER、台帳重複/欠損・XML/message 矛盾、時刻/level 不整合、新規 WER 混在、System 障害混在、XML 解析失敗・カーソル不整合、RAM/presence 独立安全条件違反）
- **R2A–R2E 回帰テスト**（`test_r2e_probe_replay`, `test_r2d_native_ram`, `test_r11d_2_r2a_plan_b`, `test_r11d_2_r2b_review`, `test_r11d_2_r2c_preparation`、R2E 展開済み無修正 `events-5476972.stdout` 使用）: **52 PASS / 2 SKIP**（`R2C_CONNECT`/`R2D_CONNECT` 未指定による旧版再現比較 2 件のみ skip、失敗・エラー 0）
- **終端契約・commit 間隔回帰テスト**（`test_terminal_publication`, `test_commit_interval`）: **27 / 27 PASS**
- 合計: **91 PASS, 0 FAIL, 0 ERROR, 2 SKIP**（ログ: `evidence/regressions-r2a-to-r2f-a.log`, `evidence/terminal-regression.log`）。

## 6. R2E 反実仮想 replay の結果

`evidence/r2e-counterfactual-replay.json` に記録。

1. **39 件の既知 WER 再掲の分類結果**: 実行中 `events-6295612.stdout` 27 件 + 終了後 `48320`–`48331` 12 件 = 39 件すべて `known_wer_repost`（`48292` は `allowed_info`）。
2. **既知再掲による HOLD 理由が解消されるか**: `safety_hold == 0` となり、`unqualified event` による HOLD 理由は解消される。
3. **残る未検証・HOLD 項目**: R2E 実機では `unqualified event` により worker 退出約 650 ms 後に停止したため、退出後 5,000 ms 回復 3 点（0 点）、P-MODE 終了監査（EOF 終了）、オンライン `internal_census_verified` および `terminal-confirmation` は未到達（別途オフラインで 51,200 点数値照合および 56 モジュール census は確認済み）。
4. **反実仮想 replay 総合判定**: `unqualified event` 起因の HOLD は解消するが、回復・終了監査未到達のため R2E 正式判定は **HOLD 不変**。
