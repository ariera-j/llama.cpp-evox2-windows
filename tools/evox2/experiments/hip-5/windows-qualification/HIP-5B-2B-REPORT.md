# HIP-5B-2B Windows 非GPU適格化

**無害な子プロセスの監督、独立 native RAM 監視、イベント・presence の読取りは PASS。250 ms 周期での cold presence は HOLD。** GPU/live と実効 DLL 観測は未適格化。R1 の本番コードを変更せず、試験 helper と raw 記録を引き渡す。

## 結果

| 段階 | 判定と証跡 |
|---|---|
| B0 | R1 ZIP、SHA256SUMS、収録47ファイルを照合。main、HIP累積、固定製品の ref を確認。R1 追加22件を ThinkPad で再確認 |
| B1 | Windows 26300.10075、PS 5.1.26100.10068、Python 3.14.9、Performance。空き RAM 27,907,584,000 B、commit 余裕 129,137,524,736 B。競合と System の今回 boot 以降の重大事象を検出せず。新規 `<専用一時ステージ>` に stage し、ZIP と12ファイルを転送前後照合 |
| B2 | 両 collector の PS 5.1 構文が PASS。正常子と EOF 子の Creation FILETIME と親 PID、stdout/stderr、phase、exit、解放を保存。正常は回復を閉じて PASS。EOF は期待どおり HOLD、latch→停止要求 3 ms、停止要求→元 handle で exit 確認33 ms、対象残留なし、admission lock 保持 |
| B3 | Windows で R1 合成22件、追加Gate 合成11件、Windows 無害な短命・owned 停止1件。全件 PASS。既存の過去非公開イベント原本の SKIP は維持。競合する同名別 PID を同時に置く停止対照は未実施 |
| B4 | 未変更 `ram_monitor` と既存 GetPerformanceInfo reader の独立試験25サンプル。実間隔256–263 ms、capture→受信最大1 ms。CommitLimit の差0 B。API 単体時間は分離していない。取得失敗はモック |
| B5 | System/Application の試験区間 delta 0件。開始前の既存2件を原XMLと照合。試験用 PID/FILETIME と named event の検出・解放を確認。presence cold 327–347 ms のため250 ms周期は HOLD、1秒 freshness は今回の冷間3件で満足 |
| B6 | 同じ boot、Performance、空き RAM 27,850,076,160 B、commit 余裕 129,099,845,632 B、対象・fixture残留なし。正常履歴と意図的HOLDを分離し、42 raw evidence ファイルの SHA-256 を回収後に照合 |

[判定一覧](WINDOWS-QUALIFICATION-RESULTS.tsv) · [RAM 独立試験](NATIVE-RAM-QUALIFICATION.md) · [イベントと presence](EVENT-AND-PRESENCE-QUALIFICATION.md)

実機の回復確定と安全記録は今回の無害な経路に限定する。Windows の GetPerformanceInfo 実観測は B4 で独立確認した。qualify と fault replay では合成 RAM/GPU を使った。実際のDXGI/HIP free、LUID/BDF、GPU producer と live 接続、h3n/EXE・実効DLL は未適格化。 [BACKLOG限定差分](BACKLOG-DELTA.md) · [後続要件](HIP-5B-3-REQUIREMENTS.md)

SSH 17回、SCP 2回。GPU API 実行、GPU演算/割当、configure/build、モデル・推論・backend-op、GitHub書込み、認証・権限変更は各0件。P-MODE は既存 Method ID 2 読取り経路のみ。手動承認要求は共有公開の1件。レビュー引き渡しで停止する。 [コマンドと失敗記録](COMMANDS.md)
