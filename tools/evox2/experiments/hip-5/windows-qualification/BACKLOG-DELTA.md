# HIP-5B-2B BACKLOG 限定差分

main の台帳ステータスは維持。以下は実機非 GPU の証跡を追加した範囲。 [台帳正本](https://github.com/ariera-j/llama.cpp-evox2-windows/blob/6e0c36e2d1f9b551c07e2005adf85cdb970702c0/docs/evox2/BENCHMARK-AND-MONITORING-BACKLOG-20261206.md)

| 関連ID | 今回の証跡 | 残作業 |
|---|---|---|
| BL-MEM-01/03 | GetPerformanceInfo 独立監視、RAM/commit床を Windows の合成値で判定 | GPU/live 時のノード連携、割当前DXGI/HIP free、常時鮮度、標準監視への統合 |
| BL-OPS-01/03 | Windows の owned handle・PID/FILETIME/PPID、子解放、named event あり/なし | 複数 observer を載せた live の残留監査、存在取得不能を実機で強制する試験は未実施 |
| BL-OPS-06/07 | pipe EOF と lease合成、停止・解放、HOLD lock を保全 | 実際のネットワーク切断は対象外。運用時の safe recovery を独立確認 |
| BL-EVT-01/02/03/04/06 | 両チャネルの live raw XML/cursor、歴史2件を別集計、試験区間ゼロ、R1 分類履歴を保持 | JA 実データ、Defender 実相関、unknown/error を含む live adapter の適格化 |
| BL-PSB-02/03 | Start-Process の Handle 保持と ExitCode、PS5.1 parser、単一 BOM、予約変数 | 共通昇格と PowerShell producer の cadence。cold presence は250 msを超える |
| BL-PSB-07 | 監督ソース stage ZIP の全ファイル SHA-256 を転送前後で照合 | PP-A0 EXE/import/ABI、h3n runtime、実効 DLL/module は次工程 |

[判定一覧](WINDOWS-QUALIFICATION-RESULTS.tsv)
