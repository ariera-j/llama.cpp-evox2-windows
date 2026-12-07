# HIP-5B-3A-R1 回復閉鎖・接続排他レビュー

HIP-5B-3Aの独立レビューで指摘されたnative RAM/finish競合と接続排他を修正した。ThinkPad上のオフライン検証を完了し、Windows live採用判定はHOLDを維持する。

## 基準照合

| 項目 | 結果 |
|---|---|
| main | `3a49cad66f5e74b0e0199a852da879e1cff8504e` |
| HIP-2/3 / 固定製品 | `ce6ce3646d7da98b028447b8f42697c78f26f897` / `a650d641ee99198543697e1e3913c593059721f7` |
| 元3A ZIP | `6d04329ec83016b5c3b68c5616ae925432ebb1a3cbfe77c23f475c20ef41a697` |
| 元3A SHA256SUMS | `6469fe39eac2f648e118c758450014b6a9ed8fee14edc498cad91d3c718cdef0` |
| 元3A 内容 | 40/40ハッシュ、CRC、元R1と `run_pp.py`・`supervisor.py`・`events.py` のバイト一致を確認 |

## 修正と判定

- **A**。RAMのAPI取得から公開までと回復窓閉鎖を同じmutexで同期した。容量8のメールボックスと連番high-waterで未処理RAMと取得失敗を閉鎖前に処理する。同期待ちは最大100 ms。16 GiB未満は既存streakを取り消し、最新RAMがpresenceより新しい場合は閉鎖を延期する。再取得は元の30秒窓内。4 GiB床、16 GiB回復条件、1秒freshness、3連続、captureとauditの契約は維持した。
- **B**。外部observer起動前のrun-root排他を追加した。R1のadmission解除後も接続lockを保持し、R1終了・worker解放・全observer正常解放・接続outcome保存を確認して解除する。HOLD、残留、終了未確認、異常終了、初期化失敗は保全。R1 `recover` は読取り専用。接続の判定とR1単体の結果はそれぞれのログに記録する。
- **差分**。実行コードは `r1/run_pp.py` と `live/connect.py` の2件。 `supervisor.py`、`events.py`、GPU probe、module census、PP-A0演算コード、既存試験ソースは変更していない。設計とWindows計画、追加故障注入、結果、2種類のpatchを同梱。

## 検証

| 試験 | 結果 |
|---|---|
| R1旧回帰 | 54 PASS・1 SKIP。非公開イベント原本のSKIPを継承 |
| R1回復回帰 | 22 PASS。CSVバイト一致 |
| 元3A接続 | 19 PASS |
| 3A-R1追加故障注入 | 22 PASS。同期点で取得済み不良RAM、失敗通知、presence再取得と回復、連番、満杯、停止・timeout、閉鎖後を検査。無害な子でroot排他、observer残留期間、初期化/終了/解除失敗、クリーン解除を確認 |
| 無害な子・EOF | 正常PASS、EOFの期待HOLD、元ハンドル経路とPID解放。補助Gate 12 PASS |

故障注入のGetPerformanceInfo結果・進行順はモック。実際のWindows競合、常駐presence実周期、GPU read-only負荷、現boot binding、DLL実効観測、Windows build/ABIは未検証。3Aの1.4秒と1,000 msは設計値。Windows既存公式判定は14 PASS・0 FAIL・1 HOLD・5 SKIP。

EVO-X2 SSH/SCP、実機照会・操作、GPU API・割当・演算、configure/build、GitHub commit/pushは各0件。共有先への最終配置だけをsandbox承認対象とした。次工程の手順は [HIP-5B-3B-WINDOWS-PLAN.md](HIP-5B-3B-WINDOWS-PLAN.md)。ネットワークと実機コマンドの範囲は [COMMANDS.md](COMMANDS.md)。
