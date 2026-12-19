# HIP-5C-2C-D5C 中間保存記録：無人監視中断・有人 MTP 切替・派生 GGUF 作成・64k 第 1 ペア計測（2026-12-18）

> 12/19 の追加計測を含む [D5C 確定報告](ROCMFP4-FAST-PLE16-HIP-5C-2C-D5C-FINAL-20261219.md) と [D5D 検証](ROCMFP4-FAST-PLE16-HIP-5C-2C-D5D-20261219.md) を参照。本書は 12/18 保存時点。

- **作成日**: `2026-12-18` (JST)
- **保存基準 `main`（親コミット）**: `2e945c2fbe9b91660746067b90067bbcb87db187`
- **対象実験版（不変）**: `experiment/hip-5c-2c-d5b-tiny-fix-20261215` / `w72` / `b12708` / commit `b77fb184453124bb4e0d7173417548b0d70f928f` / tree `1b44f4dd4ae7993139f4b09256db0bf0ee3acb47`
- **現行製品ブランチ（不変）**: `codex/vulkan-manifest-cpu-variants-20261124` (`a650d641ee99198543697e1e3913c593059721f7`)
- **製品移植候補ブランチ（不変）**: `candidate/hip-5c-2c-e1-product-porting-20261213` (`119aeaaab1ad07490f0c1d499a34c42d2ef0bbed`)
- **実験ツール・検証記録索引**: [fast-mmq-d5c-20261218/README.md](../../tools/evox2/experiments/hip-5/fast-mmq-d5c-20261218/README.md)
- **次工程引継**: [HANDOVER-NEXT.md](../../tools/evox2/experiments/hip-5/fast-mmq-d5c-20261218/HANDOVER-NEXT.md)

---

## 1. 総合判定と運用方針（2026-12-18 時点）

- **FAST MMQ 正式採用**: **`HOLD`（既定 `OFF`）維持**。
- **無人計測・置換競合修正**: **`HOLD`（後回し）**。有人手動計測（`d5c3b-attended-20261218`）を継続採用する。
- **本日の達成事項**:
  1. `R3B-R4` / `RETEST4` により無人監視の `os.replace` 競合問題を実機検証し、削除共有あり条件でも `WinError 5` が再現することを確認して無人経路を `HOLD` 切り分け。
  2. `D5C-2A` 有人計測準備および `ENV-NULL-FIX`（PowerShell 5.1 `Dictionary[string,string]` での `$null -> ""` を `[NullString]::Value` へ修正）を完了。
  3. `D5C-3A` で `check_tensor_dims: tensor 'blk.48.nextn.hc_head_norm.weight' not found` の原因および `qwen4exp.attention.compress_ratios[48]=0` による潜在的 `GGML_ASSERT(buffer)` を特定。
  4. `D5C-3B` で原本無改変・再ビルドなしの派生 MTP GGUF（**QSA `ratio=4`**）を作成し、**34/34 テンソル個別ペイロード SHA-256 一致**を確認。
  5. `D5C-3B-R1` で 64k 壁時計制限を `480s -> 900s`（RAM 監視 `510s -> 930s`）へ限定修正し、PowerShell 5.1 構文・Plan・`CpuSmoke` 回帰 PASS。
  6. **ROCm/HIP 上で史上初の ROCmFP4-FAST + 外部 MTP 推論（8k 短診断 OFF/ON および 64k 正式第 1 ペア `ON-001` / `OFF-003`）を完走**。

---

## 2. 工程別サマリ（R3B-R4 〜 D5C-3B-R1）

### 2.1 R3B-R4 / RETEST4（無人監視 `eval-verdict.json` 置換競合・未解決事項）

- `R3B-R4` で Python 側 `write_atomic_json` に有限リトライ（最大 10 回・15 ms 間隔・上限 150 ms）と `finally` 一時ファイル除去を実装し、オフライン回帰 53/53 PASS を確認。
- Windows 限定再検証 `RETEST4`（8 ケース中 7 PASS / **1 FAIL**）で、一時的な削除共有なし競合からの回復・旧 verdict 保全・一時ファイル残留 0・`eval-delay`/`eval-kill` 即時回収は PASS したが、**`R4-1 削除共有あり（共有マスク 7）` の常時ハンドル保持下で `os.replace` が 11 回とも `WinError 5`（171.210 ms、ラッパーなしでも 161.977 ms）で FAIL**。
- これにより、無人監視の置換競合修正は後回し（`HOLD`）とし、有人計測方式へ切り替えた。

### 2.2 D5C-2A（有人 MTP 計測準備・`ENV-NULL-FIX`）

- 既存 `Evox2LocalSafetyChild`（suspended 生成 + Win32 Job `KILL_ON_JOB_CLOSE` + C# watchdog 16 GiB 床/手動 STOP）＋ RAM Detail (250 ms) ＋ Resource (2 s) ＋ ADLX (2 s) を再利用した有人ランチャー `Invoke-D5CAttended.ps1` を構築。
- 初回 `d5c2a-diag-off` で `LLAMA_ARG_SPEC_TYPE` が空文字渡しとなり `exit 1` したため、PowerShell 5.1 の `Dictionary[string,string]` へ `$null` 代入時に `""` になる挙動を `[NullString]::Value` へ 1 行修正（`ENV-NULL-FIX`, SHA-256 `ca713654...`）。実子プロセス環境ブロック検査で **24/24 null 未定義・16/16 非 null 期待値一致** を確認。
- 再試行 `d5c2a-diag-off-002` でターゲット `49/49` 層ロード後、ドラフトロード時に `check_tensor_dims: tensor 'blk.48.nextn.hc_head_norm.weight' not found` が発生。

### 2.3 D5C-3A（MTP ドラフト GGUF 互換性調査）

- 過去履歴を一次証跡から整理：r3/r4 は ROCmFP4 未実装、r5 (`b11561`) / r6 (`b11889`, `b11908`) は **Vulkan のみ**で C++ 旧 HC フォールバック＋`dsv4_compress_ratios[il] > 0` ガードを入れて完走、**HIP での ROCmFP4 + MTP は今回が初**。
- 実ドラフト GGUF（`Qwen3.8-Flash-Next-MTP-ROCmFP4-FAST.gguf`, `2,444,519,296` B, 2026-09-04 UTC）のヘッダ・全 55 メタデータ・全 34 テンソル・F32 norm 統計を読み取り専用解析し、① 3 テンソル名（`output_hc_{norm,down,up}.weight` -> `blk.48.nextn.hc_head_{norm,down,up}.weight`）と ② **`qwen4exp.attention.compress_ratios[48]: 0 -> 4`** の 2 点変更のみで、データ本体を一切変えず `w72` と互換化可能と確定（`blk.48.indexer.{q,k}_{proj,norm}.weight` 4 テンソルが既に存在し、`output_hc_norm.weight` も `(1+w)` 畳み込み済みを確認）。

### 2.4 D5C-3B（派生 GGUF 作成・34/34 照合・有人ランチャー派生配置）

- `convert_rocmfp4_mtp_gguf.py` を標準引数のみ（`--force` / `--no-verify` / `--keep-compress-ratio` 不使用）で実行し、EVO-X2 上に派生 GGUF を新規作成：
  - 原本: `C:\llama\models\agentionai\Qwen3.8-Flash-Next-MTP-ROCmFP4-FAST.gguf`（`2,444,519,296` B, 変換前後 SHA-256 `5046d69571bb35c699e19c7a00b36633c2fdfdd06d70482551744ec523a6b590` 不変）
  - 派生: `C:\llama-build\automation\d5c3b-derived-mtp-20261218\Qwen3.8-Flash-Next-MTP-ROCmFP4-FAST-upstream-qsa4.gguf`（`2,444,519,328` B, SHA-256 `16dc7ce20d0d063b38dcdc0bf04401512cbac0f8a9f3fd9db00a2f2f3c6a1e4b`）
  - 検証マニフェスト（`derived-mtp.verify.json`）: **34/34 テンソル個別ペイロード SHA-256 一致**（`2,433,572,352` B 無改変）。
  - **重要注記**: 派生 GGUF は **QSA `ratio=4` (`top_k=2048`)** であり、r5/r6 の **dense MTP (`ratio=0`)** とは同一条件ではない。
- `C:\llama-build\automation\d5c3b-attended-20261218` へ D5C-2A 構成を派生（`Invoke-D5CAttended.ps1` 等 4 ファイル完全同一、ドラフトパスと固定マニフェストのみ最小更新）。

### 2.5 D5C-3B-R1（64k 壁時計制限の限定修正）

- `d5c3b-64k-p1-off-001` が PP 86%（`53,248` tokens）で 480 秒の壁時計制限により正常停止したため、旧版を `before-r1\` に保全した上で `Invoke-D5CAttended.ps1` を限定修正（SHA-256 `8b9ce5612d465f8a658aa2abc3d3674dc63ff5182b38e4a7a3a81c2b0f101bb7`）：
  - `diag-*` (8k): `480s` / RAM 監視 `510s` / owner `487,000ms`（不変）
  - `64k-*` (64k): **`900s`** / RAM 監視 **`930s`** / owner **`907,000ms`**
  - PowerShell 5.1 構文検証（エラー 0）・全 4 セル Plan・`CpuSmoke` 2 ケース (`CPU_SMOKE_PASS`)・Preflight 全ピン PASS。メモリ閾値・停止機構・CLI 引数・モデル・runtime は無変更。

---

## 3. 実測結果（144 / 144 原本ログ SHA-256 照合済み）

原本ログ保管先（EVO-X2）: `C:\Users\ai\AppData\Local\Evox2\D5C-3B` および読み取り用コピー `C:\llama-build\_logs\codex\d5c3b-raw-logs-20261218`（全 144 ファイルが `SOURCE-SHA256SUMS.txt` と完全一致、`fail=0`）。

共通条件：`w72` (`b12708` / `b77fb184`), `ROCm0`, `Qwen3.8-Flash-Next-ROCmFP4-FAST-v2-ple16.gguf` + 派生 QSA `ratio=4` ドラフト, `--spec-type draft-mtp --spec-draft-n-max 2 --spec-draft-p-min 0`, `f16` KV, `-ngl 999 --n-gpu-layers-draft 999 -ncmoe 0 -b 2048 -ub 1024 -t 4 -tb 4 -fa auto --temp 0 --top-p 0.8 --reasoning off --jinja --single-turn --load-mode none --no-host -s 1234`, P-MODE `Performance`。

| RunId | 条件 / 区分 | 終了 / 状態 | Prompt / Gen | PP (tok/s) | TG (tok/s) | Draft 受容 (mean len) | GPU 層 | Event 増分 (Sys / App) | 終了後 RAM / WDDM Ded 差 |
|---|---|---|---:|---:|---:|---|---|---|---:|
| `d5c3b-diag-off-001` | 8k MMQ OFF（短診断） | `0` / 完走 | `5,369` / `96` | **`138.98`** | `10.80` | `52/86` (`60.47%`, `2.21`) | `49/49`, `50/50` | `76927->76927` / `52168->52168` (`0`/`0`) | `25.25 GiB` / `0.0 MiB` |
| `d5c3b-diag-on-001` | 8k MMQ ON（短診断） | `0` / 完走 | `5,369` / `96` | **`183.16`** (`+31.79%`) | `10.79` | `52/86` (`60.47%`, `2.21`) | `49/49`, `50/50` | `76927->76927` / `52168->52170` (`0`/`2`) | `25.24 GiB` / `0.0 MiB` |
| `d5c3b-64k-p1-off-001` | 64k MMQ OFF（旧 480s 停止） | `125` / `HOLD` (`wall_deadline_exceeded`) | `61,789` (PP 86% `53,248` まで進行) | — | — | — | `49/49`, `50/50` | `76927->76927` / `52170->52170` (`0`/`0`) | `25.32 GiB` / `0.0 MiB` |
| `d5c3b-64k-p1-off-002` | 64k MMQ OFF（**参考計測**） | `0` / 完走（WU + 既知 WER 再掲のため参考扱い） | `61,789` / `512` | `124.05` | `11.10` | `303/413` (`73.37%`, `2.46`) | `49/49`, `50/50` | `76927->76950` / `52170->52225` (`+23`/`+55`) | `25.17 GiB` / `-1.0 MiB` |
| **`d5c3b-64k-p1-on-001`** | **64k MMQ ON（正式第 1 ペア）** | `0` / 完走 | `61,789` / `512` | **`161.89`** | **`11.11`** | `304/413` (`73.61%`, `2.47`) | `49/49`, `50/50` | `76950->76950` / `52225->52227` (`0`/`2`*) | `25.26 GiB` / `0.0 MiB` |
| **`d5c3b-64k-p1-off-003`** | **64k MMQ OFF（正式第 1 ペア）** | `0` / 完走 | `61,789` / `512` | **`123.94`** | **`11.12`** | `303/413` (`73.37%`, `2.46`) | `49/49`, `50/50` | `76950->76950` / `52227->52227` (`0`/`0`) | `25.27 GiB` / `0.0 MiB` |

### 3.1 イベント監査・Windows Update・既知 WER 再掲の扱い

- **`d5c3b-64k-p1-off-002`（参考計測扱い）**: 実行中に `System 76927->76950`・`Application 52170->52225`（Windows Update および既知 WER 再掲）が発生したため、速度外乱可能性を考慮して正式ペアから除外し **参考計測** として保全した（なお、`OFF-002` の PP `124.05`・TG `11.10`・受容 `303/413`・生成本文は後続の無イベント `OFF-003` の PP `123.94`・TG `11.12`・受容 `303/413`・生成本文とほぼ完全一致）。
- **`d5c3b-64k-p1-on-001` の `Application 52226 / 52227`（原 XML 確認済み）**:
  - `52226` (`2026-12-18T22:58:07.5180409+09:00`): `Microsoft-Windows-Security-SPP` EventID **`16394`**（Level 4 Information）
  - `52227` (`2026-12-18T22:58:37.7675081+09:00`): `Microsoft-Windows-Security-SPP` EventID **`16384`**（`RulesEngine`, Level 4 Information）
  - いずれも既知の Windows 定常イベント（`KNOWN-ISSUES.md` `BL-EVT-01..05` 系統）であり、GPU 障害・WER・Windows Update は 0 件。`System` 増分も 0 件。
- **`d5c3b-64k-p1-off-003`**: `System` / `Application` とも増分 0 件。

### 3.2 2026-12-14 D3 (`MTP OFF`) との比較および生成本文・品質の扱い

| 計測区分（64k, `61,789` tokens, `ubatch=1024`, ROCm HIP） | MMQ OFF PP | MMQ ON PP | MMQ ON/OFF PP 比 | MMQ OFF TG | MMQ ON TG |
|---|---:|---:|---:|---:|---:|
| **D3 `MTP OFF`**（2026-12-14, `w71` / `c161aacf`） | `236.39` tok/s | `413.92` tok/s | `+75.10%` (`1.751×`) | `10.04` tok/s | `10.04` tok/s |
| **D5C-3B `MTP ON` 正式第 1 ペア**（2026-12-18, `w72` / `b77fb184`, QSA `ratio=4`） | **`123.94`** tok/s | **`161.89`** tok/s | **`+30.62%` (`1.306×`)** | `11.12` tok/s | `11.11` tok/s |
| **MTP OFF → MTP ON 変化** | **`-47.57%`** | **`-60.89%`** | — | `+10.76%` | `+10.66%` |

- **重要な観察**:
  1. **MTP による PP 低下が非常に大きい**: 64k において `MTP OFF` 比で MMQ OFF は `-47.57%`、MMQ ON は `-60.89%` 低下した（PP 時間では MMQ OFF `498.54 s`、MMQ ON `381.67 s`）。
  2. **TG 改善も約 `+10.7%` に留まる**: `DraftAcceptance ~73.5%` / `mean acc len 2.46–2.47` を達成しているにもかかわらず、`10.04 -> 11.11–11.12 tok/s` と実効 TG 伸びが限定的である。
  3. **生成本文の差異と品質未確定**: `OFF-002` と `OFF-003` の生成本文は完全一致したが、`OFF-003` と `ON-001`（および `diag-off-001` と `diag-on-001`）では生成本文に差異がある。いずれも日本語要約として成立しているが、**品質の優劣・退行有無は未確定**として記録する。

---

## 4. 次回計画

1. **64k 第 2・第 3 ペア計測**: 同一 `d5c3b-attended-20261218`（R1 修正済み `900s` 版）で Pair 2・Pair 3（新規 RunId）を完了し、3 ペアの再現性を確定する。
2. **追加調査 `D5D`（Unsloth IQ3 PLE16 変換モデルでの `w72` MTP OFF/ON 比較）**: 同じ `w72`（`b12708`）上で既存の Unsloth IQ3 PLE16 変換モデルを用い、MTP OFF / MTP ON を各 1 回計測する。これにより、今回観測された MTP による大幅な PP 低下および限定的な TG 伸びが ROCmFP4 固有か `w72` の ROCm MTP 経路共通かを切り分ける。
3. **製品統合可否の判断**: 上記 1・2 の結果と既存品質評価（`D3` MH-Hard 退行 4 件・`D4` PPL `+0.1151%`・`D5B` 数値回帰）を統合し、FAST MMQ の製品統合可否（既定 OFF 維持前提）を判断する。
