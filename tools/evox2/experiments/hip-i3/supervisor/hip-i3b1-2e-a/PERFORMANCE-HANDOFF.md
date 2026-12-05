# FAST PLE16 性能計測 handoff

1. **load-onlyの完了**。B1-2 driverはロード・配置・解放まで。load-onlyの経過時間と監視記録は診断結果として保存。既存B-5の回復、1,239 tensor、FAST 50/FP3 16、正常終了を確認し、初回の短い推論を別に承認する。ロード時のメモリ契約だけではKV/compute/一時領域の条件は確立しない。
2. **制約付き短い1件**。既存 `Measure-LlamaCli.ps1` または `Measure-LlamaBench.ps1` を使い、承認済みの固定FASTモデル・推論CLI/benchバイナリ、同一ROCm0/UMA/P-MODE、KV F16、MTP OFF、固定入力とseedを指定。長い入力の前に短い入力、明示context（初回候補2048）、小さい生成（最大32）で1件。引数は候補のCLIが受け付けるものを既存 `-DryRun` で照合する。診断driverはCLIとして使用しない。測定開始までに現boot/pin、VRAM/commit headroom、OS RAMを再確認。飽和、エラー、速度・クロック兆候、監視欠測では後続を停止。人が機体対応できる状態で行う。
3. **比較可能な32k、64k**。短い run の正常終了と回復後、既存 `Invoke-BenchmarkMatrix.ps1 -PlanOnly` で条件を固定し、現行の比較データと揃う32k、64kを単発で順次実行。両者を独立の容量判定とする。旧I3-A計画のF16 KV推定は32kで960 MiB、64kで1,920 MiB、RS 112.57 MiB。compute・workspace・初回実行ピークは別項。基準とモデル/backendが異なる場合は実測比較の限界を記す。固定 warmup 条件、threads、b/ub、FA、input hash、生成、CLI/benchのモードを記録。
4. **採取と再開**。model-load/context/初回eval/PP/TGを分ける。通常2 s、ADLX 2,000 ms、RAM詳細250 msを基準にし、GPUコアと負荷中VRAMクロック、温度、P-MODE、利用率、監視有効件数、前後回復を保存。標準スクリプトのCIM経路は今回の実行対象外。後日計測でもCIM禁止が継続する場合は、既存Runbookで確認済みのイベント・native取得と組み合わせた構成を承認前に確認する。異常再起動後は新boot/P-MODE/VRAM clock/GPU ID/バイナリ/RAM・commitと、同条件の短い性能健全性を確認。完全な原因究明を必要条件にしない。外出時の試験は在宅で正常・停止・回復を実証した固定条件だけ。
5. **製品評価**。診断ONのタイミングと既存製品性能を区別する。診断OFF実ビルドの等価性、製品統合前の回帰は未実施。比較で差が出た場合はワークロード・cache・監視条件・採取窓を揃えてから判断する。

[固定 Benchmark Rules](https://github.com/ariera-j/llama.cpp-evox2-windows/blob/93bab31cbd31f6338a5c9cbf1b90cad11776b557/docs/evox2/automation/BENCHMARK-RULES.md)
