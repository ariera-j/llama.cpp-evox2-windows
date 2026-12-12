# HIP-5C-2C-C-4-R7 在席32k探索結果

同一実入力29,557トークンでFAST MMQ ONのPPは **1.892倍（+89.20%）**。OFF/ONは運用者がEVO-X2で各1回実行し、どちらもCLI exit 0、Matrix 1/1 OK、回復・無残留を確認した。F1数値検証、製品品質、正式性能採用は未判定。R5/R6のHOLDは原判定のまま保存した。

| 指標 | FAST MMQ OFF | FAST MMQ ON |
| --- | ---: | ---: |
| 実入力トークン | 29,557 | 29,557 |
| PP | 268.68 tok/s | 508.33 tok/s |
| PP処理時間 | 110.010 s | 58.145 s |
| TG | 10.90 tok/s | 10.90 tok/s |
| 生成トークン | 614 | 567 |
| CLI壁時間 | 214.55 s | 167.93 s |
| 最低空きRAM | 22.90 GiB | 22.94 GiB |
| 最低commit余裕 | 27.30 GiB | 27.34 GiB |
| BITS／更新の管理者サンプル | 55件 | 46件 |

標準製品C-3-R1、Qwen3.8-Flash-Next ROCmFP4 FAST PLE16、ROCm0、49/49層をGPUに配置。実行後にEXE・製品runtime・モデル・入力・引数・ctx 32768・ubatch 1024・batch・スレッドの一致を検証した。MTP OFF、seed 42、dispatchログOFF。生成長が異なるため、TGとCLI壁時間は観測値として記録する。各条件1試行で、反復や品質比較は行っていない。

## 実機監査

- 起動前の開始差分では、旧R6停止イベントを含むBITS変更3件の原判定を別途保全。既存台帳に一致したWER再掲39件は既存規則で処置した。新着Application 49577（edgeupdateサービス停止）は運用者がR7開始前に限って個別承認した。
- OFFのreceiptはSystem 75246／Application 49577。OFFのpre/launch/postでSystem 75247・75248が原EventAuditではsafety_holdとなり、R7処置ではXML照合に合格したこの2件だけを停止数から除外。その他は既存許可の情報2件。ONのreceiptはSystem 75248／Application 49579、ONの終了差分0件。両セルとも監査結果、XML、レコード時刻とreceiptを収録した。
- 両セルの管理者サンプルは全件BITS転送ジョブ0、対象更新プロセス0。両方ともMatrix終了後のサンプルまで取得した。サンプル間の短い転送を排除する観測ではない。CLI解放前監査、R6所有Job、STOP、Watch freshness、480秒、開始commit 110 GiB、RAM/commitの16 GiBを維持した。
- RAM詳細は両セルComplete、SystemRecovery WithinTolerance、標準Matrixの開始・終了ゲートにIssueなし。終端別観測で両セルともP-MODE Performance、boot 75002、競合・残留なし、WDDM Dedicated 570,122,240 B / Shared 71,196,672 B。ON終了後の再取得までイベント差分0件。終点System 75248／Application 49579。

## 収録物

IMPLEMENTATION.mdに限定処置、LOCAL-32K.mdに操作手順、BACKLOG.mdにMicrosoft文書と恒久監査の検討点を記録。evidence/off32k、evidence/on32kにモデル・Matrix・イベント・監視の原ログを保全し、evidence/comparison.jsonとevidence/recovery-summary.jsonに再計算結果を収録した。candidateは実機と8件のファイルハッシュを照合済み。

最小回帰は純粋なBITS往復、他サービス／他ID／不正原XML、GPU障害、未知WER、既存perf_disturbance、欠落・古い・稼働中の転送観測、およびRAM・commitの境界を確認。既存R6のWindows所有Job回帰は同一ファイルpinの証跡を使用した。実機で両セルともRun／Watch／管理者転送監視と終了監査を通過した。
