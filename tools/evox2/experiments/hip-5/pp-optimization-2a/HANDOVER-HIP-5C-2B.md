# HANDOVER-HIP-5C-2B: 次工程以降の最短実行計画

本書は、安全契約・監督契約（`R2F-B-R1` / `HIP-5C-1`）を維持したまま、新規の長期ツール開発を行わずに **性能データ取得 → 高速化実装 → 比較検証** へ進む最短工程案を示す。

---

## 1. 全体ロードマップ（最小 4 工程）

| 工程 | 目的 | 実機ビルド | 実機 GPU | 完了基準（Go / No-Go） |
|---|---|---:|---:|---|
| **`HIP-5C-2B`** | **定常性能ベースライン確定**（既存無変更 EXE で `balanced512-fixed`, `warmup=5, samples=20`, 3 独立プロセス） | **なし** | あり（短時間×3） | 定常中央値・分散を確定、全数値照合・回復・イベント監査 PASS |
| **`HIP-5C-2C`** | **最小限の区間別実測＆方式確定**（`GGML_HIP_FAST_PP_PROFILE=1` 粗粒度 DLL ビルド＋`balanced512-fixed` 1〜2 プロセス計測） | あり（DLL 1 本） | あり（短時間×1〜2） | 6 区間内訳＋代表 3 expert の展開/SGEMM 比を確定し、第 1 実装候補（原則 C-4、条件により C-1/C-2）を正式決定 |
| **`HIP-5C-3`** | **選定方式の限定実装＆オフライン検証**（`ce6ce3646` clean base 上に FAST PP 専用分岐として実装、CPU/数値参照テスト） | なし（または次工程でビルド） | なし | オフライン単体・境界（`-1` skip、端数 K 等）テスト PASS、他型・TG 非干渉確認 |
| **`HIP-5C-4`** | **PP-A0 同形状・同条件比較**（clean base vs 最適化 DLL で `balanced512-fixed`＋必要時 `hot8` を交互比較） | あり（DLL 1 本） | あり（AB/BA 比較） | 同形状での短縮率・数値誤差（`Q8_1` または F16 参照）・メモリ・回復を確定 |
| **後続（`HIP-5D`）** | **実モデル（32k / 64k）性能・品質検証**（`Measure-LlamaCli.ps1` / `Invoke-BenchmarkMatrix.ps1`、TG 直接 dot との併用確認含む） | あり（CLI） | あり（長文） | 32k PP 暫定目標（第 1 目安 `350 tok/s`、第 2 目安 `422 tok/s`）に対する到達度と品質・安全性を確認 |

> **工程短縮の選択肢**: 運用者が `HIP-5C-2B`（無変更 EXE の定常計測）と `HIP-5C-2C`（profile DLL のビルド・計測）の同時承認を望む場合は、1 回の実機セッション内で `2B`（clean 定常 3 run）→ `2C`（profile 1〜2 run）を連続実施してもよい。ただし **clean 計測と profile 計測の DLL・出力ディレクトリ・集計表は厳密に分離**する。

---

## 2. 次工程 `HIP-5C-2B` の具体手順（ビルドなし・最短着手可能）

### 2.1 変更するもの／変更しないもの

- **変更しないもの**:
  - 後継 EXE: `C:\llama-build\automation\d53r11c\runtime\evox2-pp-a0.exe`（SHA-256 `b7f6ccbc41768f389a1b63da0bc92e1da7a051c402d373a9e1448723c9196ff5`）
  - 基準 `ggml-hip.dll`（`ce6ce3646` 無変更 `h3n`）および必須 16 DLL pin
  - 監督候補 30 ファイル・イベント監査規則・回復監視契約・数値照合契約
- **変更するもの（config JSON の 2 項目のみ）**:
  - `warmup`: `0` → **`5`**
  - `samples`: `1` → **`20`**
  - その他（`distribution="balanced-fixed"`, `tokens=1024`, `active=512`, `pitch=2048`, `offset=0`, `seed=1`, `device_budget=2GiB`, `host_budget=2GiB`, `mode="timing"`）は `HIP-5C-1` と完全同一。

### 2.2 実行前チェック（`RUNBOOK.md` / `HIP-5C-1` 継承）

1. OS build・boot RecordID・LUID・PCI・P-MODE（`Performance`）・System/Application 最新カーソルを再取得し、`HIP-5C-1` 時点（boot `73551`）からの変化有無を確認（旧値流用禁止）。
2. boot 不変なら既存 `B3-2` 資格を再利用。boot 変化時は `B3-2` を再実施。
3. 実験間イベント差分がある場合は個別評価し、運用者承認後に開始カーソルを拘束して正式 `check` PASS を確認。
4. まず **1 プロセス** を起動し、worker wall（約 2.5〜3 秒見込み、上限 60 秒）、`ops.csv`（cold 1 + warmup 5 + steady 20）、FP64 参照 `1,546/1,546` 一致、回復 3 連続点、新規イベント 0 を確認後、残り 2 プロセスを順次実行する。

---

## 3. `HIP-5C-2C`（区間計測）から `HIP-5C-3`（実装）への分岐ゲート

`HIP-5C-2C` で取得した 6 区間内訳に基づき、以下の明確な基準で `HIP-5C-3` の実装対象を決定する。

1. **原則ルート（C-4: FAST MMQ）**:
   - 条件: `experts_all`（512 expert の展開＋SGEMM）が op 全体の支配項であり、かつ `dequant`・`SGEMM`・launch gap が複合的に寄与している場合。
   - 実装要点: `ggml_cuda_mmq_load_tiles_mxfp4` を雛形に `GGML_TYPE_Q4_0_ROCMFP4_FAST` を MMQ へ登録、`mmq-config-rdna3-5.cuh` に `MXFP4` 相当設定を追加、FAST 専用ガード内で `-1` sentinel 安全な GPU grouping（`mm_ids_helper` 修正または FAST 専用 helper）を接続、`Q8_1` 参照検証を追加。
2. **先行小パッチ分岐（C-2 最小: CPU `O(E+R)` grouping）**:
   - 条件: `cpu_group_ns` が op 全体の **15% 以上** を占める場合。
   - 実装要点: `ggml-cuda.cu` の `O(E·R)` 三重ループを count/prefix/stable-scatter の `O(E+R)` へ置換（F32 数値契約不変、低リスク）し、必要に応じて C-4 へ進む。
3. **代替ルート（C-1: F16 展開＋`hipblasGemmEx`）**:
   - 条件: `experts_all` が支配的だが、短期比較または `Q8_1` 量子化回避を優先する運用判断がなされた場合。
   - 実装要点: FAST PP 専用で F16 重み展開＋F16 活性値変換＋`hipblasGemmEx(F16, F16 -> F32, compute F32)` を実装し、TheRock 10.0.0 `gfx1151` での実測速度・F16 入力丸め誤差を確認。
