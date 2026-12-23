# M-01 `monitor_ended` 終了競合修正と非 GPU 検証記録（2026-12-23）

- **状態**: **`CLOSED`（修正採用・非 GPU 検証完了）**
- **基準 commit / tree**: `787f48a46a4e453f68ddf8f012113a43ea2cf56e` / `646b41ed58ae5f8456005877e2b0380847af5178`
- **入力レビューアーカイブ**:
  - `M-01-A-REVIEW-20261223.zip`（SHA-256 `1804ecf6e31b8815ab6eec45cd4cf67b8d0539ceafea03221db52a25d696f00a`）
  - `M-01-B-REVIEW-20261223.zip`（SHA-256 `98da22b83734e7932443bd499e9e62308da3673608ec11c931a27f6f8fef2581`）
- **検証結果集計**: [m01-verification-results-20261223.tsv](m01-verification-results-20261223.tsv)

> **重要**: 本工程は検証済みソース、テスト、関連文書の GitHub `main` 保存のみである。正式ランチャーおよび監視ツールの実機配置・有効化、固定ハッシュ一覧（`TOOL-PINS`）の更新、有人対話セッションでの正式 Run、実 ADLX/WDDM を含む GPU 計測、製品ビルドは **未実施**。

---

## 1. 背景と旧実装の問題

旧実装（基準 `Invoke-Attended.ps1` SHA-256 `f4082d7ed8c4ec563353a4fdf86fa42362309520dbe12a273e374315406a45e1`）では、リソース監視 `Monitor-LlamaProcess.ps1` の終了コード `0` に「同一の CLI を最後まで監視した」という肯定的証跡が存在せず、Job 所有ハンドルとは別経路の終了確認を行っていた。

| run | 経路 / 観測 | 元判定 |
|---|---|---|
| `e2c2-b05-off-001` | R1B。CLI 0、残留 0、RAM/GPU 回復許容内、System/App 差分 0。Resource 起点の `monitor_ended`。 | HOLD 保全 |
| `e2c2-b07-1114a-off-001` | R1D-R1（50 ms 再確認導入後）。CLI OS 終了時刻は記録された STOP 判断の約 **21.4 ms 前**。CLI 0、残留 0、RAM/GPU 回復許容内（別途 `edgeupdate` Application 53457）。 | HOLD 保全 |
| `e2c2-b07-1025a-off-001` | R1D-R1（50 ms 再確認導入後）。CLI OS 終了時刻は記録された STOP 判断の約 **18.3 ms 後**。CLI 0、残留 0、RAM/GPU 回復許容内。 | HOLD 保全 |

- .NET Framework `Process.HasExited` の挙動（終了コード優先読み取り）、監視側の PID 再検索、サンプリング間隔、OS 終了時刻と STOP 記録時刻の差は競合を説明できる候補である。
- **過去事例の各 run における通知順序・時刻差の根本原因は未確定** である。過去の HOLD 判定は再分類せずそのまま保全する。

---

## 2. 修正方式と変更対象

### 2.1 新終了ライフサイクル方式

- 監視側（`Monitor-LlamaProcess.ps1` 厳密モード・任意引数）は、ランチャーが渡した **PID、実行パス、Creation FILETIME** を保持ハンドルで照合し、同一ハンドルのシグナル後に子の終了コードと最後に確定した CSV 書き込み件数を固定 7 項目の `resources.csv.complete.json` に記録し、同一ディレクトリ内で rename して原子的に公開する。既定の Matrix/Measure 呼び出し、CSV 列、採取間隔、カウンター構成は維持する。
- ランチャー（`Invoke-Attended.ps1`）は、一度だけの 50 ms 猶予を廃止し、監視の非ブロッキング確認と保持している子 Job ハンドルの非ブロッキング再確認を照合する。監視終了通知を先に観測しても、正常な完了証跡と子終了を確認できれば回収へ進む。
- 既存の安全停止理由を最初に成立したもののまま保持する。
- 子稼働中の監視異常・証跡なし終了は即座に安全停止し `HOLD`（`monitor_ended`）、証跡不足・欠損は `HOLD`（`cli_exit_unverified` / `monitor_evidence_missing`）、有限回収期限超過は `HOLD`（`monitor_shutdown_timeout`）、子異常終了は `HOLD`（`cli_abnormal_exit`）とする。
- RAM Detail の `PostWindowComplete`・対象 PID・開始時刻、および ADLX stdout の RAM 対象 PID 自然終了行（`Target PID ... exited; stopping monitor.`）も照合する。

### 2.2 最終保存対象 4 ファイル

| パス | バイト数 | UTF-8 BOM | SHA-256 | M-01-A との一致 |
|---|---:|---|---|---|
| `tools/evox2/benchmark/Monitor-LlamaProcess.ps1` | 18,988 | あり | `f77292f7907e624b94ae72014ca5f05da50555c8854eacf8a600a38a634e7423` | 一致（承認済みバイト列） |
| `tools/evox2/experiments/hip-5/e2c2-save-20261220/launcher/Invoke-Attended.ps1` | 40,144 | あり | `b5ec15ada44c9f5602ee99eadc848409df4d6cc8c29d952a12b1a320e39ee13b` | 一致（承認済みバイト列） |
| `tools/evox2/experiments/hip-5/e2c2-save-20261220/launcher/tests/Test-M01MonitorLifecycle.ps1` | 13,996 | あり | `76b9d9479ee41e690ad9dcbc184811d3b03c46d060be293703779b34a65a3c37` | 一致 |
| `tools/evox2/experiments/hip-5/e2c2-save-20261220/launcher/tests/Test-M01WindowsResource.ps1` | 5,557 | あり | `c407be149bc5ac90a812b17867d116366d3ff3de16f10c0ab5046921ad79e3ef` | テスト側採取回数スコープ修正のみ（D2 初回 FAIL 対応） |

---

## 3. 検証結果

本保存工程では新規の実機回帰試験を実施せず、M-01-A / M-01-B の検証証跡を参照した。

### 3.1 M-01-A（ThinkPad / Linux PowerShell 7.4.22 オフライン回帰）

- **決定的回帰**: **54 件 PASS**（通知順序、監視異常、欠損・同一性不一致、期限、停止理由保持、回復、イベント、最終機械判定）。変更 4 スクリプトの UTF-8 BOM・AST・予約変数・候補ハッシュ・既存イベントリーダーハッシュ照合 PASS。
- **旧基準回帰**: 旧 R1D-R1 基準スクリプトの Windows ネイティブ以前を抽出した **28 件 PASS**。
- **その他 PASS**: Linux 適合版 `MonitorQuality` / `MatrixQuality`、既存 `MatrixComparison`、背景活動 5 件、M-19 23 件、StartupCheck Python 27 件、正式ランチャー `Plan`。
- **補助テストの環境・依存エラー（両版共通・M-01 実装経路外）**:
  - 未加工 `MatrixQuality`: assertions 成立後、Linux の隠し `.git` 一時領域削除で exit 1（テストコピーで `-Force` 削除指定時は両版 PASS）。
  - `OsStartup` ネイティブ検証: Linux での uptime 取得失敗（両版共通）。
  - 補助 `live-adapter` 41 件: 両版とも同じ 22 件の fixture/依存エラーで未成立。

### 3.2 M-01-B（EVO-X2 Windows PowerShell 5.1.26100.10248 x64 非 GPU 回帰）

- **実行環境**: 通常権限 SSH セッション 0（運用者明示許可）。現ブート FILETIME `134424987895000000`（System `79628`）、Radeon LUID `luid_0x00000000_0x0000d5c6`（PCI `197:0:0`）。GPU 実行なし。
- **D1〜D7 最終判定**: 全件 **PASS**（詳細は [m01-verification-results-20261223.tsv](m01-verification-results-20261223.tsv)）。
  - **D1（決定的模擬）**: 54 件 × 2 回 PASS。
  - **D2（実プロセス、合成 PerfMon）**: 初回 `D2-1` は Windows PS 5.1 のスクリプトスコープ評価によりモック `$script:counters` が別スコープを参照したため採取回数不一致で **FAIL**（実プロセス終了 0・完了 JSON・CSV 1 行自体は正常）。`Test-M01WindowsResource.ps1` を共有ハッシュテーブル `$counterState` へ最小修正後、`D2-2` で **PASS**（自然終了 0、221 byte 完了 JSON、CSV 1 行、Job 無残留）。
  - **D3（実プロセス異常終了、合成 PerfMon）**: **PASS**（自然終了 9 を 220 byte 完了 JSON に保存、Job 空）。
  - **D4（同一性不一致注入）**: **PASS**（FILETIME +1 を採取前に拒否、CSV・完了 JSON なし、所有 Job のみ停止、無残留）。
  - **D5（監視先行終了時の安全停止）**: **PASS**（子稼働中に監視 exit 3 および exit 0・証跡なしを観測。両方とも `monitor_ended`、子 exit 125、Job 無残留）。
  - **D6（回収タイムアウト・native watchdog）**: **PASS**（監視ダミー `timed_out=true`、join **5,031 ms** ≒ 約 5.03 秒、回収後不在。別ケースで **6 秒 native wall watchdog** が `wall_deadline_exceeded`、子 exit 125、Job 無残留）。
  - **D7（静的照合）**: **PASS**（配置 15 ファイル、既存固定ツール `TOOL-PINS` **132/132** 一致、`Plan -Case b05-off` で wall 900 秒・runs 未作成）。
- **環境・イベント・回復**:
  - 試験専用イベント差分は System `79854->79854`、Application `54461->54461` で **増分なし**（公式イベントカーソル未更新）。
  - 関連プロセス **無残留**。隔離領域 78 ファイル（778,284 byte）は回収・SHA-256 照合後に削除済み。
  - 最終空き RAM **24.950 GiB**（約 24.95 GiB、初回試験前比 −5.86 MiB）、commit 余裕 **119.135 GiB**（約 119.14 GiB、使用量 +7.60 MiB）。各試験で回復床・128 MiB 許容内。
  - M-19 スキーマ 2 事前点検の HOLD は別セッションの `cmd.exe` PID `19360`（子 `AMDRSServ.exe` PID `16896`・`conhost.exe` PID `19368`、運用者が AMD 常駐系と確認。PID `19360` のパス/FILETIME は権限不足で取得不能）による。
  - 正式 Run、GPU 計測、製品ビルド、Windows 設定変更は **未実施**。

### 3.3 証跡検証上限と既存ログ互換性

| 証跡 | 上限 | 保存ログ実績（17 組） |
|---|---:|---|
| `resources.csv` | 8 MiB | 最大 192,504 byte、最大 298 サンプル、最大 895 byte/行（wall 1,080 秒想定でも約 494 kB） |
| `resources.csv.complete.json` | 4,096 文字 | 固定 7 項目、最大見積り 275 文字（実測 220〜221 byte） |
| ADLX stdout | 64 KiB | 最大 678 byte |

- RAM Detail の `PostWindowComplete` と対象 PID・開始時刻は **17/17 組** 一致。
- ADLX stdout の自然終了行（`Target PID ... exited; stopping monitor.`）は stdout 保存済みの **15/15 組** 一致（未収録 2 組は未確認）。
- 過去成果物には `resources.csv.complete.json` が存在しないため、新条件による過去 HOLD の再分類には使用しない。

---

## 4. 未完了事項（後続の累積検証で追跡）

M-01〜M-03 完了後の累積検証で、正式配置・有効化および GPU 実測を行う方針とする。以下は本保存時点で **未完了** である。

1. 正式ランチャー・監視ツール（`Monitor-LlamaProcess.M01.ps1` 別名配置を含む）の実機配置と有効化。
2. 固定ハッシュ一覧（`TOOL-PINS`）と配置契約の更新・レビュー。
3. 有人対話セッションでの正式 Run。
4. 実 ADLX/WDDM を含む GPU 計測。
5. GPU 計測後の `EventAudit` と RAM・commit・GPU 回復確認。
6. 監視プロセスが生存したまま採取を停止する問題への heartbeat 対策（M-01 対象外）。
