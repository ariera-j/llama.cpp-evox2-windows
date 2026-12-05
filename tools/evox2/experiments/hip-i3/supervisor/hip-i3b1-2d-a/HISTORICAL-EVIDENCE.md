# 過去の実測証拠と適用条件

| 証拠 | 実測 | 適用条件・限界 |
|---|---|---|
| ROCM-002 最終回帰、2026-11-28、b12709（ビルド元 e199e5f4319731071199d84f4f2e571fcaa7d413、製品基準 a650d641…）| 同一 EVO-X2、gfx1151、UMA 96 GiB、Adrenalin 26.11.2 / 32.0.32029.2010、TheRock 10.0.0、Performance。旧 IQ3 PLE16 64k / 128k / 256k いずれも終了0・49/49 offload・回復。ROCm0 モデル 77,657.12 MiB、ROCm_Host 497.31 MiB。250 ms RAM の空き最低 24.104 / 23.872 / 24.012 GiB、commit peak 88.975 / 91.146 / 95.483 GiB、WDDM PID Dedicated peak 78.854 / 80.935 / 85.150 GiB。ロード→context 45.652 / 43.849 / 44.162 s、PP 408.18 / 302.65 / 199.03 tok/s、TG 21.76 / 17.45 / 12.53 tok/s。 | 同機種・UMA・SDK 系列で大規模 GPU 配置・高 commit・回復の実例。今回とは別 boot、別実ビルド、旧 IQ3 PLE16 81,961,816,672 B、host buffer あり、推論 context あり。今回の 86.568 GiB FAST arena や瞬間の RAM 上限へ転用不可。DLL 全件同一も立証されていない。 |
| D0-4D-4 / D0-5、2026-11-27、ROCm Original 4k | 同一 EVO-X2・UMA 96 GiB。旧 D0 では joined PLE が ROCm_Host に移り仮想メモリ枯渇。host 配置制限を含む最終版で CPU 配置、正常応答・終了監査。ロード時に空き RAM 最小 3.691 MiB、1 GiB 未満20サンプル。 | 正常終了や回復から、4 GiB の実行中の床を守ったとはいえない。モデル形式・配置とホスト経路の違いが大きい。 |
| R34-rocm-iq3-cli-M001、2026-11-26、b12671 | 旧 IQ3 PLE16、context 2048、詳細250 ms、空き RAM 最小6.6 MiB、commit 最大87.935 GiB。291行中24行で空き1 GiB未満。通常監視の最小は約86 MiB。正常終了・回復。原 run `20261126-024103-292-cli-rocm-b12671-ctx2048-f9704be4729c`。 | 監視の周期による最低値の差と load の短時間ピークの反証。旧ドライバ/ビルドの観測を今回と bitwise 同一条件にしない。 |
| 2026-11-26 作業3-4 FAST PLE16 と b12690 load 診断 | FAST の Vulkan bench b12676、pp256/tg32、ADLX と 250 ms 詳細、正常終了と RAM/GPU 回復。別の b12690 Vulkan IQ3 load では 1 MiB staging ×4、81,429,319,260 B の device 論理 upload と 521,472,000 B の host read。 | FAST の実績は Vulkan。b12690 は別モデル。ローダーの read/upload/recovery 区間設計や I/O 観測の参考に限定。 |
| B1-2C、2026-12-04、固定 DLL・gfx1151・boot 134408486585000000 | 64 MiB 単一割当／解放、heartbeat 6 回、OS 資源の終了後回復。詳細はメモリレビューと固定 ZIP `evidence/limited-probe.jsonl`。 | 最も近い環境。未書込みの小規模 probe であり、FAST ロード、モデル I/O、HIP copy、pinned staging、context/推論を含まない。B-5 strict PID 証拠なし。 |
| R4B-2 正常系と C3-D 停止系、同 boot | B-5 原データから `LIVE_HOST_ONLY_PASS` と `LIVE_HOST_STOP_PASS` を再現。C3-D の RAM forwarding stall→stop 906 ms、stop→exit 16 ms。 | 監督と replay の再利用条件を支持。fixture での停止時間と回復を GPU 割当を持つ child の保証値にしない。 |

ローカル保存の GitHub 管理資料を使用。該当する旧生ログのルートは `C:\llama-build\_logs\codex`。2026-11-28 は標準 Benchmark Matrix の記録、2026-11-26 load 診断は workspace 保存 CSV と報告書。公開固定資料・同梱 ZIP からは、**同一 FAST PLE16・同一 HIP diagnostic build の実ロード／性能／RAM詳細の組は確認できなかった**。

- [ROCM-002 最終回帰](https://github.com/ariera-j/llama.cpp-evox2-windows/blob/105e03dc78de7994ce71e3263349111db5bb65db/docs/evox2/B12651-ROCM002-FINAL-REGRESSION-20261128.md)
- [D0 と既知の負例](https://github.com/ariera-j/llama.cpp-evox2-windows/blob/93bab31cbd31f6338a5c9cbf1b90cad11776b557/docs/evox2/automation/KNOWN-ISSUES.md)
- [作業3-4 計測と RAM 詳細](https://github.com/ariera-j/llama.cpp-evox2-windows/blob/93bab31cbd31f6338a5c9cbf1b90cad11776b557/docs/evox2/automation/BENCHMARK-MATRIX-ROUNDS-B12651.md)
- [b12690 ロード診断結果](https://github.com/ariera-j/llama.cpp-evox2-windows/blob/93bab31cbd31f6338a5c9cbf1b90cad11776b557/docs/evox2/automation/B12651-MODEL-LOAD-DIAG-RESULTS-20261126.md)
