# ROCmFP4 FAST PLE16 HIP PP 準備記録（2026-12-06）

PP の静的分析、単体ベンチ PP-A0 のオフライン準備、監督候補 R1 の Windows 非GPU適格化を保存する。PP の GPU 性能改善は未実証。TG 直接 dot は既定 OFF・製品未統合で、公式判定は 2 PASS / 2 HOLD を維持する。 [HIP-4 検証記録](ROCMFP4-FAST-PLE16-HIP-TG-DIRECT-DOT-VALIDATION-20261206.md)

| 参照 | SHA |
|---|---|
| 文書・ツール基準 main | `6e0c36e2d1f9b551c07e2005adf85cdb970702c0` |
| HIP-2/3 累積実装 | `ce6ce3646d7da98b028447b8f42697c78f26f897` |
| 固定製品 | `a650d641ee99198543697e1e3913c593059721f7` |

## HIP-5A 静的性能分析

静的分析は PASS。独立レビューでコストモデルの CSV 再生成を確認した。ubatch=1024、512 expert 全使用を仮定すると MoE down 1 層の F32 展開書込みと SGEMM の重み論理読取りは各 3.355 GB（3,355,443,200 B）。この値は論理アクセス量である。キャッシュ・書戻し・再読を含む実効 DRAM 転送量と実測時間は別途取得する。候補の調査順は C3 → C2 → C4 → C1 → C5 → C6。実装順は PP-A0 の実測後に決定する。 [分析・コストモデル](../../tools/evox2/experiments/hip-5/static-pp/HIP-5A-REPORT.md)

## HIP-5B-1 PP-A0 単体ベンチ

オフライン実装・検証 PASS。17 設定、292 ID スケジュール、小規模 6 ケースの CPU 全 1,024,000 出力点、4,096 scale/code 組合せの独立 decoder 照合、ASan/UBSan を記録した。通常 h3n の ABI と相対 runtime インベントリは静的に確認した。Windows ビルド、GPU 数値・性能、実メモリ量は未検証。 [オフライン報告](../../tools/evox2/experiments/hip-5/pp-a0-offline/HIP-5B-1-REPORT.md) · [未実行の Windows 手順](../../tools/evox2/experiments/hip-5/pp-a0-offline/WINDOWS-HANDOFF.md)

## HIP-5B-2A 初期監督と 2A-R1

初期 2A は 54 PASS / 0 FAIL / 1 SKIP。独立レビューは、子解放後に回復 3 連続が成立してから RAM が低下する、競合プロセスが出現する、GPU メモリが増加する、という 3 ケースで誤 PASS を確認した。初期レビューは限定修正要求、Windows 適格化への移行は HOLD。 [初期実装報告](../../tools/evox2/experiments/hip-5/history/2a/HIP-5B-2A-REPORT.md) · [誤 PASS の再現](../../tools/evox2/experiments/hip-5/supervisor-r1/results/baseline-reproduction.csv)

R1 は回復終盤の RAM/commit/GPU、presence、イベントの鮮度と順序を確認し、異常値で連続回復を失効させる。回復証跡の閉鎖を worker audit に先行させる。3 ケースは全件 finish 拒否。追加 22 PASS / 0 FAIL と既存 54 PASS / 0 FAIL / 1 SKIP を記録し、ChatGPT 側も独立に合計 76 PASS / 0 FAIL / 1 SKIP を再実行した。PP-A0 外部監査の `max_bound_fraction` と `mismatch` の整合性修正は維持。レビュー PASS、採用候補は R1。 [R1 報告](../../tools/evox2/experiments/hip-5/supervisor-r1/HIP-5B-2A-R1-REPORT.md) · [R1 差分](../../tools/evox2/experiments/hip-5/supervisor-r1/R1.patch)

## HIP-5B-2B Windows 非GPU適格化

公式の項目別判定は **14 PASS / 0 FAIL / 1 HOLD / 5 SKIP**。Windows で R1 故障注入 22 件、補助 12 件（合成 11 件と無害な実子 1 件）が PASS。正常子の終了・解放、pipe EOF 後の停止・解放と HOLD lock 保全を確認した。EOF 試験は latch から停止要求まで 3 ms、停止要求から元 handle で終了確認まで 33 ms、合計 36 ms。測定区間は無害な CPU 子の停止ラッチから終了確認まで。通信断からの総遅延と GPU 実行時の停止性能は未測定。 [項目別判定](../../tools/evox2/experiments/hip-5/windows-qualification/WINDOWS-QUALIFICATION-RESULTS.tsv)

| Windows 上での観測 | 結果 |
|---|---|
| Native RAM `GetPerformanceInfo` と既存 reader の比較 | 25 サンプル、実間隔 256–263 ms、capture から受信まで最大 1 ms |
| メモリ値の最大絶対差 | CommitLimit 0 B、Available 9,875,456 B、CommitTotal 8,970,240 B |
| System / Application の試験区間 | 新規各 0 件。試験開始前の 2 件は原 XML と照合し、歴史差分として分類 |
| Presence | PID/Creation FILETIME と named event の出現・解放を確認。cold 327–347 ms、返却時 age 最大 160 ms。250 ms 周期に未達で HOLD |

監督と故障注入で使った RAM/GPU フレームは合成値。native RAM の実測は独立試験で、取得失敗はモック。SKIP は同名の別 PID を並行させた停止対照、非公開 Windows イベント原本依存の旧試験、R1 API 単体時間の分離計時、JA SPP・実 Defender 相関・実アクセス拒否の対照、GPU/live 試験。ChatGPT 側では ZIP の全ハッシュ、RAM 比較の再実行、主要原証跡の照合を行った。Windows の実行は元工程で行った。 [RAM 比較](../../tools/evox2/experiments/hip-5/windows-qualification/NATIVE-RAM-QUALIFICATION.md) · [イベントと presence](../../tools/evox2/experiments/hip-5/windows-qualification/EVENT-AND-PRESENCE-QUALIFICATION.md)

## 残作業と HIP-5B-3A

既存 presence collector の常駐化を準備し、250 ms 周期と QPC freshness、欠測時のラッチを確認する。HIP-I3/4 で検証済みの GPU 観測部品を再利用し、現 boot の adapter を固定して DXGI と HIP の観測を接続する。h3n runtime pin、EXE/import/ABI と実効 DLL/module 観測を結び付ける。R1 の回復末尾の鮮度・順序・閉鎖を維持し、無害な worker で接続と故障注入を試験する設計を先に固める。 [live 接続要件](../../tools/evox2/experiments/hip-5/windows-qualification/HIP-5B-3-REQUIREMENTS.md)

GPU 観測の live 接続、実効 DLL 観測、GPU 割当、PP-A0 Windows ビルド、GPU 数値・性能・実メモリ量は未検証。共通ツールへの統合も残る。本保存工程の Windows 接続は Git 同期・照合のみ。 [BACKLOG 限定追記](BENCHMARK-AND-MONITORING-BACKLOG-20261206.md#7-hip-5-pp-a0-限定対応2026-12-06)

[成果物と再現手順](../../tools/evox2/experiments/hip-5/README.md) · [原本対応と公開判定](../../tools/evox2/experiments/hip-5/SOURCE-MANIFEST.tsv) · [エージェント評価](AI-AGENT-EVALUATION-20261127.md#36-hip-5ahip-5b-2b-のエージェント評価2026-12-06)
