# HIP-5B-2A-R1 回復判定の限定修正

**元の誤 PASS 3件を再現し、R1 で全件の finish を拒否した。** 2A の ZIP と SHA256SUMS、収録43ファイルを照合し、隔離コピーの回復処理と finish/audit の接続だけを修正した。Windows 適格化は未実行。

- RAM・commit と GPU の不良値は個別フレーム受信時に、競合と named event は presence 受信時に評価する。2.5秒間隔は正常サンプルの加算に適用し、不良値は間隔内でも連続成功を取り消す。
- 3 GiB の postflight は安全床で HOLD。4 GiB ちょうどと16 GiB未満は回復条件不足として再観測が必要。先行停止理由と worker 解放の証跡を保持する。
- finish は最新の全ソースとそれらをカバーする新しい presence、イベント cursor・未解決相関を照合する。回復証跡を閉じてから worker audit を実施する。30秒窓、2.5秒間隔、3連続、5秒観測を維持した。

| 検証 | 結果 |
|---|---|
| 元 2A | RAM 3 GiB、競合出現、Dedicated +1 GiB が全て誤 PASS |
| R1 追加故障注入 | **22 PASS、0 FAIL**。未到着・stale・未更新 presence、回復再成立、ラッチ保持、性能外乱、audit 境界を含む |
| 既存回帰 | **54 PASS、0 FAIL、1 SKIP**。非公開 Windows イベント原本がないため SKIP を維持。PP-A0 の矛盾した誤差割合の拒否も再確認 |
| 無害な子プロセス | 正常 exit、pipe EOF による停止・解放、既存 HOLD 保全を再確認 |

[元版再現](results/baseline-reproduction.csv) · [追加試験](results/recovery-r1.csv) · [既存回帰](results/fault-injection.csv) · [無害試験](results/qualification.log) · [修正差分](R1.patch)

qualify は合成 RAM/GPU を使用する。GetPerformanceInfo の実観測は独立した Windows 非 GPU 試験、GPU 観測プロデューサーと実効 DLL 観測は別承認に残した。EVO-X2 への接続・操作、GPU 実行、ビルド、GitHub 書き込みは各0件。元の2A成果物は保持し、R1 レビュー引き渡しで停止する。 [Windows 非GPU 手順](HIP-5B-2B-WINDOWS-QUALIFICATION.md) · [作業記録](COMMANDS.md)
