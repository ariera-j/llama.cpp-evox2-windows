# HIP-5C-2B-R1 定常ベースライン計測

**正式判定 HOLD。現bootのB3-2は3起動でPASS、Windows正式checkは1回PASS。正式PP-A0は1プロセス起動し、system commit増加上限に達してHOLD。正式PASS 0、採用steady 0/60。** 第2・第3プロセスは起動なし。前回HIP-5C-2BのHOLDとZIPを保全した。

## 固定入力と現boot

GitHub main `b22116588463ac76ea1238bfc5cfa5ba7a162802`、tree `819ddb538288fdcd4434410402f49893efe3889a`、実機 `origin/main` が一致。作業ツリーはクリーン。前回2BレビューZIPの外側SHA-256 `c605b59dd988957ae64f3c64b4a742e01d65bea36348bdee9d926f075d3b1b2f`、CRC、内部SHA-256 14件を照合し、前回の原本ハッシュも再照合した。2A-SAVEの照合は前回証跡を再利用。

固定ファイル53/53一致。これには後継EXE `b7f6ccbc41768f389a1b63da0bc92e1da7a051c402d373a9e1448723c9196ff5`、h3n `ggml-hip.dll`を含む必須16 DLL、固定probe、監督候補30ファイルが含まれる。隔離先の候補30ファイルのコピーも全件照合。正式checkはruntimeの完全インベントリとconnector・boot pinを照合した。基準ソース `ce6ce3646d7da98b028447b8f42697c78f26f897`。

| 項目 | 確認結果 |
|---|---|
| Windows | 26H2 `26300.10251`。HIP-5C-1時の `26300.10248` からKB5143579適用後の値。R1では前回HOLD時から同一 |
| boot・binding | RecordID `74315`、FILETIME `134414579665000000`、19:19:26.500 JST、LUID `luid_0x00000000_0x0000d880`、local |
| GPU | Radeon 8060S、B3-2のHIP probeで `gfx1151` を確認。WDDM・SetupAPI・HIPのPCI `0000:c5:00.0` が一致。driver `32.0.32029.2010`、UMA 96 GiB |
| 実行直前 | P-MODE Performance（Method ID 2）。更新コーディネーター安定、wuauserv停止、競合・再起動待ち・既存監督タスク稼働なし。空きRAM 27,129,556,992 B、commit 8,690,655,232 B |
| B3-2 | probe 3起動。回復点 2.531、5.057、7.591秒。GPU-host・P-MODEの終了監査ともPASS、イベント増分0 |

## 実験間イベント

既存1,082件を保全し、R1でSystem 74506–74529の24件、Application 48929–48943の15件を追加。累計1,121件の厳格分類は `safety_hold` 855、`known_wer_repost` 234、`allowed_info` 32、`perf_disturbance` 0。追加WER 0。イベント本文・既存分類・処置案・先例は `evidence/combined-event-assessment.tsv`。前回未読のApplication 48929–48933も含む。

Application 48866／48867について、原報告は現boot開始135.9398576秒後のEdge Update起動失敗（`0x80070002`）。R2F-B-R1の同型事象を扱った実験前の個別処置経路に沿い、当該RecordIDを特定して運用者承認を取得。既知WER再掲手順は適用外。厳格分類 `new_wer`／`indeterminate_wer` を維持し、実行中EventAuditへの変更なし。追加差分には4件のStore関連更新の成功があり、更新GUIDと後続のAppX記録を突合した。

最初のB3-2直前ゲートはSystem 74529を検知し、probe起動前に停止。これは74527で開始したtrustletの正常終了通知で、運用者の個別承認後に再拘束した。B3-2、正式checkおよび第1プロセスはSystem 74529／Application 48943。拘束値と承認は `evidence/approvals.md`。

## 第1プロセスの停止と終端

Windows正式check exit 0。capsule SHA-256 `71aa0cf42fd310e529eb10fa2d75b4783d82a7f9523460c36fe22c72c260becc`。既存configから計測条件として変更したのはwarmup 0→5とsamples 1→20のみ。CPU planはcold 1、warmup 5、steady 20の計26 op、別途数値照合用replay予定1。全expert 20列、10,240 routed slotsを照合した。

- launcher exit 1。workerはmeasureフェーズに入り、監督経路が `system commit growth limit exceeded` を検出して停止を要求。PIDと開始時刻が一致するworkerの退出を確認。worker exit 1、wall 1,111 ms、stop latchから終了50 ms。GPU演算の完了dispatch数は確定できない。
- 初回native RAM commit 9,176,363,008 B。許容増加 1,577,607,464 Bなので停止閾値は **10,753,970,472 B超**。有効RAMフレームの最大commitは10,154,266,624 B。逸脱フレームは停止通知に置き換わり実測バイト値がない。直後のOS commit peakは10,786,037,760 B、現在commitは8,752,582,656 B。ピークだけでは逸脱サンプルの値や増加分のプロセス帰属は確定できない。
- 有効RAM 8、presence 7、正規化GPU 1、P-MODE 1、イベント1、lease 2点。最小空きRAM 26,602,201,088 B、最大使用RAM 7,378,808,832 B、最小commit余裕126,905,958,400 B。Worker Working Set最大176,046,080 B、Private最大191,139,840 B。GPU-host Dedicated最大1,484,148,736 B、Shared最大91,377,664 B。正規化probeのlocal usage最大158,273,536 B、HIP free最小115,659,599,872 B。監視間隔のため短時間の演算中の瞬間最大値は捕捉できない場合がある。
- 取得済みのrunイベント監視と終了後カーソルは増分0。lease seq 9、失効・取消・拒否0。停止のため正式回復点は0、`post_clean=false`。GPU-host終了監査は成立、P-MODE終了監査はEOFで未成立。
- `internal_census_verified=false`。terminal-confirmationなし。read-only recoverの2回は同じHOLDと当該run所有の両lock残存を返した。両lockは保全。Windows側の最終SHA-256と回収原本58ファイルが一致。終了カーソル System 74529／Application 48943。
- `ops.csv` と正常完了の `result.json` は未生成。FP64 1,546点、全26,214,400要素の有限性、mismatch、output hashの正式値は未取得。HIP-5C-1の `1cf617311d189595` と比較不可。

## 性能採用と進行条件

採用steady 0/60。cold、warmup、steady、replayの正式値、統計、A/B代表値は未確定。HIP-5C-1の単発参考値はcold 187.2162 ms、steady欄46.5488 ms、replay 46.9705 ms、worker wall 1,210 ms。今回の停止までのworker wallと、完走した過去のworker wallは比較に使用しない。BACKLOG候補は、停止閾値を超えたサンプルのcommit実値が既存証跡から欠測になる点。現在の作業で監督経路に変更を加えていない。

保全した原本とSHA-256は `evidence/source-evidence.json`、Windows側原本インベントリは `evidence/pp1/pp1-windows-files.jsonl`。コピーの一時トークンは伏せた。Windows側は `C:\llama-build\automation\d53c2br1\candidate-source\repeat-probe` と `C:\llama-build\automation\d53c2br1\pp1-s74529-a48943`。

再解析は `python3 -B evidence/summarize-hold.py evidence/pp1 hip-5c-2b-r1-balanced512-fixed-1 <出力.json>`。イベントは前回の固定 `classify-inter-run.py` と `make-event-register.py` に、原本のイベントをRecordID順に連結したJSONLを渡し、`annotate-r1.py <台帳.tsv> <出力.tsv>` で今回の処置を追記する。

GitHub commit/pushなし、新規configure・ビルドなし、監督ツール改修なし。第1プロセスの再試行、追加GPU計測、HIP-5C-2C着手なし。
