# BACKLOG 限定差分

main の42件の状態は維持。下表の試験は合成 replay・ローカル無害な子プロセスによる。 [正本](https://github.com/ariera-j/llama.cpp-evox2-windows/blob/6e0c36e2d1f9b551c07e2005adf85cdb970702c0/docs/evox2/BENCHMARK-AND-MONITORING-BACKLOG-20261206.md)

| ID | PP-A0限定対応 | オフライン | 実機・共通化の残作業 |
|---|---|---|---|
| BL-MEM-01 | 250ms候補・1秒 freshness・4 GiB即 latch | 4 GiB丁度/未満、stale、死亡、停止中欠測 | native GetPerformanceInfo の精度・反応遅延・回復、標準 Matrix への採用 |
| BL-MEM-03 | plan の byte 予算、保守 OS charge、DXGI/HIP 別判定 | RAM/commit/DXGI/HIP不足拒否 | boot 付き実測 adapter と大口割当前の予算、同期確保時の停止限界 |
| BL-OPS-01 | PID/FILETIME/PPID/owned handle | PID再利用・不正親・短命・取得不能 | Windows handle ABI、PPID 調査手順の共通化 |
| BL-OPS-03 | 残留証跡による gate、期限付き stop/recovery | 既存対象/残留 event 拒否、回復不能 HOLD | 監視プロセスと named event の列挙、実際の回収証跡 |
| BL-OPS-06 | 5秒 lease・pipe EOF・回収専用 CLI | EOF で実ローカル子の停止、回収で再起動なし | Windows の wrapper/pipe 中断と継承検証。SSH 試験は本工程対象外 |
| BL-OPS-07 | 排他 run dir と root lock、ログ・outcome 排他 | 二重起動、競合、従来 HOLD 保全 | Windows ファイル・ACL・クラッシュ後の運用と共通化 |
| BL-EVT-01/02/03 | 三分類・R2 SPP/SC15 厳密許可 | EN/JA/re-start/16394、ON/OFF | PS5.1実チャネルと共通 classifier の適格化 |
| BL-EVT-04 | package/version/相関と44→43→19 | Defender正常、別KB、汎用44、版の混入 | raw provider の入手可能フィールド、同一性を証明できない更新では HOLD |
| BL-EVT-06 | raw delta、cursor、分類件数 | roll/reset、gap、件数、読取拒否 | 生 XML と cursor のライブ試験、共通集計 |
| BL-PSB-02 | owned handle と実終了値 | 無害な短命子と停止 | Windows 同試験。Start-Process採用側への一般展開 |
| BL-PSB-03 | PS5.1 collector、単一 UTF-8 BOM と予約変数検査 | byte 静的確認 | Windows 構文と JA 値・丸め、共通 CI |
| BL-PSB-07 | 11 DLL・250 data と承認 EXE/import/header pin、実効パス証跡契約 | pin 正負と argv/plan 不一致 | staged runtime と実際の import/ロードパスの観測、共通化 |

[故障注入結果](results/fault-injection.csv) · [無害な子プロセス試験](results/qualification.log)
