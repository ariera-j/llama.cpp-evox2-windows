# 再開手順

1. main SHA／tree、共有ZIPのSHA-256・CRC・内部ハッシュ、候補ソース、両EXEとruntimeのpinを照合する。保護済みPModeProbeや過去のHOLDのlockに変更を加えない。
2. 現bootのFILETIME、RecordID、LUID、SetupAPI、ドライバー、UMA、RAM・commit、更新状況、競合・named event、System／Application差分を取り直す。記録済みWER再掲は識別子で照合し、現bootの個別処置と画面確認を得る。
3. REPORTの最終判定に従い未成立の工程から再開する。実機runは段階ごとに個別承認を受け、完了済み試験の無条件再試行や既存stageの上書きを避ける。
4. small-2-validは、B3-2がPASSした現bootでDLL閉包・配置pin・実行環境・正式argvを固定し、`run_pp.py check` と起動承認後に1回だけ実施する。合否は数値照合、内部DLL census、停止・回復、終了監査、正式終端と両lockの証跡から確定する。
5. HIP-5C-1は総合PASS後、balanced512-fixed（T=1024、E=512、warmup 0、samples 1）の割当と期限を確定し、別途開始承認を得る。

今回の停止点は正式connectorのworker起動前。直前のGPU host・P-MODE admissionは成立した。最後のpresenceメモリ採取はQPC 2,379,709 ms、R1 reserveは2,384,312 ms、欠測ラッチは2,384,329 ms。正式候補はobserver初期化の後にR1を起動し、reserve前は通常のobserver pollに入らない。R1の正式pinとハンドルの照合を含む区間で、observerの有界メモリ監督を連続させる設計を先に確認する。1,000 msの欠測閾値、GPU／P-MODE時限・鮮度、保護対象pin、worker起動ゲートを維持したまま、本番と同じpin確認を通る無演算の試験で確認する。再開runは別の隔離ルートと別途承認を要する。今回のHOLD証跡と両lockは保全する。
