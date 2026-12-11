# HIP-5C-2B-R4 定常ベースライン

**正式判定 PASS。** R4の追加2プロセスは両方正式PASSし、40サンプルを採用した。保全済みのR3正式PASS 20点と統合し、独立3プロセスのsteady 60点を確定した。後続の同形状A/B用代表値は、3プロセス中央値の中央値 **46.4916 ms**（721.73 GFLOP/s、220,255 routed slots/s）。集計は独立PP-A0のop wallを対象とする。

## 入力・実行条件

固定main `b22116588463ac76ea1238bfc5cfa5ba7a162802`、tree `819ddb538288fdcd4434410402f49893efe3889a`。修正後のWindows実機適格化、現boot B3-2の固定probe 3起動PASS、正式採用の根拠は独立ZIP `PMODE-FRESHNESS-2-REVIEW-20261211.zip`（`b04ff659b7aa7b9b9cfbffc86c1af9e94a031fc1de04ccdd149574e9b1a5ce13`）。R3第1プロセスの採用根拠は前回ZIP（`733babd6c0f448da90907ef2562c4ea95a3f9305142e4c37d446e00a6e6a9555`）。

| 項目 | 値 |
|---|---|
| 現boot／LUID | 74315、FILETIME 134414579665000000、`luid_0x00000000_0x0000d880` |
| OS・デバイス | Windows 11 26H2 26300.10251、Radeon 8060S／gfx1151、PCI 0000:c5:00.0、driver 32.0.32029.2010、UMA 96 GiB |
| 固定演算 | balanced512-fixed、seed 1、T 1024、E 512、K 640、M 2560、10 slots/token、expertあたり20列、pitch 2048 B、offset 0 |
| 計時条件 | cold 1／warmup 5／steady 20／replay 1、worker上限60秒、PModeTaskLimit 74 |
| メモリ計画 | device 1,186,283,776 B、host 391,323,688 B、commit charge 1,577,607,464 B、両budget 2 GiB |
| EXEと基準DLL | `evox2-pp-a0.exe` SHA-256 `b7f6ccbc41768f389a1b63da0bc92e1da7a051c402d373a9e1448723c9196ff5`、h3n ggml-hip.dll `0011aa3b85dd62cd117a65789e00a1156b70388c312f88bbf5495caeefbb0d37`。必須16 DLL pin維持 |
| 計時境界 | 入力準備済みからbackend stream同期復帰まで。worker全体、setup、fixture生成、upload、readback、照合replayはsteady集計対象外 |

R4は承認済みの追加WER39件と既存許可SPP2件を含む開始時点System 74533／Application 48988。各プロセスは新規run ID・専用root・capsuleを使用。Windows正式check 2回ともexit 0、直前のP-MODE Method ID 2／Performance、更新停止、競合・再起動待ちなし、カーソル一致を確認。運用者の個別起動承認後、最初の追加runの全監査PASSを確認してから最後のrunを起動した。両run終了時もカーソル74533／48988、差分0。R3第1プロセスの旧開始・終了カーソルは74533／48947。

## 性能

| プロセス | steady点数 | cold ms | steady中央値 ms | 最小–最大 ms | IQR ms | CV |
|---|---:|---:|---:|---:|---:|---:|
| R3-1、旧監督版 | 20 | 182.6308 | 46.6083 | 45.7536–47.1208 | 0.1750 | 0.638% |
| R4-2、修正後 | 20 | 178.0501 | 46.4916 | 45.3893–47.3269 | 0.9575 | 1.187% |
| R4-3、修正後 | 20 | 174.9715 | 46.0527 | 45.0511–47.1578 | 0.6576 | 1.061% |
| 統合60点 | 60 | — | **46.45225** | **45.0511–47.3269** | **0.64745** | **1.081%** |

60点の平均46.376158 ms、標本SD 0.501177 ms、Q1 46.0221 ms、Q3 46.66955 ms、中央値換算722.34 GFLOP/s・220,441 routed slots/s。プロセス中央値の範囲46.0527–46.6083 ms、幅0.5556 ms、中央値間の標本SD 0.292957 ms。プロセス内のプール標本SDは0.458757 ms（全平均比CV 0.9892%）。warmupの各位置のプロセス中央値は46.0304、45.5688、45.7374、45.7719、45.5035 ms。replayは47.0093、47.0878、45.8175 ms。worker wallは2,402、2,401、2,371 ms。全生値と各プロセスのQ1/Q3/平均/SD/換算スループットは `op-times.csv`、`steady-statistics.csv`、`performance.json`。

四分位点は線形補間のinclusive（Hyndman–Fan type 7）、標準偏差は標本（n−1）、CVは標本SD÷平均×100。プール内分散は各プロセスの分散を自由度19で重み付けした。1 op = 33,554,432,000 FLOP、10,240 routed slots。いずれも全生値採用、外れ値除外なし。HIP-5C-1のsteady欄単発46.5488 msとの差は、今回の代表値で−0.0572 ms。HIP-5C-1はwarmup 0／samples 1、OS・bootも異なり、速度向上倍率やWindows Updateの影響を示す比較には使用しない。

### 監督版の統合判断

R3正式PASSとR4両runの演算、fixture fingerprint、EXE/DLL、memory plan、同期済み計時境界、数値契約は一致。監督修正はP-MODEのadmission後の要求タイミングと境界防御のみ。admission-refreshから最初のpollまでのcapture間隔は旧版471 ms、修正後1,408／1,428 ms。修正後の境界待機は両runの全観測で0。各runともP-MODE生観測11回、worker存続区間と重なる観測2回、steady区間と重なるMethod 2観測1回。観測時間中央値は510／502／513 ms、observer Privateピークは約111.3／111.4／111.1 MB。詳細は `observer-comparison.json`。CPU実行時間の対照測定はない。

この結果と各run全監査PASSに基づき、同一条件の記述的ベースラインとして60点を採用した。観測タイミングが異なるため、監督更新の影響を分離した比較には使えない。中央値域と各版を併記し、微小差のA/B判定は同じ監督版・同じbootのペアで行う。

## 数値・安全・終端

全3プロセスでworker exit 0、60秒以内、FP64 1,546/1,546、全26,214,400出力有限、mismatch/nonfinite 0、max bound fraction 0、既存fixture fingerprint一致、output hash `1cf617311d189595`。27 dispatchずつ、計81。全runで実行中新規イベント0、性能外乱0、safety_hold 0。lease seq 19／20／20、失効・取消・拒否0。

| 指標 | R3-1 | R4-2 | R4-3 |
|---|---:|---:|---:|
| 回復連続3点（worker退出後、秒） | 1.886 / 4.447 / 7.004 | 2.006 / 4.566 / 7.148 | 1.855 / 4.403 / 6.981 |
| terminal-confirmation（worker退出後、秒） | 9.192 | 9.356 | 9.420 |
| commit最大増加（B） | 1,347,223,552 | 1,279,107,072 | 1,283,989,504 |
| 最大commit（B） | 10,669,961,216 | 10,640,117,760 | 10,641,260,544 |
| 最小空きRAM（B） | 26,358,620,160 | 26,376,052,736 | 26,369,540,096 |
| GPU Dedicatedピーク（B） | 1,516,335,104 | 1,524,908,032 | 1,524,912,128 |

GPU-host／P-MODE終了監査、必須16 DLL・内部census（55モジュール、`internal_census_verified=true`）、terminal-confirmation原本ハッシュ、両lock解放を各runで確認。R4のread-only recoverは各2回一致。回収したWindows原本はR4各120ファイルのハッシュ一致。R1/R3第2の旧HOLD原本58件／51件と両lockは最終再照合で一致。RAM／commit余裕・worker Working Set／Private・GPU Shared・probe local usage／HIP free・観測件数は `performance.json` に収録。既存のサンプリング間隔では短い演算の瞬間最大値を捕捉できない場合がある。

生ログは実機 `C:\llama-build\automation\d53pmf2\pp2-s74533-a48988` と `C:\llama-build\automation\d53pmf2\pp3-s74533-a48988` およびコントローラーの `private/` に保全した。原本の保存先とSHA-256の索引は `evidence/source-evidence.json`。レビュー用コピーで一時トークンを伏せた。集計はこのZIPを展開し、同梱の集計入力とともに `python3 -B evidence/aggregate.py evidence <出力ディレクトリ>` で再現できる。正式run検証の再現にはコントローラー原本と固定 `pp_a0_io.py` を `audit-run.py` へ渡す。

2C未着手。新規ビルド・EXE/DLL変更・上限変更・GitHub commit/pushなし。R4の正式PP起動は承認済みの2回で終了。
