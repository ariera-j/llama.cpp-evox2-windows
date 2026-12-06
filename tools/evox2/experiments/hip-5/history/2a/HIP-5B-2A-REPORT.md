# HIP-5B-2A PP-A0 実行監督の限定実装・オフライン検証

**ThinkPad の故障注入と無害な子プロセス試験は PASS。Windows と PP-A0 GPU 実行の適格化は未実行。** 単発実行の安全判定、ハッシュ固定起動、プロセス所有権、停止と回復、イベント監査、ログ保全、回収専用 CLI を隔離先に実装した。Windows live は資格確認済みの GPU/存在/実効 DLL 観測プロデューサーを要求し、その接続と実測は後続の承認・適格化に残る。

## 基準

- 公開 main `6e0c36e2d1f9b551c07e2005adf85cdb970702c0`、HIP 累積 `ce6ce3646d7da98b028447b8f42697c78f26f897`、固定製品 `a650d641ee99198543697e1e3913c593059721f7` の refs を確認。AGENTS、STATUS、運用/環境/計測ルール、RUNBOOK、既知問題、BACKLOG、HIP-4 検証記録、TG-A0、HIP-I3 C3、RAM detail、R2 を確認した。
- HIP-5A と HIP-5B-1 の指定 ZIP SHA-256 に一致。HIP-5B-1 は指定 `SHA256SUMS` 自身のハッシュと収録24ファイル全てを照合。HIP-5A は収録8ファイルを照合。両工程のレビュー済みオフライン PASS を継承した。 [来歴](SOURCE-MANIFEST.tsv)

## 結果

| 対象 | 結果 |
|---|---|
| 故障注入・replay | 54 PASS、0 FAIL、1 SKIP。SKIP は非公開の過去 Windows 生イベント XML を必要とする原ログ replay。入力モデルと実際の判定はコードと CSV、正常 replay と EOF は journal/raw を収録 |
| 正常・安全 | 4 GiB 丁度と未満、commit/DXGI/HIP 不足、stale、監視消失、期限、切断、latch 後の再開拒否、回復不能を確認 |
| プロセスとログ | PID 再利用、不正 PPID、handle identity 取得不能、残留 named event と競合、二重起動、既存 HOLD 非上書き。実ローカル無害プロセスの正常/短命終了、制御 pipe EOF による停止、PID 解放と回収専用動作を確認 |
| イベント | R2 の EN/JA/re-start、SC15 ON/OFF、Defender 正常相関・混在・曖昧 44、RecordID・件数・roll/reset・読取り拒否。正常 Defender の性能外乱を独立記録 |
| PP-A0 数値監査 | `max_bound_fraction > 1` かつ `mismatch == 0` を拒否。0.5、1.0 は PASS、2.0 と mismatch=0 は拒否、2.0 と正当な不一致は FAIL 記録として監査。旧 CPU-only 回帰も全17設定で再実行 |
| PowerShell | 新規2ファイルの UTF-8 単一 BOM と予約変数の静的検査 PASS。Windows PowerShell 5.1 の構文・実行は未試験 |

[故障注入](results/fault-injection.csv) · [無害プロセス](results/qualification.log) · [監査修正差分](../../supervisor-r1/PP-A0-AUDIT.patch) · [PP-A0 回帰](results/pp-a0-regression.log)

5B-1 候補の終了後30秒・3連続を採り、HIP-I3 の5秒観測を保つためサンプル間隔を最低2.5秒とした。PP worker に協調停止 event が無いため、Windows では latch 後に元の process handle で停止を要求し、5秒の終了確認を設けた。実機での検出時間や同期 GPU 割当の停止は保証していない。初回の無害試験で buffered stdin を保持するスレッドが終了時に障害を起こしたため、非バッファ read と終了コード・stderr の照合へ修正し再試験した。

EVO-X2 接続・操作、GPU 実行、実 RAM 枯渇、製品/ベンチ configure/build、モデル・backend-op、共通監視の改修、既存成果物・固定製品変更、GitHub commit/push は各0件。レビュー引き渡しで停止する。 [設計](SUPERVISOR-DESIGN.md) · [BACKLOG 限定差分](BACKLOG-DELTA.md) · [Windows 非GPU 適格化手順](HIP-5B-2B-WINDOWS-QUALIFICATION.md) · [コマンド記録](COMMANDS.md)
