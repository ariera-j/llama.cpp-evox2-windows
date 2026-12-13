# b13171 公式プレビルド Qwen3.8 PP/TG・r6 / b12651 / FAST HIP 比較（2026-12-13）

## 1. 目的と結論

Qwen4 計測に併せ、運用者が 12/12 時点で取得した upstream llama.cpp 公式プレビルド b13171 を用いて旧 Unsloth Qwen3.8-Flash-Next の Vulkan / ROCm を測定した。12/13 JST の添付 `qwen3.8.zip`（10 run）を解析し、過去の main 保存記録と比較した。今回の目的は将来の upstream 再ベース・既存高速化パッチ再評価の参考基準であり、採用・製品切替・品質合格判定ではない。

- Vulkan PP は b12651 系自前ビルド比で全長文条件 +5.0〜6.7%。r6 clean 比で 64/128/256k +17.3/+13.7/+11.1%。128k TG は b12660 比 -8.6% で再現性未確認。
- ROCm PP は 64k 以上で b12662 比 +0.3〜2.4%、32k は -8.7%。TG は全長文条件で微増。長文性能は概ね横ばい。
- r6 Vulkan grouped-union および ROCm COMMON-005 Gather の長文性能は引き続き有力。MTP ON は b13171 で未計測。
- 前日 HIP FAST MMQ の 32k PP 508.33 tok/s は今回の旧 IQ3 Vulkan 488.82 / ROCm 459.88 を上回る参考値。同一 FAST バイナリ A/B は 268.68 -> 508.33 (+89.195%)、探索的各 1 試行。
- 今回は全 10 run が Status=OK / ExitCode=0 だが、全 run で空き物理 RAM が 1 GiB 未満。速度完走と安全性を分離し、正式安全 PASS としない。既存の旧 IQ3 無人再計測禁止条件を維持する。

## 2. 来歴と計測条件

- 原資料: 運用者添付 `qwen3.8.zip`、652,826 bytes、SHA-256 `feac893526a25423e290a0ad79f388055ef7e5a7be4b01833b0125152065e70e`。各 run ディレクトリ内の result.json / conditions.json / summary.csv / resources.csv / gpu-metrics.csv / stderr.log を参照。ZIP 本体は今回 GitHub に掲載せず、運用者原本を参照する。実機の長期保管先は未確認。
- 実行 EXE: b13171 / `88405c1af` / Clang 22.1.8。全 run の EXE SHA-256 は `7b7ff8359bb3aeea7e49c35a1a9fc6d28ee377e0c445d34021690434aa53efd4`。RuntimeArtifactStatus=MissingManifest（公式プレビルドの DLL 一式の同一性は未検証）。計測ツール GitCommit は `37f155e54414115c79b99be84d4ae383892c98ad`、GitDirty=False（32k Vulkan summary で確認）。実行ソースと計測ツール SHA を混同しない。公式配布履歴の独立照合は行っていない。
- EVO-X2 / Radeon 8060S / UMA 96GB / P-MODE Performance（全 run 開始・終了）。モデルは旧 Unsloth UD-IQ3_XXS Original joined PLE、3-shard、qwen4exp / IQ3_XXS 3.0625 bpw、先頭 shard `Qwen3.8-Flash-Next-UD-IQ3_XXS-00001-of-00003.gguf`。全 shard の SHA は本比較では未確認。
- 実際の共通引数（ファイルパス・ctx 省略）: `-ngl 999 -ncmoe 0 -t 4 -b 1024 -ub 1024 -fa 1 -lv 4 -ctk f16 -ctv f16 -fit off --cache-ram 0 --temp 0.2 --top-p 0.8 --reasoning off --jinja --single-turn --spec-type none`。長文 `-n 1024`、8k smoke `-n 32`。MTP OFF。各セル 1 run、長文は Vulkan 32/64/128/256k の後に ROCm 同順。過去の b12651 系は batch 2048 / ubatch 1024、temp 0、生成上限256。r6 clean は batch 2048、temp 0.2、生成上限1024。実行順、生成長、driver/runtime、OS/cache 等は統制されていない。
- 32k/64k/128k/256k の入力は従来の日本語論文要約（nlp-survey-ch3-d3/d7/d15/d31-b1.txt）。各 ctx の両 backend で入力 SHA 一致。8k は 18 token の動作確認で長文速度比較から除外。

| Context | 入力 SHA-256 |
|---|---|
| 32k | `1709ebfd6f2e005d94af03fe7029e8d4d87f66ba1a22a226d9f63da6a003b601` |
| 64k | `2c06456c13b9b2b60292742bbff116d234805bfe88ce5765a83721c3ce2d4751` |
| 128k | `182d14a0ca0a8da3659da6bfc2203a68efd96bbb52a26a4bc41dcd24b10da466` |
| 256k | `63a5c074c457c8de8016ca8498cf38c432b47b8fb8782f7c35a4d37006cc8788` |

## 3. b13171 全 run 実測

PP/TG は result.json の PromptTokensPerSecond / GenerationTokensPerSecond（tok/s）、wall は DurationSeconds（秒）。全件 Status=OK / ExitCode=0。

| Backend | ctx | 入力 / 生成 tokens | PP | TG | wall s | RunId |
|---|---:|---:|---:|---:|---:|---|
| Vulkan | 8k | 18 / 2 | 19.04 | 24.50 | 68.682 | 20261213-012234-171-cli-vulkan-b13171-ctx8192-53a76050d710 |
| ROCm | 8k | 18 / 2 | 39.69 | 26.05 | 64.771 | 20261213-012400-202-cli-rocm-b13171-ctx8192-c50702344cb5 |
| Vulkan | 32k | 29557 / 556 | 488.82 | 27.74 | 144.890 | 20261213-091516-390-cli-vulkan-b13171-ctx32768-15c035459821 |
| Vulkan | 64k | 61789 / 618 | 398.48 | 26.47 | 252.649 | 20261213-091800-828-cli-vulkan-b13171-ctx65536-fdc76e741431 |
| Vulkan | 128k | 126253 / 523 | 305.44 | 22.19 | 504.703 | 20261213-092233-266-cli-vulkan-b13171-ctx131072-40c085fb7da3 |
| Vulkan | 256k | 255181 / 488 | 254.40 | 20.51 | 1096.763 | 20261213-093119-087-cli-vulkan-b13171-ctx262144-164df2413acf |
| ROCm | 32k | 29557 / 560 | 459.88 | 26.30 | 157.126 | 20261213-094957-610-cli-rocm-b13171-ctx32768-26d7e209da04 |
| ROCm | 64k | 61789 / 579 | 413.42 | 22.88 | 238.756 | 20261213-095255-807-cli-rocm-b13171-ctx65536-b36d3a36b2ea |
| ROCm | 128k | 126253 / 625 | 309.66 | 18.12 | 506.752 | 20261213-095715-015-cli-rocm-b13171-ctx131072-47467a8b4ecd |
| ROCm | 256k | 255181 / 506 | 204.91 | 12.87 | 1350.761 | 20261213-100602-265-cli-rocm-b13171-ctx262144-bc14aa098ae5 |

## 4. 過去の upstream 基準比較（旧 IQ3 Original / MTP OFF）

出典: [r6 clean b11875](R6-CLEAN-BASELINE-VALIDATION-2026-10-25.md)、[b12651 系 11/24 本計測](automation/UPSTREAM-B12651-PP-TG-20261124.md)。b12660 Vulkan / b12662 ROCm は自前ビルド（32/64/128k 各3試行中央値、256k 1試行）。最近の公式プレビルドに限定した同条件一式の過去値は今回特定できていない。

| Backend | ctx | r6 clean PP / TG | b12660/62 PP / TG | b13171 PP / TG | PP r6比 | PP b12660/62比 |
|---|---|---|---|---|---:|---:|
| Vulkan | 32k | — | 464.65 / 27.63 | 488.82 / 27.74 | — | +5.2% |
| Vulkan | 64k | 339.72 / 25.42 | 373.52 / 26.47 | 398.48 / 26.47 | +17.3% | +6.7% |
| Vulkan | 128k | 268.60 / 23.54 | 288.85 / 24.29 | 305.44 / 22.19 | +13.7% | +5.7% |
| Vulkan | 256k | 228.89 / 20.30 | 242.25 / 20.60 | 254.40 / 20.51 | +11.1% | +5.0% |
| ROCm | 32k | — | 503.55 / 25.41 | 459.88 / 26.30 | — | -8.7% |
| ROCm | 64k | 405.24 / 21.86 | 412.09 / 22.48 | 413.42 / 22.88 | +2.0% | +0.3% |
| ROCm | 128k | 303.66 / 17.50 | 304.71 / 18.00 | 309.66 / 18.12 | +2.0% | +1.6% |
| ROCm | 256k | 200.59 / 12.55 | 200.19 / 12.75 | 204.91 / 12.87 | +2.2% | +2.4% |

補足（別モデル layout / 別ビルドの参考値）: [Adrenalin 26.11.2 更新後 b12696](automation/ADRENALIN-UPDATE-COMPARISON-20261126.md) の IQ3 PLE16 Vulkan 128k は 308.57 / 23.27、ROCm 64k は 408.28 / 22.13。 [ROCM-002 製品統合後の最終回帰](B12651-ROCM002-FINAL-REGRESSION-20261128.md) の IQ3 PLE16 ROCm は 64k 408.18 / 21.76、128k 302.65 / 17.45、256k 199.03 / 12.53。b13171 との比較は別条件間の絶対値比較に限定する。

## 5. r6 統合高速化 ON/OFF（b11908）

出典: [R6-S9 長文比較](R6-S9-GAPFILL-AND-ROCM-LONG-CONTEXT-PRIORITY-2026-10-29.md)。r6 PLE16 と今回 Original はモデル layout が異なる。ON は各 backend の当時の試験プロファイルであり、現行既定値の意味ではない。

### MTP OFF

| Backend | ctx | r6 PLE16 flags OFF PP/TG | r6 PLE16 flags ON PP/TG | b13171 Original PP/TG |
|---|---|---|---|---|
| Vulkan | 64k | 346.05 / 26.09 | 350.59 / 26.07 | 398.48 / 26.47 |
| Vulkan | 128k | 270.79 / 24.18 | 311.75 / 24.03 | 305.44 / 22.19 |
| ROCm | 64k | 402.61 / 21.80 | 403.08 / 21.81 | 413.42 / 22.88 |
| ROCm | 128k | 300.44 / 17.61 | 300.51 / 17.61 | 309.66 / 18.12 |

同一 Original の r6 64k 参考: Vulkan flags OFF 344.38 / 25.06、ON 343.80 / 25.32、ROCm OFF 402.08 / 21.79、ON 403.97 / 21.38。Vulkan 128k で最新 upstream PP は r6 PLE16 union ON に接近（-2.0%）、64k は +13.7%。

### MTP ON の r6 と今回 MTP OFF（運用プロファイル比較）

| Backend | ctx | r6 MTP ON flags OFF PP/TG | r6 MTP ON flags ON PP/TG | b13171 MTP OFF PP/TG |
|---|---|---|---|---|
| Vulkan | 64k | 319.31 / 32.51 | 358.29 / 33.90 | 398.48 / 26.47 |
| Vulkan | 128k | 248.01 / 25.33 | 322.98 / 30.49 | 305.44 / 22.19 |
| Vulkan | 256k | 202.31 / 16.22 | 301.30 / 25.08 | 254.40 / 20.51 |
| ROCm | 64k | 371.99 / 27.02 | 371.43 / 28.63 | 413.42 / 22.88 |
| ROCm | 128k | 280.50 / 18.83 | 282.24 / 22.64 | 309.66 / 18.12 |
| ROCm | 256k | 184.42 / 10.34 | 184.79 / 15.04 | 204.91 / 12.87 |

r6 Vulkan 256k MTP ON flags ON の PP は b13171 MTP OFF 比 +18.4%。128/256k では r6 ON の PP/TG 双方が高い。b13171 の MTP ON 未計測のため MTP overhead やパッチ単独効果は判断不能。

## 6. r6 COMMON-005 Gather（b12013、ROCm / MTP OFF）

出典: [R6-COMMON005-IMPLEMENTATION-2026-11-02](R6-COMMON005-IMPLEMENTATION-2026-11-02.md)。32k 各1試行、64/128/256k ABBA 各条件平均。旧 IQ3 PLE16。

| ctx | Gather OFF TG | Gather ON TG | b13171 TG | Gather ON / b13171差 |
|---|---:|---:|---:|---:|
| 32k | 24.41 | 25.31 | 26.30 | -3.8% |
| 64k | 21.80 | 24.56 | 22.88 | +7.3% |
| 128k | 17.625 | 22.715 | 18.12 | +25.4% |
| 256k | 12.665 | 19.760 | 12.87 | +53.5% |

Gather ON の PP は 64/128/256k 403.18 / 300.46 / 198.930（OFF 403.66 / 298.87 / 198.425）。b13171 の長文 TG は Gather OFF に近い。既存 compact-KV の再評価価値は高いが、現在の upstream における同等処理の有無をソース監査してから移植判断する。

## 7. FAST HIP 最新探索計測との比較

出典: [HIP-5 PP 高速化入口](ROCMFP4-FAST-PLE16-HIP-PP-OPTIMIZATION-20261210.md)、[12/12 HIP-5C-2C-C 保存索引](../../tools/evox2/experiments/hip-5/fast-mmq-product-2c-c/README.md)。32k / 実入力 29,557 tokens / MTP OFF の参考比較（異なるモデル量子化・ビルド・backend を含む）。

| 構成 | PP | TG |
|---|---:|---:|
| FAST HIP 移植直後 | 247.89 | 10.74 |
| FAST HIP 直接 dot OFF | 260.91 | 10.75 |
| FAST HIP 直接 dot ON | 260.62 | 22.56 |
| FAST HIP MMQ OFF | 268.68 | 10.90 |
| FAST HIP MMQ ON | 508.33 | 10.90 |
| FAST Vulkan R5 | 422.08 | 27.18 |
| 旧 IQ3 b12662 ROCm | 503.55 | 25.41 |
| 旧 IQ3 b13171 ROCm | 459.88 | 26.30 |
| 旧 IQ3 b13171 Vulkan | 488.82 | 27.74 |

MMQ ON は OFF 比 +89.195%（1.891953x、PP時間110.01004 -> 58.14494 s）、b13171 ROCm 比 +10.5%、Vulkan 比 +4.0%、R5 FAST Vulkan 比 +20.4%。暫定目標 350 / 422 / 495 tok/s を探索値で超過。実験 SHA `c161aacf586d6c122795d955f48e7211e15bff12`、`GGML_HIP_FAST_PP_MMQ=1` opt-in、既定 OFF。TG は MMQ A/B で生成長不一致、直接 dot ON 22.56 と MMQ ON 508.33 の同時達成は未確認。F1 正式 GPU 数値、品質、MTP ON、64k、再現性、製品移植は未完了。過去の HIP-4 公式 PASS/HOLD 判定も変更しない。

## 8. リソース・安全性

resources.csv の TargetGPUDedicated_GiB 最大、FreeRAM_GiB 最小（1024倍で MiB）、4 GiB 未満サンプル数 / 総行数、gpu-metrics.csv の gpu_vram_mb / gpu_temp_c 最大、summary.csv の AdlxHighLoadPowerW を抽出。数値は取得サンプル範囲に限る。高負荷電力が空欄の smoke は欠損として表す。

| Backend | ctx | Dedicated max GiB | ADLX VRAM max MB | temp max °C | 高負荷 W | 空きRAM min MiB | 4 GiB未満 / 全サンプル |
|---|---|---:|---:|---:|---:|---:|---:|
| Vulkan | 8k | 50.494 | 52262 | 31 | — | 16.38 | 9 / 33 |
| ROCm | 8k | 50.149 | 51907 | 33 | — | 27.65 | 9 / 31 |
| Vulkan | 32k | 51.387 | 53183 | 80 | 119.828 | 921.60 | 47 / 71 |
| Vulkan | 64k | 52.514 | 54338 | 85 | 119.139 | 376.83 | 20 / 124 |
| Vulkan | 128k | 54.769 | 56647 | 89 | 119.711 | 118.78 | 9 / 250 |
| Vulkan | 256k | 59.560 | 61553 | 89 | 119.320 | 9.22 | 10 / 544 |
| ROCm | 32k | 51.010 | 52800 | 83 | 120.538 | 18.43 | 23 / 77 |
| ROCm | 64k | 51.966 | 53778 | 87 | 119.972 | 10.24 | 10 / 117 |
| ROCm | 128k | 54.048 | 55911 | 89 | 119.315 | 207.87 | 9 / 251 |
| ROCm | 256k | 58.265 | 60229 | 88 | 117.773 | 22.53 | 10 / 670 |

- 通常監視: 8k 2件 Complete、長文8件 Partial。ADLX 全件 Complete。RamDetail NotRequested。P-MODE Performance。GPU メモリ・高負荷電力は b12651 Original の過去水準に近い。専用 GPU メモリと Windows RAM を独立した物理メモリとして加算しない。
- 全 run に CPU model buffer 27465.95 MiB、GPU model buffer Vulkan 50191.11 / ROCm 50191.17 MiB、GPU Host model buffer 497.31 MiB の記録あり。32k の両 backend で 49/49 層 offload を報告していても CPU バッファが残存。Original joined PLE の既知問題と整合するが、個々のテンソル配置や時系列上の原因は今回未確定。
- 全件 4 GiB 安全床逸脱。最小値は Vulkan 256k の 9.22 MiB。サンプル数を連続時間とみなさず、ロード/PP/TG 区間の厳密分離や終了後の詳細 RAM 回復、安全監査は未実施。速度完走を安全 PASS としない。既存 [BENCHMARK-RULES](automation/BENCHMARK-RULES.md) / [KNOWN-ISSUES](automation/KNOWN-ISSUES.md) の旧 IQ3 無人再計測禁止および未実装の 4 GiB 自動停止制約に従う。

## 9. 次工程への参考（採否・優先順位の正式変更なし）

- COMMON-001 PLE16、ROCmFP4 Vulkan/HIP、ROCM-002 GET_ROWS はモデル互換性・配置・メモリ安全性の観点から引き続き重要。
- HIP FAST MMQ と TG 直接 dot は実モデル品質・再現性・MTP ON・長文・累積回帰を既存ゲートどおり検証する。両パッチの改善値を単純合成しない。
- COMMON-005、VULKAN-002 grouped-union は長文で依然有力。MTP DENSE/NOOP、Stage-B/flatten は上流の同等処理有無と MTP ON 実測から再評価。
- 既存 HIP 検証・製品移植を優先する方針を今回の結果だけで変更しない。後日 b13171 以降への再ベース判断時に Gemma4 PP と MTP ON の比較も候補とする。再ベース、ソース変更、常用設定変更、再計測、品質合格判定は今回実施していない。

本記録は運用者提供 ZIP と過去の保存済み記録に基づく比較・観察であり、正式採否文書・STATUS・ROADMAP・過去の公式判定を上書きしない。
