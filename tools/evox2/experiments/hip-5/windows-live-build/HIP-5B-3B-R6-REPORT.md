# HIP-5B-3B-R6

**B2は保存証跡によるR6限定PASS。B3-1は現bootの単発GPU読取りでPASS。B3-2は別途運用者承認待ち。**

| 工程 | 判定 | 証拠 |
|---|---|---|
| 基準照合 | PASS | GitHubの指定3 ref、R5 ZIPの外側SHA-256、SHA256SUMS自身、89ファイルすべてを照合 |
| B2 | PASS_LIMITED | R5原フレーム32件、31区間、欠測0件。新基準300 ms以下／観測age 1,000 ms未満を満たした。B2実機再試験0回 |
| B3-1 非CIM preflight | PASS | 診断readerの旧stage固定パスによる初回HOLDを保存し、新規stageでパスだけ整合させて再確認。PS 5.1、boot、Performance、RAM・commit、競合、named event、lock、イベント、SDK・Radeon/driver/UMAを確認 |
| B3-1 GPU読取り | PASS | Phase 1は1回、336.8494 ms、exit 0。現bootのDXGI、WDDM、SetupAPI、HIP、PDHが同一adapterに対応。終了後3回の回復観測すべて成立 |
| B3-2・B4～B6 | SKIP | B3-2は別途運用者承認待ち |

## B2 保存証跡による再評価

| 指標 | 実測 |
|---|---:|
| capture間隔 平均 / min / p50 / p95 / max | 250.0 / 238 / 250 / 252 / 262 ms |
| 設定周期250 ms超 | 9 / 31区間 |
| captureから当該受信までのage 最大 | 41 ms |
| captureから次回受信までのage 最大 | 267 ms |
| 受信間隔 最大 | 261 ms |

observerのstdoutとJSONL内フレームを全件突合。p95はnearest rank。連番、送信・capture・読取り完了・受信の順序、同名別PIDの重複期間とCreation FILETIME、named eventの出現と消失、明示shutdown・空受信timeout・EOF、元handle解放、子の正常終了、終了後の非残留を確認した。前後同一boot、Performance / Method 2、RAM・commit 16 GiB以上、重大イベント0件。SSHクライアントの鍵交換通知は保存されており、Windows側のdriverとobserverのstderrは空だった。 [再集計判定](evidence/b2/r6-decision.json) · [集計コード](evidence/b2/recount.py)

250 msは設定目標、300 msはR6のcapture間隔適格化上限。R5のB1 PASS、B2 HOLD・終了値23、B3以降SKIPを履歴として保持した。監督本体の1秒freshness、4 GiB RAM安全床、lease、回復3連続、末尾順序、fail-closeは従来どおり。 [R5原証跡](evidence/b2/r5/evidence/b2-log/decision.json)

## B3-1 現bootの単発GPU読取り

boot FILETIME `134409943465000000`（System RecordID 71899）。Radeon 8060S、driver 32.0.32029.2010、UMA 96 GiB、Performance / Method 2。現在のLUID `luid_0x00000000_0x0000d86c` をDXGIから取得。WDDMとSetupAPIのB/D/Fは197/0/0、HIP BDFは `0000:c5:00.0`、PCI rootは0。WDDM物理adapter数とD3D12 node countはいずれも1。PDHは同LUIDの `phys_0`。 [binding候補](evidence/b3/stage-c/B3-1/adapter-binding.candidate.json) · [SetupAPI原本](evidence/b3/stage-c/B3-1/setupapi.json) · [DXGI列挙](evidence/b3/stage-c/B3-1/dxgi-adapters.json)

| 項目 | 実測値（B） |
|---|---:|
| DXGI LOCAL budget（probe内 初期化前→後） | 119,080,601,600 → 119,080,601,600 |
| DXGI LOCAL current usage（probe内 初期化前→後） | 0 → 158,273,536 |
| HIP free / total（初期化後） | 115,659,599,872 / 115,822,067,712 |
| DXGI adapter記述 DedicatedVideoMemory / SharedSystemMemory | 102,895,403,008 / 16,990,504,960 |
| PDH adapter Dedicated Usage / Shared Usage（直前・回復3点） | 372,649,984 / 66,125,824（全点同値） |
| ホスト空きRAM（直前→exit直後→回復末尾） | 27,525,308,416 → 27,515,666,432 → 27,510,849,536 |
| ホストcommit使用（直前→exit直後→回復末尾） | 8,205,373,440 → 8,213,045,248 → 8,241,782,784 |
| ホストcommit上限 | 137,060,225,024 |
| 子の実行中に観測した最小空きRAM / 最小commit余裕（内部スナップショットを含む） | 27,497,312,256 / 128,642,486,272 |

所要時間は起動要求から元handleでexitを観測するまで。PID 652、Creation FILETIME `134410358817778826`をprobe出力と保持handleで照合。強制停止なし、exit 0、handle閉鎖、PID不在。System/Application全イベント差分は各窓で0件。回復3点は解放後約1.72 / 5.74 / 9.74秒で、各点でRAM・commit余裕16 GiB以上、GPU使用は開始前と同値、最終イベント確認後のpresenceはcleanだった。 [Phase 1原stdout](evidence/b3/stage-c/B3-1/phase1.stdout) · [プロセス原記録](evidence/b3/stage-c/B3-1/phase1-process.json) · [終了判定](evidence/b3/stage-c/B3-1/decision.json)

D3D12のdevice生成とHIPのruntime初期化は内部contextやドライバー管理メモリを作り得る。初期化一式の後に観測したLOCAL usage増分は158,273,536 Bで、API別の内訳は未計測。明示GPU buffer割当、GPU演算、PP-A0、モデルロードは各0回。DXGI・HIP・PDHは異なる計数範囲を持つ。 [EXE・DLL pin](evidence/b3/stage-c/B3-1/pins.json) · [実効モジュール](evidence/b3/stage-c/B3-1/loaded-modules.json)

B3-1の回復確認は独立した診断経路の結果。leaseやlive監督との接続、1秒集約の適格化は後続工程に残る。Stageは新規 `d53r6b`（診断HOLD）と `d53r6c`（合格）。作業clone・observer・監督本体・旧記録・Windows構成への変更、GitHub書込みは各0件。 [実行記録](COMMANDS.md) · [B3-2限定反復案](B3-2-LIMITED-REPETITION.md)
