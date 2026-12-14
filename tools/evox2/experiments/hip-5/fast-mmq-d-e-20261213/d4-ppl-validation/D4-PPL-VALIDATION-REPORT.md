# HIP-5C-2C-D4: PPL 精度検証報告（D4A / D4A01 / D4A02, 2026-12-14）

- **作成日**: `2026-12-14`
- **対象**: `Qwen3.8-Flash-Next ROCmFP4 FAST PLE16`（`c161aacf586d6c122795d955f48e7211e15bff12`）
- **位置づけ**: PPL 精度検証ゲートは事前提案基準（`<= +0.5%`）内 **`PASS`**。ただし MH-Hard 再現的退行 4 件が残存するため、**FAST MMQ 正式採用は引き続き `HOLD`**。

---

## 1. D4A ビルド・runtime・コーパス固定情報

- **準備記録**: `/srv/evox2-handover/HIP-5C-2C-D4A-PPL-PREPARATION-20261214.zip`（SHA-256 `eb84b13330e4f11652b661241e12b89d53cdc5c4d33ec8f8f702ee501c390074`）
- **最小追加ビルド**: `w71\build-r-fmmq1` 既存 Release 構成に対する `llama-perplexity.exe` / `llama-perplexity-impl.dll` のみの最小追加ビルド（再 configure・依存取得・製品ソース変更なし、ビルド番号 `12707`, Clang `23.0.0git`, TheRock `10.0.0`, `gfx1151`）。隔離配置先 `C:\llama-build\automation\d4a\Release`（271 件 `runtime.sha256` 照合済み）。元の `w71\build-r-fmmq1\bin\Release` 先頭 27 ハッシュは不変。
- **モデル**: `C:\llama\models\agentionai\Qwen3.8-Flash-Next-ROCmFP4-FAST-v2-ple16.gguf`（`93,484,237,760` bytes、`Ppl-R1.ps1` 内各 Run 開始前にハッシュ照合）
- **固定評価コーパス**: WikiText-2 raw v1 test（出典 `ggml-org/ci` `wikitext-2-raw-v1.zip` SHA-256 `ef7edb566e3e2b2d31b29c1fdb0c89a4cc683597484c3dc2517919c615435a11`、無変換抽出 `wiki.test.raw` `1,290,590` bytes、SHA-256 `173c87a53759e0201f33e0ccf978e510c2042d7f2cb78229d9a50d79b9e7dd08`）。コーパス全文は Git 非収録。
- **原ログ・スクリプト所在（EVO-X2）**:
  - `C:\llama-build\_logs\codex\ppl-D4A01\`、`C:\llama-build\_logs\codex\ppl-D4A02\`
  - `C:\llama-build\automation\d4a\Ppl.ps1`（SHA-256 `1f87b5e20efc90f2c79a0a6d40db369a7a5f5f3ad96288f309ea0e9db5102658`）
  - `C:\llama-build\automation\d4a\Ppl-R1.ps1`（SHA-256 `d274ab9c2d66e141021c845eaa97707911b6556f66c1b73d1edc1aacb538d92a`、UTF-8 BOM 付き）

---

## 2. D4A01 初回 HOLD と `-lv 4` 修正経緯

- **D4A01 Step 1（`HOLD` 保全）**: 推論終了コード `0`、PPL `2.0549`（MeanNLL `0.720245`, 2 チャンク, `4,094` 採点 tokens）を得たが、`FAST_PP_MMQ` 診断ログが 0 件のため `Valid=False`、dispatch check 例外で終了した。元の D4A01 は書き換えず `HOLD` として保全している。
- **固定ソース仕様確認**:
  - `common/common.h:541`: 既定 `verbosity = 3` (`LOG_LEVEL_INFO`)
  - `common/log.h:25`: `LOG_LEVEL_TRACE = 4`
  - `common/log.cpp:551`: `GGML_LOG_LEVEL_INFO` を `LOG_LEVEL_TRACE` へ割り当て
  - `common/arg.cpp:3988`: `-lv` / `--verbosity` 対応
  - `tools/perplexity/perplexity.cpp:1998`: `common_params_parse` により共通引数パーサーを使用
- **修正内容**: `Ppl-R1.ps1` にて運用者が `-fa on --fit off` → `-fa on -lv 4 --fit off` の 1 か所のみを修正（再ビルドおよび dispatch 判定緩和は未実施）。修正後の `D4A02` Step 1/2 は正常終了し、診断ログを取得した。

---

## 3. D4A02 全 6 Step 独立検証結果（`ExitCode=0`, `Valid=True`）

### 3.1 短時間診断（Step 1 / 2、`ubatch=1024`, `-lv 4`, 各 2 チャンク・`8,192` 処理 / `4,094` 採点 tokens）

| Step | MMQ | PPL | MeanNLL | `exp(MeanNLL)` | `T=1024` dispatch | `T=1024` disabled fallback | 小トークン fallback | 到達層数 |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | OFF (`0`) | `2.0549` | `0.720245` | `2.0549` | `0` | `380` | `48` | — |
| 2 | ON (`1`) | `2.0563` | `0.720893` | `2.0563` | `380` | `0` | `48` | 全 48 層 (`blk.0..47`) |

- 相対 PPL 増加率（Step 1 → 2）: **`+0.0681%`**

### 3.2 本計測（Step 3〜6、`ubatch=1024`, `MTP OFF`, 各 48 チャンク・`196,608` 処理 / `98,256` 採点 tokens）

| Step | MMQ | PPL | MeanNLL | PP (tok/s) | PP 演算時間 (s) | プロセス時間 (s) | 最小空き RAM (GiB) | 終了後空き RAM (GiB) | 最小 commit 余裕 (GiB) | GPU 最高温度 (℃) |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 3 | OFF (`0`) | `3.9969` | `1.385518` | `306.75` | `640.94` | `702.61` | `19.602` | `25.311` | `20.422` | `75.0` |
| 4 | ON (`1`) | `4.0015` | `1.386680` | `613.00` | `320.73` | `392.73` | `19.521` | `25.357` | `20.383` | `78.0` |
| 5 | ON (`1`) | `4.0015` | `1.386680` | `613.58` | `320.43` | `391.33` | `19.652` | `25.355` | `20.407` | `79.0` |
| 6 | OFF (`0`) | `3.9969` | `1.385518` | `306.55` | `641.35` | `702.66` | `19.682` | `25.362` | `20.392` | `75.0` |

- **反復一致**: Step 3 vs 6（OFF）および Step 4 vs 5（ON）で最終 PPL・MeanNLL・48 チャンク別累積値が完全一致。
- **相対 PPL 増加率**: **`+0.1151%`**（事前提案基準 `+0.5%` 以内 → **PPL ゲート `PASS`**）。
- **性能集計**: OFF 平均 PP `306.65 tok/s`（`641.14 s` / プロセス `702.64 s`）→ ON 平均 PP `613.29 tok/s`（`320.58 s` / プロセス `392.03 s`）、**PP 約 `2.000` 倍**。

---

### 4. 監視品質・イベント監査・既知警告

- **取得品質の区別**:
  - `NativeMemoryStatus` / `ProcessMemoryStatus` / `PerfMonSystemStatus`: 全 6 Step `Complete`
  - `ADLX`: 全 6 Step 正常終了（`gpu.csv` 取得、最高温度 `79.0 ℃`）
  - `PerfMonPidGpuStatus`: Step 1 `Complete`、Step 2〜6 は `Complete` / `Partial` 混在（**`PerfMon Partial` を保全**）
- **警告保全**: 全 6 Step の `stderr.log` で既知の `ROCm_Host` compute buffer サイズ不一致警告（各 2 行）を確認・保全。
- **イベント RecordId 前後差分**:
  - `System`: 全 6 Step で差分 `0`（`75839->75839`, `75841->75841`）。
  - `Application`: Step 1, 2, 4, 6 は差分 `0`。Step 3（`50463->50464`）は `Windows Error Reporting` EventID `1001` (`RADAR_PRE_LEAK_64`, `llama-perplexity.exe`, `22:27:34`)、Step 5（`50465->50466`）は `Microsoft-Windows-Security-SPP` EventID `16384` (`RulesEngine`, `22:46:30`) を読み取り専用で確認。正式 `EventAudit` 未実施・`PerfMon Partial` のため、安全監査を無条件 `PASS` とは扱わない。

---

### 5. 累積品質判定（独立ゲート維持）

- 正式 F1 GPU 数値検証: **`PASS`**
- MH-128k: `168/168 → 168/168`
- MH-Hard: `204/252 → 207/252`（再現的改善 `5` 件、**再現的退行 `4` 件：事前提案基準不合格**）
- 日本語要約 64k/128k/256k: ON 固有の重大欠陥なし
- PPL: **`+0.1151%`（基準 `+0.5%` 以内、`PASS`）**
- MTP ON: **未検証** / 製品累積回帰: **未実施**
- **総合判定**: **FAST MMQ 正式採用 `HOLD` 維持**（PPL PASS を理由に MH 再現的退行ゲートを書き換えない。追加 `Q8_1` 量子化による回答選択変化と実装不具合の可能性は未分離。既定 OFF の明示的実験機能としての統合可否は翌日独立レビューで評価）。
