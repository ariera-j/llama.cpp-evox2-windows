# HIP-5B-3B-R11D-2-R2F-B 実機適格化報告

## 正式判定

**HOLD。** 実機の読み取り専用事前確認で boot の変化、固定台帳にない WER、System エラーを検出した。新規 run-root の作成と候補転送、Windows 正式 check、small-2-valid の起動はいずれも 0 回。R2E の正式判定は HOLD。後継 EXE、Windows 設定、既存 lock は保持した。

## 固定入力とオフライン作業

- GitHub main は commit `317d2b25f92fd430e08bd7b8ddaf8c59ab97cd50`、tree `0f40ab70e9494a5b6a8fe172ffbeba82e19061cd` と一致。規則、環境文書、RUNBOOK、KNOWN-ISSUES、BENCHMARK-RULES、tools/evox2 README、R11〜R2E 累積記録と R2F-A 引き継ぎを参照した。
- R12-SAVE と R2F-A の外側 SHA-256 が固定値と一致し、CRC エラー 0、内部 SHA256SUMS はそれぞれ 4/4、12/12 一致。R2E の保管 ZIP SHA-256 は累積記録と一致し、再利用した展開済み証跡は 191/191 一致。
- R2F-A を R2E のローカル候補コピーに適用。原版 `bd012dc0f8bac07ec5346bb2593f5b6acb7ddf9cbc50ae958c8677a773394e0a` で StorePath 接尾辞と矛盾する P1 重複の誤受理を再現した。
- 保存済みメッセージの見出し直後の単独行から StorePath を取得し、既存正規化後の完全一致を要求した。EventName、P1、ReportId、StorePath のメッセージ内重複を拒否した。XML の既存検証、39 件の固定台帳、他の安全条件を維持した。限定修正版 SHA-256 は `89644998389b4fad39dd1678d8630cb192ec86390ed547ad806b7fb1a57ac44d`。両差分の順次適用で納品ソースとバイト一致。候補 30 ファイル中 29 ファイルは R2E と一致。
- 今回の関連回帰は 15 PASS、0 FAIL、0 ERROR、0 SKIP。R2F-A の 12 ケースに加え、指摘 2 ケース、重複識別子の 1 ケースが PASS。R2E の 39 件はすべて既知再掲、実行中の 27 件の保存応答は Connection と Gate の replay で HOLD 0。R2F-A の既存 91 PASS／2 SKIP は別工程の記録。

## 実機事前確認とイベント差分

- OS 26300.10248。boot RecordID は `73337 → 73551`、boot FILETIME は `134413002185000000 → 134413751685000000`。旧 binding と旧承認を流用していない。新 boot の DXGI LUID、GPU 占有、P-MODE 現況は未適格化。保存 P-MODE は Performance で、採取時刻は旧 boot。これを現 boot の状態承認に使用していない。
- 空き RAM 26,216,656,896 B（24.42 GiB）、commit 10,341,203,968 B／limit 137,060,225,024 B。読み取り対象の再起動待ちなし、WinDefend サービス RUNNING、保護エンジンの詳細状態は未確認。対象競合と named event は各 0。MoUsoCoreWorker 1 件は既存手順の安定条件内。R2E の両 lock の残存を確認。R2F-B の lock は生成していない。
- 後継 EXE 162,304 B、固定 read-only probe 200,192 B。両ファイルの実機 SHA-256 は固定値と一致。
- 保存カーソル System 73526、Application 48331 から、終了時確認カーソル System 73759、Application 48512 まで連続。System 233 件、Application 181 件。最新の読み取り専用確認で両カーソルは同値だった。
- 読み取り専用の有界エクスポートを en-US 表示で取得して候補 EventAudit で分類した。System の 233 件は契約上 `safety_hold` で、うち Level 2 は 9 件。Application は `known_wer_repost` 117 件、`new_wer` 1 件、`indeterminate_wer` 1 件、その他の `safety_hold` 47 件、`allowed_info` 15 件。合計 `safety_hold` 282 件、`perf_disturbance` 0 件。
- Application 48477 と 48479 は同じ Edge Update の ReportId。48477 は台帳外の `new_wer`、48479 は StorePath が無効な `indeterminate_wer`。System には DCOM 10010、Service Control Manager 7034／7000／7023、BitLocker Driver 24641、Windows Firewall 2042 の Level 2 エラーがある。窓内の分類と元データを保存した。エラーの発生原因や GPU 障害との因果関係は判定していない。

## 実機の終端条件

Windows 正式 check と small-2-valid は未実行。今回の worker 出力、数値照合、DLL census、回復時間・連続 3 点、GPU-host／P-MODE 終了監査、オンライン `internal_census_verified`、terminal-confirmation、今回の lock 解放はいずれも未到達。R2E 保存済みの 51,200 点一致、56 モジュール・必須 16 DLL パス一致は過去のオフライン証跡として扱う。

新規 GPU 起動承認の取得は 0 回。旧 boot の状態承認は再利用していない。EXE の再ビルド・再配置、Windows 側ソース更新、GitHub push、HIP-5C-1 は 0 回。
