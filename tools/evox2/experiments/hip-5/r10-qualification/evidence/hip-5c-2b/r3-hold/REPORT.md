# HIP-5C-2B-R3 既存条件での限定再開

**正式判定 HOLD。第1プロセスは正式PASSし、steady 20点を採用。第2の正式launcherはP-MODE観測の入場条件でHOLDしてworker未起動。第3は未起動。** 正式check 2回PASS。launcher 2回、GPUワーカー1回、正式PASS 1回、採用steady 20/60。3プロセスの定常ベースラインは未確定。

固定GitHub main `b22116588463ac76ea1238bfc5cfa5ba7a162802`、tree `819ddb538288fdcd4434410402f49893efe3889a`、R2レビューZIP外側SHA-256 `ce3ac6633d02261c712d1511c8f1d31e9d8f34b3dad4fb2d176369cce3d64c62`、内部CRC・SHA-256 5件は一致。2A、R1、R2の証跡を維持。週間枠45→43%、R2消費2ポイント、当日の累積10ポイントは運用者提示のR2時点値。

## 事前確認と承認

Windows 11 26H2 OOB適用後build 26300.10251。boot 74315、FILETIME 134414579665000000、LUID `luid_0x00000000_0x0000d880`、Radeon 8060S、gfx1151（R1の固定probe）、PCI 0000:c5:00.0、driver 32.0.32029.2010、UMA 96 GiB。現bootの同一binding・固定入力・現在の観測を照合し、運用者承認でR1のB3-2 3起動PASSを再利用した。R3のB3-2 probe起動0。P-MODEはMethod ID 2のPerformance。旧R1 HOLDの両lock帰属と所有PID・作成時刻を照合。旧所有プロセスは不在。原本58ファイルは開始前およびR3停止後に全件同一で、両lockも保持した。

固定53ファイル、WDDM識別ヘルパー2件、新隔離先の監督候補30件を照合。後継EXE `b7f6ccbc41768f389a1b63da0bc92e1da7a051c402d373a9e1448723c9196ff5`、必須16 DLL、メモリ計画（device 1,186,283,776 B、host 391,323,688 B、commit charge 1,577,607,464 B）、validator、安全上限を維持。新規capsuleのみ作成。具体値は `evidence/preflight.md`。

R1からの追加8件はSystem 74530–74533とApplication 48944–48947。追加WER 0、厳格分類safety_hold 6、allowed_info 2。Time-Service、Windows Terminalハイブ、VSSの6件は実験前の個別処置を承認。既存1,121件の処置をR3に適用する承認も取得し、System 74533／Application 48947を開始値に拘束。正式run中のEventAuditは既存条件を維持。第1後、第2直前と終了後も同カーソル。承認記録は `evidence/approvals.md` と `evidence/event-assessment.tsv`。

commitは開始前4点と第1のcheck後4点で観測。第1直前8,825,004,032 B、第2前4点は8,837,750,784 → 8,888,774,656 → 8,889,974,784 → 8,889,552,896 B。いずれも更新サービス停止、競合・再起動待ちなし。第2直前の固定観測もboot・binding・Performanceを確認。

## 第1プロセスの正式PASS

| 計測 | 値 |
|---|---:|
| cold | 182.6308 ms |
| warmup 5点 | 47.2266、46.5173、45.9980、45.7719、45.5035 ms |
| steady 20点 median / min / max | **46.6083 / 45.7536 / 47.1208 ms** |
| Q1 / Q3 / IQR | 46.494525 / 46.669550 / 0.175025 ms |
| mean / 標本SD / CV | 46.565185 ms / 0.297026 ms / 0.637872% |
| replay | 47.0093 ms |
| worker wall | 2,402 ms |
| 同期済みop中央値のスループット | 719.924 GFLOP/s、219,703.36 routed slots/s |

四分位点は線形補間のinclusive（Hyndman–Fan type 7）、標準偏差は標本（n−1）、CVは標本SD／mean×100。スループットは33,554,432,000 FLOP／op、10,240 routed slots／opを、入力準備済みからbackend stream同期復帰までのop中央値で換算。全20点を採用し、cold・warmup・replay、setup等の計時、worker wallはsteadyに含めていない。生値は `op-times.csv` と `evidence/pp1/` 内の `ops.csv`。HIP-5C-1のsteady欄単発46.5488 msとの差は+0.0595 ms。cold差−4.5854 ms、replay差+0.0388 ms。条件および起動期間の差があるため、倍率や更新の影響は評価しない。

- worker exit 0、60秒以内。FP64参照1,546/1,546、全26,214,400出力有限、mismatch 0、nonfinite 0、max bound fraction 0。fixture fingerprint一致、output hash `1cf617311d189595` はHIP-5C-1と一致。27 dispatch完了。
- イベント増分0、safety_hold 0、性能外乱0、lease seq 19、失効・取消・拒否0。回復連続3点はworker退出後1.886／4.447／7.004秒。GPU-host／P-MODE終了監査PASS。内部census 55モジュール、必須16 DLLパス、`internal_census_verified=true`。
- terminal-confirmationはworker退出から9.192秒、候補とcensusのSHA-256を原本で照合、両lock正常解放。read-only recover 2回が一致。Windows原本116ファイルを回収ハッシュと照合。
- RAM 48、presence 47、GPU 9、P-MODE 9、イベント8。RAM最低空き26,358,620,160 B、最大使用7,622,389,760 B。最大commit 10,669,961,216 B、最低commit余裕126,390,263,808 B、初回からの最大増加1,347,223,552 B。worker Working Set／Private最大176,726,016／191,934,464 B。GPU Dedicated／Shared最大1,516,335,104／92,508,160 B。probe最大local usage 158,273,536 B、最小HIP free 115,659,599,872 B。瞬間最大値は監視間隔によって捕捉できない場合がある。

## 第2のHOLD、保全、次の進行条件

Windows正式check exit 0。既存launcherの起動後、worker admission前に `pmode: producer pipe EOF` でHOLD、launcher exit 1。journalに `admitted`、`worker_bound`、worker exitの記録がなく、worker stdout/stderrは空。第2 GPUワーカーは未起動。採取されたcommit増加は149,680,128 Bで、commit上限ラッチは発生していない。

P-MODE記録ではMethod ID 2でPerformance、capture/writeチェックtrue、タスクは前後ともReady・0 instance・last_result 0。ただし前後の `last_run` がいずれも `2026-12-11T20:53:32.0000000` で、固定 `PModeTaskObservation.ps1` の `after.last_run > before.last_run` 条件を満たさず、observerがexit 1になった。記録から確定できる直接条件はこの時刻比較の不成立。時刻が同値となった原因の追加調査は実施していない。

終了時カーソル増分0。lease seq 8、失効・取消・拒否0。GPU-host終了監査は成立、P-MODE終了監査・正式回復点・内部census・terminal-confirmationは未成立。read-only recover 2回が同じHOLDと当該runの両lock残存を返した。保存記録の接続・監督・GPU-host・P-MODEのPIDと作成時刻を照合し、対象PIDは現在不在。Windows原本51ファイルは回収ハッシュと一致。R1の58ファイル・両lockも停止後に再照合した。

第1の20点は正式PASSしたrunの結果として採用。60点の統計、プロセス間ばらつき、後続A/B用の定常代表値は未確定。再開には第2で不成立だったP-MODEの監査条件と最新安全状態の確認、新規runの別途承認が必要。2Cは3プロセスの正式PASSと60点保全の後に進める。

回収原本の保存先はコントローラーの作業ディレクトリの `private/`。実機は `C:\llama-build\automation\d53c2br3\pp1-s74533-a48947` と `C:\llama-build\automation\d53c2br3\pp2-s74533-a48947`。原本インベントリとSHA-256は各 `pp*-windows-files.jsonl`。レビュー用ログの一時トークンは伏せた。再解析は元の作業ディレクトリとR1で固定した `pp_a0_io.py` を用い、`python3 -B evidence/audit-run.py <元の作業ディレクトリ> 1 <pp_a0_io.py>`。成果物内の各生値と集計値は同じ第1 runに対応する。

第3の起動、自動再試行、追加のPP-A0計測、メモリ計画・EXE・DLL・監督・上限の変更、旧lockの変更、ビルド、GitHub commit/push、2C着手は行っていない。
