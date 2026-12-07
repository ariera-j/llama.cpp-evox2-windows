# PP-A0 限定 BACKLOG 差分

元の42件と公式状態は保持する。次表はこのレビューで変更・検証した範囲。

| ID | 3A の確認と残件 |
|---|---|
| BL-MEM-01 / 03 | `01 LOCAL_FIX_ONLY` 維持。R1 の4 GiB即時ラッチと事前RAM/commit gateを回帰。同期割当時の停止と実測予算は未検証。03はOPEN |
| BL-MEM-05 | DXGI probe、HIP probe、WDDM、RAM/commitの出所と計数範囲を別管理。実PP-A0への適用はB3以降 |
| BL-CLK-01 / 02 / 07 | QPCの区間、受信と鮮度、混在/時刻逆行の合成試験。PDH UTC bracketのWindows実測と250 ms cadenceが残る。ADLXの契約に変更なし |
| BL-OPS-01 / 03 | PID/FILETIME違いをモック拒否。常駐 observer の owned handle終了、named event 用 reader、残留証跡を接続。Windows 同名競合・アクセス不能の対照が残る |
| BL-OPS-04 | bootごとのBDF/LUID照合と古いbindingをモック拒否。現boot取得と再適格化はB3 |
| BL-OPS-06 / 07 | pipe EOF・leaseと再利用拒否、R1 HOLD lock保全。実ネットワーク試験は未実行。07は `LOCAL_FIX_ONLY` |
| BL-EVT-01 / 02 / 03 / 04 / 06 | R1 classifier、厳密 cursor・raw count、終端相関を再利用して既存合成回帰と接続の終端を検査。実JA/Defender/アクセス拒否・原本依存のSKIPは継承 |
| BL-PSB-03 / 07 | 新規PSの単一BOMと予約変数、静的pinと実効DLL証跡の分離・モック不一致を確認。Windows parser・ABI・実効module証跡は未実施 |

[元BACKLOG](https://github.com/ariera-j/llama.cpp-evox2-windows/blob/3a49cad66f5e74b0e0199a852da879e1cff8504e/docs/evox2/BENCHMARK-AND-MONITORING-BACKLOG-20261206.md)
