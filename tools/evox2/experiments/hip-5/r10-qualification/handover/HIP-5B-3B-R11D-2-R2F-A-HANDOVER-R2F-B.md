# HIP-5B-3B-R11D-2-R2F-B 引き継ぎ文書

本書は、`R11D-2-R2F-A`（既知 WER 再掲の限定分類・オフライン検証 PASS）の成果を `R11D-2-R2F-B`（Codex Sol Medium による `small-2-valid` 正式適格化）へ引き継ぐための基準である。

## 1. 再利用できる既存 PASS 成果

- **後継 EXE**: `C:\llama-build\automation\d53r11c\runtime\evox2-pp-a0.exe`（`162,304 B`, SHA-256 `b7f6ccbc41768f389a1b63da0bc92e1da7a051c402d373a9e1448723c9196ff5`）のビルド・静的検査・R2E 実 GPU 演算（exit 0, wall `548 ms`, `main_to_summary_ms` `453.9353 ms`）。
- **R2E 保存済み実出力のオフライン検証**: 数値照合 `51,200 / 51,200` 点一致、内部 DLL census 56 モジュール・必須 16 DLL 承認済みパス一致（ただし正式 run 内のオンライン検証 `internal_census_verified` は R2F-B で再確認必須）。
- **R11A–R11D-2-R2E 累積機構**: 案 B 独立 GPU/P-MODE 観測、SSH 切断対策・外部 lease、FILETIME 型契約限定修正、R2F-A オフライン 91 件 PASS。

## 2. 再利用できる承認済み証跡とその有効条件

- **R3B 事前照合済み WER 台帳（`evidence/r3b/wer-preboot-match.tsv` / `KNOWN_WER_REPOSTS` 39 件）**:
  - 同一の固定レポート（`ReportId`, `StorePath`, `EventName`, `P1` 全一致かつ `utc_ms > prior_utc_ms`）の再掲に限り再利用可能。
  - **無効化・再確認条件**: 上記 4 項目不一致、新規 `ReportId`/`StorePath`、XML/message 不整合、または `System` チャネルの新規障害が発生した場合は直ちに `safety_hold`（STOP/HOLD）とする。
- **過去確認結果の再利用と再確認の境界**:
  - 後継 EXE（`b7f6ccbc...`）および固定 GPU probe（`e7fe46ed...`）のハッシュは同一パス・未変更である限り参照可能だが、実機起動前の pin 照合は維持する。
  - 画面・OS 状態（Windows Update 待機、P-MODE Performance、RAM 空き、競合プロセス不在）は **前回確認から時間が経過しているため R2F-B 開始時に再確認が必要**。

## 3. 今回の変更ファイル・適用手順・検証方法

- **変更ファイル（候補ソース）**:
  - `tools/evox2/experiments/hip-5/r10-qualification/candidate-source/r1/events.py`（差分: `diffs/r11d-2-r2f-a-events.patch`）
- **追加テストファイル**:
  - `tools/evox2/experiments/hip-5/r10-qualification/tests/r11/test_r2f_a_wer_repost.py`
- **適用手順**:
  1. `C:\llama-build\automation\d53r11d2r2e\candidate-source` を直接書き換えず、新規の専用 run-root（例: `d53r11d2r2f`）に `candidate-source` を展開し、`r1/events.py` を本レビュー ZIP 同梱版（または `diffs/r11d-2-r2f-a-events.patch` 適用版）へ更新する。
  2. SHA-256 をローカルと実機間で照合する。
- **検証方法**:
  - オフライン: `test_r2f_a_wer_repost` + R2A–R2E + terminal 回帰（計 91 PASS）。
  - 実機: `small-2-valid` 実行前に Windows 正式 `check` を実施し、その後 `small-2-valid` を 1 回実行する。

## 4. 実機で新たに確認すべき項目（boot / カーソル必須再確認）

- **OS boot RecordID / FILETIME の再確認**: 昨日終了時の記録（boot `73337`, System `73526`, Application `48331`）は過去値であり現在値として使用禁止。R2F-B 開始時に現在の boot RecordID・FILETIME・DXGI LUID・System/Application 最新カーソルを新規取得し、boot が変化していた場合は旧 binding・カーソル・承認を流用しない。
- **OS / Defender / RAM 空き・P-MODE 状態**: Windows Update 再起動待ちなし、P-MODE Performance、空き RAM 16 GiB 以上、競合プロセス・残留 lock 0 件を確認する。
- **R2E 残留 HOLD / lock の保全**: `C:\llama-build\automation\d53r11d2r2e\small-2-valid` および既存 lock は変更・削除しない。

## 5. 固定 EXE パスおよび SHA-256

- **後継 EXE**: `C:\llama-build\automation\d53r11c\runtime\evox2-pp-a0.exe`
- **SHA-256**: `b7f6ccbc41768f389a1b63da0bc92e1da7a051c402d373a9e1448723c9196ff5`

## 6. `small-2-valid` 正式適格化に残る条件

- 最新の boot / カーソルでの `check` PASS。
- `small-2-valid` 本番実行で以下をすべてオンライン成立させること:
  1. PP-A0 worker exit 0・数値照合 PASS。
  2. 回復中の既知 WER 再掲があっても `known_wer_repost` として監査記録しつつ `safety_hold == 0` を維持。
  3. 退出後 5,000 ms 以上の連続 3 点回復成立。
  4. `gpu-host` および `pmode` 双方の終了監査成立。
  5. オンライン `internal_census_verified == true` および必須 16 DLL パス一致。
  6. 正式 `terminal-confirmation` 成立および両 lock 解放。

## 7. 新規 STOP / HOLD 条件

- `new_wer`（未知の WER）、`unproven_wer`（識別子部分一致/不一致）、`indeterminate_wer`（XML/message 解析不能・台帳不整合・時刻矛盾）が 1 件でも観測された場合は即座に `safety_hold`（STOP/HOLD）。
- `System` チャネルの新規障害、カーソル不整合、独立安全条件（RAM/commit/GPU/presence/P-MODE/プロセス同一性/回復）違反は従来どおり STOP/HOLD。

## 8. `HIP-5C-1` 開始前に満たすべき条件

- `R11D-2-R2F-B` における `small-2-valid` の正式総合判定が **PASS** であること。
- R2F-B 成果物のレビューおよび運用者による `HIP-5C-1`（`balanced512-fixed` 初回 PP 性能計測）の開始承認を取得していること。
