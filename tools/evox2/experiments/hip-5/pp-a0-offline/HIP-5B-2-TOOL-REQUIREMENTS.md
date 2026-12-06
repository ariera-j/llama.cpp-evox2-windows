# HIP-5B-2 監督ツールの限定修正案

## 再利用と差分

対象は PP-A0 worker 1 本の起動前確認、監視、停止、回復とログ監査。共通ツールの昇格や BACKLOG 42 件の一括改修は別工程。以下は main `6e0c36e2d1f9b551c07e2005adf85cdb970702c0` の状態に対する限定案。 [BACKLOG 正本](https://github.com/ariera-j/llama.cpp-evox2-windows/blob/6e0c36e2d1f9b551c07e2005adf85cdb970702c0/docs/evox2/BENCHMARK-AND-MONITORING-BACKLOG-20261206.md)

| 項目 | 再利用する実装と残る差分 | 5B-2 の受入試験 |
|---|---|---|
| BL-MEM-01 | HIP-I3 の fresh sample と stop latch、既存 RAM 詳細の GetPerformanceInfo。main の標準監視と TG-A0 に PP worker の 4 GiB ライブ床はない。停止閾値・サンプル遅延・欠測期限を固定してから試験する | 推奨 pilot は RAM 250 ms、最初の有効な `Available < 4 GiB` で latch。閾値ちょうど、未満、欠測、停止中・終了境界、停止要求から handle 解放と回復までを非 GPU の故障注入で確認 |
| BL-MEM-03 | HIP-I3 の要求量＋余裕による事前算定と boot/GPU binding。PP-A0 の `plan.memory` を commit/adapter budget の入力にする。大口割当が始まる前に止める | host・commit・DXGI 各不足、割当見積もり超過、adapter mismatch、stale budget、32/64 bit truncation を拒否。runtime reserve と最大単発 arena を証跡に含める |
| BL-OPS-01/03 | HIP-I3 の owned handle、PID/Creation FILETIME、既存 named event の保全。TG の名前ベース探索は補助。PP worker 自身に named event はないので、監督の開始許可と停止は owned process と監視側の event で扱う | PID 再利用、PPID 不一致、アクセス不能、監視・named event の残留、短命 worker を注入。関係の確認できたプロセスだけ停止し、終了後の残留ゼロを証明 |
| BL-OPS-06/07 | TG の単発起動と HIP-I3 の lease/disconnect・回収。run-ID を通した監督 journal と新規ディレクトリ予約を先に実施。worker 内の非上書きと別に外部 stdout 等も排他作成する | 同じ ID、既存 HOLD、同時起動、切断前後の reconnect を検証。再接続は同じ run-ID で状態・ログの回収。完了済み記録を再実行や転用で上書きしない |
| BL-EVT-01/02/03 | R2 の `safety_hold / perf_disturbance / allowed_info` の考え方、Application の provider、ID、Level=4、EN/JA SPP の厳密条件、SecurityCenter 15 の `SECURITY_PRODUCT_STATE_ON` 完全一致 | SPP 16384 EN/JA/`re-start`、16394 成功、SC15 ON の陽性と、別 provider・Level・文言、SC15 OFF の否定。System/Application とも記録を保存 |
| BL-EVT-04 | R2 は同一窓の Defender 19 により無関係な汎用 44/43 を取り込める。 `44→43→19`、同一 package/版・相関 ID が取れる場合の一致、Defender 定義更新の明示証跡を要求。汎用 44 を一意に関係付けられない場合は HOLD | 混合 Defender/OS KB、競合同時更新、逆順、曖昧な ID、欠損メッセージの否定ケース。正しく相関した更新は性能外乱として保全 |
| BL-EVT-06 | TG/R2 の両端カーソル、HIP-I3 の live event reader を部品として利用。raw と要約を機械突合し、newest/oldest、順序、query error、gap を保持 | 両チャネルの cursor、raw delta 数、分類合計、抜け・重複、ログ roll/reset、欠測/読取拒否、該当ゼロを replay。未知や未確認のまま開始・続行しない |
| BL-PSB-02/03 | TG の `Start-Process -PassThru` 後すぐの .Handle 保持。PS5.1、UTF-8 単一 BOM、予約変数 `$input` を避ける。bounded JSON と生ファイルを使う | 短命プロセスの終了コード、BOM 0/2個拒否、JA payload、引用付き argv、JSON 切断とヘッダの検査 |
| BL-PSB-07 | TG-A0 通常 h3n の 11 DLL + 250 データを再利用。PP-A0 EXE と import-lib 来歴を新規 pin。候補 DLL・計器版のマニフェストを混ぜない | コピー元/先 SHA-256、調査する実際の image load path、検索順、ggml ABI、TheRock データ tree と driver/boot が一致。欠損・改変・path alias を拒否 |

[TG-A0 ランチャーと R2](https://github.com/ariera-j/llama.cpp-evox2-windows/tree/6e0c36e2d1f9b551c07e2005adf85cdb970702c0/tools/evox2/experiments/hip-4/launchers) · [HIP-I3 監督候補](https://github.com/ariera-j/llama.cpp-evox2-windows/tree/6e0c36e2d1f9b551c07e2005adf85cdb970702c0/tools/evox2/experiments/hip-i3/supervisor/hip-i3b1-2e-a/candidate-overlay)

## Worker と supervisor の境界

1. 監督は承認済み plan、同じ設定の argv、fixture 期待指紋、EXE/ABI/完全 runtime pin、起動・停止期限、process index と run ID を保存する。run ID の予約と監督ログの排他的作成を済ませ、worker 用サブディレクトリは未作成にしておく。実行の前から監督用単調時計と UTC のアンカーを保持する。
2. 同一 boot、単一 gfx1151、DXGI LUID/BDF と ADLX、P-MODE Performance、System/Application 両カーソルと開始前イベント、同時 benchmark 0 を確認する。監視サンプルの利用可能性と freshness を先に確認する。開始時に最低 16 GiB の空き RAM と commit 余裕を維持する。加えて plan の `device_required`、`host_required`、`arena` を使い、commit には明示した保守的 charge と余裕、DXGI の対象 segment と HIP free には device 要求と承認済み余裕を確保する。UMA の counters は重なり得るので観測値を加算せず、事前の charge 仮定と取得元を記録する。どの余裕も不足・欠測なら起動前 HOLD。
3. 固定 argv の worker を直接単発起動し、stdout の `PP-A0 start run_id=… process_index=… pid=… creation_filetime=… utc_ms=…` を process handle、PID、作成時刻と照合する。監督の親子関係も記録する。phase は `backend_setup → device_alloc → fixture_upload → measure → validate → backend_teardown → file_output → complete/numeric_fail`。phase は観測用であり、起動許可の同期点として待つ方式を前提にしない。上記開始前ゲートは worker を起動する前に完了させる。
4. 物理 RAM 4 GiB 床、commit/GPU 異常、新規重大イベント、監視の欠測・stale、timeout、通信断を検出したら stop latch。監督が owned handle と開始時刻を照合して停止し、要求時刻、検出遅延、停止・PID 解放確認、ログの状態を保全する。検出遅延の上限と猶予を故障注入で適格化する。CPU 参照や teardown も監視中に含める。非協調の worker や同期割当での終了は遅延し得るので事前予算を必須とする。
5. worker の exit code、`result.json` の数値状態、`pp_a0_io.py audit`、W/X 指紋、監視とイベントの判定は別の証跡として保存し全て照合する。OS のプロセス起動直前から owned handle の終了確認までの時間を監督結果の `process_wall_ms` として記録する。単調時計で測り、UTC 両端、process index、run ID を添える。R2 を経る性能外乱は計測値を保全し、清浄な比較から外す。
6. 終了後 30 秒窓に 3 連続の回復を確認する。空き物理 RAM と commit 余裕は各16 GiB 以上、対象 GPU Dedicated/Shared はそれぞれ開始前 +128 MiB 以内、対象と監視の残留はゼロ。監督が作った named event と両チャネルの最終監査、P-MODE、boot を確認。不足や取得不能は HOLD のまま次の run を止める。

### 実行前のゲート

非 GPU の短命 worker、メモリ値注入、監視停止、PID 再利用、イベント混合、ログ衝突、切断のテストを先行する。短い verify が通常の 2 秒監視より早く終わる場合は実測 coverage と freshness を確認する。必要な時系列が揃わない pilot は HOLD とし、監視間隔・観測窓は別途レビューする。監督と既存の stop/recovery 部品を PP-A0/現構成で接続した証跡が揃えば、別承認で小規模 1 op の pilot に進める。現工程の結果はソース調査とインターフェース定義。
