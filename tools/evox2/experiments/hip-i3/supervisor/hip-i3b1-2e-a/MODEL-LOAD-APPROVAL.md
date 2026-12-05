# 承認対象の確定

独立レビュー後、実機の事前確認から確定した値で、以下を運用者が承認する。テンプレートは未承認。承認JSONの原バイトSHAと期限付きの一意RunIdを指定し、`model-experiment`を **在宅中に1回だけ**開始する。

- 固定FAST PLE16 単一GGUF、93,484,237,760 B、SHA `552a7a162f6a620c3aa0850d070086bc2b95094e0a4e8b860694c7f212cb59d8`。ROCm0、UMA96、gfx1151、runtime 71526333、新しいbootに対応するbinding原本、node 0 / mask 1、Performance (MethodId 2)。旧LUIDの持ち越しなし。型・placement検査のみのload-only。mmap、managed、context生成、推論はこのrunの範囲外。
- 診断ON driver の新SHA、R2由来5 DLLとruntime 8 DLL、rocBLAS data 150件の個別SHA、既存監視のpin。新driverのSHAと新bootの値が揃うまで承認を確定しない。
- device arena 1回、92,951,820,544 B。確保直前の空きRAM ≥16 GiB、commit slack >要求＋4 GiB、HIP free/total・対当該PIDのLOCAL slack ≥要求＋4 GiB、NON_LOCAL=0/0。host資源の全量課金を維持し、pinnedは4 × 1 MiB以下。実行中のRAM/commit床4 GiBと終了時16 GiB。物理/内部確保上界は未確定。
- 180秒 wall、5秒 lease、1秒ごとのrenew、250 ms heartbeat送信、driver heartbeat経過上限7.5秒、ready 5秒。最初のpost-arenaから4.5秒以内に厳密な対象PID GPU監視。いずれかの観測が期限切れ、床割れ、識別不一致、重大イベント、lease失効、または異常終了なら停止。stopから5秒の協調猶予、同一プロセスの強制終了、さらに5秒の確認。回復と残留ゼロを別途確認。
- 同期GPU API中は強制終了や外部の床監視が間に合わないことがある。OS異常停止・再起動の可能性を含めて同意する。再起動後は対象runをFAILまたは未完了として保存し、手動復旧・新boot適格化と性能健全性確認後に別承認。自動モデル再ロードは行わない。

capsuleの `experiment` に `approved: true`、`operator_present: true`、レビュー識別子と運用者承認識別子を明示。2つの未確定上界をnullとする。OS復旧に完全な原因究明を要求しない。復旧、キャパシティ、GPU・clock・性能の実確認と再実行承認は必要。
