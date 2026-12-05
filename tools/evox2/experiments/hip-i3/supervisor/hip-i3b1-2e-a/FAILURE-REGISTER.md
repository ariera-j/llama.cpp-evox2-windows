# FAILURE-REGISTER

| ID | 状態 |
|---|---|
| FR-B12C-12 | 前回B1-2D-Bの実機原本照合で解消。限定EXE186,368 B、報告書の194,048 Bは転記ミス。今回同じprobeは再実行しない。 |
| FR-B12EA-01 | 既存の厳密モデル契約は固定arenaをOS可視RAMに収められず、NON_LOCALにも独立拒否条件。既定exit 3 / HOLD。今回の実験分岐には人によるリスク受容が必要。 |
| FR-B12EA-02 | 新driverは未ビルド、新boot binding・実機pin未確定。R2の既存DLLを参照し、次回はdriverのみ変更。PowerShell 5.1構文とWindows側の読み取りhandle／CIM非使用を実機で確認する。 |
| FR-B12EA-03 | h3nのrocBLAS 150 dataファイルは集計のみ入手。個別相対名とSHAは次回read-only preflightで採取および承認。候補は150個のpin全件と配置先一致、reparse・余分なファイル無しを要求する。 |
| FR-B12EA-04 | R2のHIPシンボルの2段展開は正常なソース経路。完全な固定DLL exports/imports、driverからの7 API実解決とCRT探索は次工程。 |
| FR-B12EA-05 | 実モデルの空きRAM/commit低下、同期確保時間、初回転送、PID WDDMの4.5秒成立、解放後回復は未観測。負例を含むオフライン結果とD-Bの実測を保全する。 |
| FR-B12EA-06 | モデルSHAの全読取りが後続I/Oに影響し得る。ロードの診断値と製品速度の評価では記録する。初回実機再起動が必要になった場合、旧runはFAIL/NOT_OBSERVED/UNPROVENのまま保全する。 |

原 B1-2D-A/B と B1-2C の FAIL / 欠測 / 未適格の記録を維持する。
