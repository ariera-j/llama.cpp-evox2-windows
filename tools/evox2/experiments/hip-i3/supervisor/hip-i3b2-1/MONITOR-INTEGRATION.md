# 標準監視器の Windows 接続設計

監視周期は BENCHMARK-RULES の通常監視2秒、ADLX 2,000 ms、RAM詳細250 msを採用する。固定 main の Monitor、RamDetail、ADLX のソースを確認した。監督の非モデル経路では合成サンプルで状態遷移を検証する。以下のライブ接続と計数の正規化はレビュー後に実機の非モデル試験で確認する。

| 監視 | 既存インターフェース | 必須有効値と接続 |
|---|---|---|
| 250 ms RAM | `Monitor-Evox2RamDetail.ps1 -RunDirectory -RunId -ParentId -IntervalMs -PostSeconds -TimeoutSeconds` と `ram-attach.json` / exit/stop markers | `NativeStatus` と bytes の available、total、commit、limit、cache、実間隔、running の WS/private/virtual、PID と StartTime。対象へ attach 前に3秒以上、終了後5秒以上の有効窓。 `ram-ready` は準備信号としてのみ記録する |
| 2秒通常 | `Monitor-LlamaProcess.ps1 -TargetProcessId -LogPath -RunId -IntervalSeconds 2` | 既存 adapter/PID Dedicated/Shared 列を別記録する。paging と disk read/write、PerfMon の可用性、対象 PID/開始を検査。現行は対象の終了で止まるので、spawn 前/exit 後の同一 adapter の数値を標準ホストスナップショットで補完する |
| 2,000 ms ADLX | 既存 exe の `--duration --interval-ms --gpu-index --output` | `adlx_result`、取得に成功した非空の usage/clock/temp/power/VRAM、timestamp、GPU index/identity。未対応、空欄、古い timestamp を拒否する。監督期間と回復窓を覆い、終了要求を記録する |
| イベント | I1 `Get-EventAudit` のカーソル境界、標準 `Get-Evox2OsStartup` と P-MODE | 事前の oldest/latest を保存。System/Application を別に発生区間・RecordID 範囲で取得し、間隙、巻戻り、読取失敗を停止条件とする。次項の provider と発生時刻を照合する |

最低限の追加は B2 専用 adapter。既存 CSV の末尾を別 worker が増分読み取りし、完結行だけを受理。生レコードの SHA または byte 範囲、source PID/FILETIME、フィールド欠損、capture tick を残し、監督には同じ形式の有効サンプルを渡す。RAM/通常の Stopwatch 値は supervisor と worker の時計対を記録して boot-relative tick に写像し、最大誤差を実測する。ADLX driver timestamp は時計域を確認し、受信時刻のみで更新を主張できない区間には既存 exe への任意の `capture_boot_ms` 列追加をレビュー提案する。通常監視の前後補完で同じ adapter を同定できなければ、明示した system-only 窓と adapter LUID 付出力を opt-in として提案する。通常のスクリプト動作は今回変更していない。

収集、CSV 変換、WMI、イベント読取り、stdout/stderr スキャンは期限ループとは別の worker。worker 生存に加え、必須フィールド、データ元、取得時刻、刻み、インスタンスが有効であることを確認する。可用性が不明なゼロは欠測。監督ループは expiry チェックをサンプル更新より先に行い、出力が途切れてから流入したデータで deadline を復活させない。新規 major fault を worker が通知した場合は stop。実行後は各原ファイルとの対応を監査し、読み取れなかったチャネルは HOLD。

WDDM adapter、WDDM PID、B1 driver の DXGI CurrentUsage、HIP free/total は別々に記録する。外部 process の DXGI CurrentUsage は driver の現物予算へ流用しない。開始・終了の P-MODE 実測と OS boot FILETIME は一致を要求。イベントは Display、AMD GPU driver、DxgKrnl、WHEA、BugCheck、Kernel-Power、resource exhaustion、WER の LiveKernelEvent/BlueScreen を判定し、WER 再報告は障害発生時刻を照合する。一意性を確定できない重大イベント候補は成功扱いしない。RAM低水位の持続時間は有効サンプルの区間と欠測の幅を伴って記録する。回復は5秒以上の有効 post 窓、RAM 16 GiB、commit/budget 余裕、専用/共有/commit の開始差、RamDetail 128 MiB基準、残留 child/monitor/process の照会で判断する。

100 ms の RAM 詳細は250 msで短いピークや停止余裕を束縛できない場合の診断候補。同一ハーネスで監視負荷、欠測、API 往復、温度・P-MODE の差を検査し、採用を個別に承認する。標準監視2秒と ADLX 2,000 msは維持する。

監査側の `hip_i3_monitor.py` は、adapter が予定する `monitor-evidence.jsonl` の source、1起算 CSV row index、capture boot tick、原行 SHA を検査する。RAM active 行の PID/FILETIME と3種の process memory、ADLX の更新、通常監視の各必須値、RamDetail の状態と件数を再検査する。通常監視の PID 値は、実機で生成可能性と取得時刻を検証してから開始ゲートの仕様を確定する。B2 の合成 CSV はこの受け口を検証した。
