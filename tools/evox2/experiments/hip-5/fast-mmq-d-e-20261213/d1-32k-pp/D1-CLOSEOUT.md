# HIP-5C-2C-D-1 終了記録

**中間結果保全済み。正式6試行未完了。**

R2はOFF 1回とON 2回がFinal監査までPASSした。第1ペアのPPはOFF 268.73、ON 507.77 tok/sで1.890倍。ONの2回は507.77／507.82 tok/s。昨日R7の探索値（OFF 268.68／ON 508.33 tok/s）の再現を支持する。R2の4試行目はPP途中で停止し、5・6試行目は未実施。R1のOFF 268.61 tok/sは参考値として維持する。

R2の直接の停止契機は、Event Watchによる `transfer-heartbeat.json` 読み取りでの `Permission denied`。管理者監視の `File.Replace` とPythonの `read_bytes()` の競合は原因候補。根本原因は未確定。[監視改善BACKLOG](MONITORING-BACKLOG.md)へ引き継ぐ。

## 保全先

| 版 | 実機の停止・承認・監査記録 | 実機の計測・監視生ログ |
| --- | --- | --- |
| R1 | `C:\llama-build\automation\hip5c2cd1-r1-r7d101` | `C:\llama-build\_logs\codex\hip-5c-2c-d1-20261213-r1-r7d101` |
| R2 | `C:\llama-build\automation\hip5c2cd1` | `C:\llama-build\_logs\codex\hip-5c-2c-d1-20261213` |

実機の両版でバッチ停止ラッチ、停止した試行のラッチ、承認JSON、post監査を確認した。CLI結果はR1が1件、R2が4件。Final監査はR1が0件、R2がPASSした3件。RAM・ADLX等の回復証跡は各ログ先に保全した。R1のFinal未実施とR2試行4のHOLDを維持する。

- [R1停止記録](incident-r7d101/INCIDENT.md)
- [R1開始承認と監査](start-check/START-STATUS.md)
- [R2再開承認と監査](r2-restart/RESTART.md)
- [R2中間結果](r2-results/RESULTS.md)

共有成果物は `/srv/evox2-handover/HIP-5C-2C-D1-R2-PARTIAL-RESULTS-20261213.zip`。SHA-256 `05d69b5591e49d9bd5e30ba4f29774d40558b923cac4553fe7bc7fb224a10b26`。独立確認でCRC正常、内部40/40一致。

## 次工程

F1正式GPU数値検証と実モデル品質評価を優先する。残りの性能反復は後続の製品採用前検証と合わせて扱う。D1はここで区切り、R3開発、追加計測、追加修正、停止条件を緩和した再開は行わない。GitHubへの保存は後続のチェックポイント保存にまとめる。
